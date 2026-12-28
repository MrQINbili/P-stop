"""进程内 ASGI 测试。用隔离的数据库边界核对 HTTP 契约，不启动服务端或访问业务库。"""

import secrets
from contextlib import contextmanager
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import main, security
from app.db import Database, database_error
from app.routers import accounts

LOCAL = "http://127.0.0.1:8000"
HEADER = {"X-Campus-Request": "1"}
ADMIN = {"user_id": 1, "username": "test", "display_name": "测试", "role_code": "ADMIN", "is_enabled": True}


class Boundary:
    def __init__(self):
        self.actor = ADMIN.copy()
        self.calls = []
        self.replies = []
        self.audits = []

    @contextmanager
    def session(self):
        yield self

    def query(self, sql, *params):
        assert sql.count("?") == len(params)
        if "FROM dbo.SysUser AS u" in sql and "WHERE u.user_id=?" in sql:
            return [self.actor.copy()] if self.actor["is_enabled"] else []
        self.calls.append((" ".join(sql.split()), params))
        return self.replies.pop(0)

    def one(self, sql, *params):
        return self.query(sql, *params)[0]

    def audit(self, *args):
        self.audits.append(args)


@pytest.fixture
def db(monkeypatch):
    fake = Boundary()
    monkeypatch.setattr(security, "database", fake.session)
    monkeypatch.setattr(accounts, "database", fake.session)
    monkeypatch.setattr(main, "database", fake.session)
    monkeypatch.setattr(security, "_sessions", {})
    return fake


@pytest.fixture
def client(db):
    with TestClient(main.app, base_url=LOCAL, headers=HEADER) as c:
        c.cookies.set(security.COOKIE, security.issue(db.actor["user_id"]), path="/api")
        yield c


def test_identity_session_and_logout(client, db):
    secret = secrets.token_urlsafe()
    encoded = security.hash_password(secret)
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401
    db.replies = [[dict(ADMIN, password_hash=encoded)], [dict(ADMIN, password_hash=encoded)]]
    invalid = client.post("/api/auth/login", json={"username": "test", "password": "wrong"})
    assert invalid.status_code == 401
    response = client.post("/api/auth/login", json={"username": "test", "password": secret})
    assert response.json() == ADMIN
    assert secret not in response.text and encoded not in response.text
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/api" in cookie
    assert response.headers["Cache-Control"] == "no-store"
    saved = client.cookies.get(security.COOKIE)
    assert client.get("/api/auth/me").json() == ADMIN
    assert client.post("/api/auth/logout").status_code == 200
    client.cookies.set(security.COOKIE, saved, path="/api")
    assert client.get("/api/auth/me").status_code == 401


def test_revoke_expired_and_disabled(client, db, monkeypatch):
    now = security.monotonic()
    monkeypatch.setattr(security, "monotonic", lambda: now + security.LIFETIME)
    assert client.get("/api/auth/me").status_code == 401
    token = security.issue(db.actor["user_id"])
    client.cookies.set(security.COOKIE, token, path="/api")
    db.actor["is_enabled"] = False
    assert client.get("/api/auth/me").status_code == 401
    db.actor["is_enabled"] = True
    assert client.get("/api/auth/me").status_code == 401


def test_password_change_revokes_sessions(client, db):
    old, new = secrets.token_urlsafe(), secrets.token_urlsafe()
    second = security.issue(db.actor["user_id"])
    db.replies = [[{"password_hash": security.hash_password(old)}], []]
    response = client.post("/api/auth/password", json={"current_password": old, "new_password": new})
    assert response.json() == {"ok": True}
    assert security.verify_password(db.calls[-1][1][0], new)
    assert new not in str(db.audits) and old not in str(db.audits)
    client.cookies.set(security.COOKIE, second, path="/api")
    assert client.get("/api/auth/me").status_code == 401


def test_no_password_or_payload_echo(client):
    secret = secrets.token_urlsafe()
    invalid = client.post("/api/auth/login", json={"password": secret, "actor": secret})
    assert invalid.status_code == 422 and secret not in invalid.text
    assert isinstance(invalid.json()["detail"], str)


@pytest.mark.parametrize("header", [
    {"Host": "not-local.invalid"},
    {"Origin": "https://other.invalid"},
    {"Origin": "http://127.0.0.1:9000"},
    {"X-Campus-Request": ""},
    {"Sec-Fetch-Site": "cross-site"},
])
def test_cross_origin_writes_blocked(client, header):
    assert client.post("/api/auth/logout", headers=header).status_code == 403
    assert client.post("/api/auth/logout", headers={"Origin": LOCAL}).status_code == 200


def test_unconfigured_returns_failure(monkeypatch):
    monkeypatch.delenv("CAMPUS_DB_CONNECTION", raising=False)
    with TestClient(main.app, base_url=LOCAL, headers=HEADER) as c:
        response = c.get("/api/health")
        assert response.status_code == 503 and response.headers["cache-control"] == "no-store"
        assert c.get("/api/students").status_code == 401


def test_driver_contract_reads_trailing_results_and_maps_native_failures():
    class Cursor:
        calls = 0
        description = None

        def execute(self, statement, values):
            assert statement == "EXEC test ?" and values == ("token",)

        def nextset(self):
            self.calls += 1
            self.description = [("answer",), ("student_no",), ("admission_date",)]
            return self.calls < 2

        def fetchall(self):
            return [(7, "0001", date(2026, 1, 1))]

    cursor = Cursor()
    assert Database(cursor).one("EXEC test ?", "token") == {
        "answer": 7, "student_no": "0001", "admission_date": date(2026, 1, 1),
    }
    assert cursor.calls == 2
    for number, status in ((51404, 409), (51400, 403), (51406, 409), (None, 503), (51401, 404)):
        assert database_error(number).status_code == status


def test_connection_failure_does_not_leak_driver_messages(monkeypatch):
    import sys
    from types import SimpleNamespace

    class DriverError(Exception):
        native_error = 18456

    def fail(*args, **kwargs):
        raise DriverError("secret diagnostic details")

    module = SimpleNamespace(connect=fail, Error=DriverError, ConnectionStringParseError=ValueError)
    monkeypatch.setitem(sys.modules, "mssql_python", module)
    monkeypatch.setenv("CAMPUS_DB_CONNECTION", "secret connection details")
    with TestClient(main.app, base_url=LOCAL) as c:
        result = c.get("/api/health")
        assert result.status_code == 503
        assert "secret" not in result.text
        DriverError.native_error = 51403
        result = c.get("/api/health")
        assert result.status_code == 409 and "入学日期" in result.json()["detail"]


DEPT = {"department_name": "测试院系", "department_code": "TEST"}
MAJOR = {"major_name": "测试专业", "major_code": "TEST", "department_id": 1}
GROUP = {"class_name": "测试班级", "class_code": "TEST", "major_id": 1, "entry_year": 2025}
SEMESTER = {"semester_name": "测试学期", "start_date": "2025-09-01", "end_date": "2026-01-10"}
STUDENT = {"student_no": "0001", "student_name": "测试学生", "class_id": 1, "gender": "F", "admission_date": "2025-09-01"}
REQUEST = {"student_id": 1, "change_type": "SUSPEND", "reason": "申请休学"}
REVIEW = {"decision": "APPROVED", "review_note": "同意"}


@pytest.mark.parametrize(("method", "path", "body"), [
    ("GET", "/users", None), ("GET", "/logs", None),
    ("POST", "/departments", DEPT), ("PATCH", "/departments/1", {"department_name": "测试"}),
    ("POST", "/majors", MAJOR), ("PATCH", "/majors/1", {"major_name": "测试"}),
    ("POST", "/classes", GROUP), ("PATCH", "/classes/1", {"class_name": "测试"}),
    ("POST", "/semesters", SEMESTER), ("PATCH", "/semesters/1", {"semester_name": "测试"}),
    ("POST", "/changes/1/review", REVIEW),
    ("PATCH", "/users/1", {"role_code": "ADMIN"}),
    ("POST", "/users", {"username": "a", "display_name": "甲", "role_code": "ADMIN",
                        "password": secrets.token_urlsafe()}),
])
def test_role_enforced(client, db, method, path, body):
    db.actor["role_code"] = "REGISTRAR"
    assert client.request(method, "/api" + path, json=body).status_code == 403
    assert not db.calls


@pytest.mark.parametrize(("path", "payload"), [
    ("/students", STUDENT | {"gender": "other"}),
    ("/students", STUDENT | {"status": "GRADUATED"}),
    ("/students", STUDENT | {"created_by": 1}),
    ("/students", STUDENT | {"student_no": "   "}),
    ("/students", STUDENT | {"student_name": "𠮷" * 33}),
    ("/students", STUDENT | {"class_id": False}),
    ("/students", STUDENT | {"admission_date": "2025-02-29"}),
    ("/students", STUDENT | {"admission_date": 123456789}),
    ("/registrations", {"student_id": 0, "semester_id": 3}),
    ("/changes", REQUEST | {"change_type": "TRANSFER_MAJOR"}),
    ("/changes", REQUEST | {"target_class_id": 2}),
    ("/changes", REQUEST | {"reason": "a" * 501}),
    ("/changes", REQUEST | {"reason": "\t"}),
    ("/changes/1/review", REVIEW | {"review_note": ""}),
    ("/changes/1/review", REVIEW | {"decision": "PENDING"}),
    ("/semesters", SEMESTER | {"end_date": "2024-02-29"}),
    ("/classes", GROUP | {"entry_year": 10000}),
])
def test_invalid_data(client, db, path, payload):
    assert client.post("/api" + path, json=payload).status_code == 422
    assert not db.calls


@pytest.mark.parametrize(("path", "payload", "key"), [
    ("departments", DEPT, "department"),
    ("majors", MAJOR, "major"),
    ("classes", GROUP, "class"),
    ("semesters", SEMESTER, "semester"),
])
def test_catalog_add_and_rename(client, db, path, payload, key):
    db.replies = [[{key + "_id": 8}], [{key + "_id": 8}], []]
    assert client.post("/api/" + path, json=payload).json() == {key + "_id": 8}
    assert db.audits[0][1] == key.upper() + "_CREATE"
    assert client.patch(f"/api/{path}/8", json={key + "_name": "更名"}).json() == {"ok": True}
    assert db.calls[1][1] == ("更名", 8)
    assert client.patch(f"/api/{path}/8", json=payload).status_code == 422
    assert client.get("/api/" + path).json() == []


def test_student_routes_and_submission_use_session_actor(client, db):
    db.actor["role_code"] = "REGISTRAR"
    db.replies = [[{"student_id": 5}], [{"student_id": 5}], [{"registration_id": 7}], [{"request_id": 8}]]
    assert client.post("/api/students", json=STUDENT).json() == {"student_id": 5}
    assert db.calls[-1][1] == ("0001", "测试学生", "F", date(2025, 9, 1), 1, 1)
    assert client.patch("/api/students/5", json={"student_name": "更名", "gender": "F"}).json()["ok"]
    assert db.calls[-1][1] == ("更名", "F", 5)
    assert client.patch("/api/students/5", json=STUDENT).status_code == 422
    assert client.post("/api/registrations", json={"student_id": 5, "semester_id": 6}).json()["registration_id"] == 7
    assert db.calls[-1] == ("EXEC dbo.usp_RegisterStudent ?,?,?", (5, 6, 1))
    assert client.post("/api/changes", json=REQUEST).json()["request_id"] == 8
    assert db.calls[-1] == ("EXEC dbo.usp_SubmitChange ?,?,?,?,?", (1, "SUSPEND", None, "申请休学", 1))


@pytest.mark.parametrize(("valid", "duplicate", "status"), [
    (True, False, 200), (False, False, 422), (True, True, 409),
])
def test_semester_correction_keeps_registration_record(client, db, valid, duplicate, status):
    db.replies = [[{"student_id": 5}], [{"registration_id": 7}],
                  [{"semester_id": 6}] if valid else []]
    if valid:
        db.replies.append([{"registration_id": 8}] if duplicate else [])
    if status == 200:
        db.replies.append([])
    result = client.patch("/api/students/5", json={
        "student_name": "测试学生", "gender": "F", "registration_id": 7, "semester_id": 6,
    })
    assert result.status_code == status
    updates = [(sql, args) for sql, args in db.calls if sql.startswith("UPDATE dbo.Registration")]
    if status == 200:
        assert updates == [("UPDATE dbo.Registration SET semester_id=? WHERE registration_id=?", (6, 7))]
        assert db.audits[0][1:4] == ("REGISTRATION_UPDATE", "Registration", 7)
    else:
        assert updates == [] and db.audits == []


def test_approval_and_student_history(client, db):
    db.replies = [[{"request_id": 8, "status": "APPROVED"}], [{"student_id": 7}], [], [{"request_id": 8}]]
    assert client.post("/api/changes/8/review", json=REVIEW).json()["status"] == "APPROVED"
    assert db.calls[-1] == ("EXEC dbo.usp_ReviewChange ?,?,?,?", (8, "APPROVED", "同意", 1))
    assert client.get("/api/students/7").json() == {
        "student": {"student_id": 7}, "registrations": [], "changes": [{"request_id": 8}],
    }
    assert all(args == (7,) for _, args in db.calls[1:])


@pytest.mark.parametrize("path", ["students", "registrations", "changes"])
def test_query_pagination_and_safe_params(client, db, path):
    db.replies = [[{"row_total": 11, "student_id": 13}], [], [{"n": 11}]]
    key = "'_测试%"
    response = client.get("/api/" + path, params={"page": 2, "page_size": 10, "q": key})
    assert response.json() == {"total": 11, "items": [{"student_id": 13}]}
    sql, args = db.calls[0]
    assert key not in sql and args == (key, key, key, 10, 10)
    assert client.get(f"/api/{path}?page=2").json() == {"items": [], "total": 11}
    assert client.get(f"/api/{path}?page_size=101").status_code == 422


def test_reports_empty_term_and_rollup(client, db):
    today = {"today": date(2025, 9, 1)}
    db.replies = [[today], [], [], []]
    r = client.get("/api/reports").json()
    assert r["semester_id"] is None and r["student_count"] == r["pending_count"] == 0
    db.replies = [[today], []]
    assert client.get("/api/reports?semester_id=7").status_code == 404
    row = dict(student_count=4, active_count=1, suspended_count=1, withdrawn_count=1, graduated_count=1, registered_count=2)
    db.replies = [[today], [{"semester_id": 1}], [row, row], [{"pending": 1}, {"pending": 2}]]
    r = client.get("/api/reports?semester_id=1").json()
    assert r["student_count"] == 8 and r["registered_count"] == 4 and r["pending_count"] == 3


def test_multiline_notes_allowed_but_no_controls_in_codes(client, db):
    db.replies = [[{"request_id": 1}]]
    response = client.post("/api/changes", json=REQUEST | {"reason": "第一行\r\n第二行"})
    assert response.status_code == 200 and db.calls[-1][1][-2] == "第一行\n第二行"
    assert client.post("/api/students", json=STUDENT | {"student_no": "1\n2"}).status_code == 422
