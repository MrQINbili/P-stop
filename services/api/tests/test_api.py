"""进程内 ASGI 测试。用隔离的数据库边界核对 HTTP 契约，不启动服务端或访问业务库。"""

import secrets
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app import main, security
from app.db import Database, database_error
from app.routers import accounts

LOCAL = "http://127.0.0.1:8000"
HEADER = {"X-PStop-Request": "1"}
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
    {"X-PStop-Request": ""},
    {"Sec-Fetch-Site": "cross-site"},
])
def test_cross_origin_writes_blocked(client, header):
    assert client.post("/api/auth/logout", headers=header).status_code == 403
    assert client.post("/api/auth/logout", headers={"Origin": LOCAL}).status_code == 200


def test_unconfigured_returns_failure(monkeypatch):
    monkeypatch.delenv("PSTOP_DB_CONNECTION", raising=False)
    with TestClient(main.app, base_url=LOCAL, headers=HEADER) as c:
        response = c.get("/api/health")
        assert response.status_code == 503 and response.headers["cache-control"] == "no-store"
        assert c.get("/api/spaces").status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), [
    ("GET", "/users", None), ("GET", "/logs", None),
    ("POST", "/areas", {"area_name": "测试", "area_code": "A"}),
    ("PATCH", "/areas/1", {"is_enabled": False}),
    ("POST", "/spaces/batch", {"area_id": 1, "codes": ["A"], "space_type": "普通"}),
    ("PATCH", "/spaces/1", {"service_state": "REPAIR"}),
    ("POST", "/types", {"type_name": "车型"}),
    ("POST", "/packages", {"type_id": 1, "package_name": "套餐", "price": 1, "months": 1}),
    ("PATCH", "/packages/1", {"is_enabled": False}),
    ("POST", "/rules", {"type_id": 1, "first_minutes": 60, "first_fee": 5, "free_minutes": 20,
                        "step_minutes": 60, "step_fee": 1, "cap_minutes": 1440, "cap_fee": 28}),
    ("POST", "/cards/1/disable", None),
    ("PATCH", "/users/1", {"role_code": "ADMIN"}),
    ("POST", "/users", {"username": "a", "display_name": "甲", "role_code": "ADMIN",
                        "password": secrets.token_urlsafe()}),
])
def test_role_enforced_on_every_admin_operation(client, db, method, path, body):
    db.actor["role_code"] = "CASHIER"
    r = client.request(method, "/api" + path, json=body)
    assert r.status_code == 403 and not db.calls


@pytest.mark.parametrize(("path", "payload"), [
    ("/records/1/exit", {"expected_amount": -1}),
    ("/records/1/exit", {"expected_amount": "0.001"}),
    ("/records/1/exit", {"expected_amount": "1E10"}),
    ("/records/1/exit", {"expected_amount": "NaN"}),
    ("/records/1/exit", {"expected_amount": 0, "operator_id": 2}),
    ("/entries", {"plate": "豫A00001", "space_id": True}),
    ("/entries", {"plate": "ABC123", "space_id": 1}),
    ("/entries", {"plate": "　", "space_id": 1}),
    ("/cards", {"vehicle_id": 1, "package_id": 2, "confirmed_amount": 1, "channel": "OTHER"}),
    ("/areas", {"area_code": "x", "area_name": "🚗" * 33}),
    ("/spaces/batch", {"area_id": 1, "codes": ["A", "a"], "space_type": "普通"}),
    ("/spaces/batch", {"area_id": 1, "codes": [], "space_type": "普通"}),
])
def test_invalid_data_is_rejected_before_write(client, db, path, payload):
    assert client.post("/api" + path, json=payload).status_code == 422
    assert not db.calls


def test_entries_and_settlement_route_use_locked_procedures(client, db):
    db.replies = [[{"record_id": 19, "card_id": None}], [{"amount_due": Decimal("6.00"), "gross_fee": 6}],
                  [{"record_id": 19, "payment_id": 11}]]
    r = client.post("/api/entries", json={"plate": " 豫a·12345 ", "space_id": 3, "type_id": 2})
    assert r.json()["record_id"] == 19
    assert db.calls[-1] == ("EXEC dbo.usp_VehicleEntry ?,?,?,?", ("豫A12345", 3, 1, 2))
    assert client.get("/api/records/19/quote").status_code == 200
    assert "fn_ParkingQuote" in db.calls[-1][0] and db.calls[-1][1] == (19,)
    result = client.post("/api/records/19/exit", json={"expected_amount": "6.00", "channel": "WECHAT"})
    assert result.json()["payment_id"] == 11
    assert db.calls[-1][1] == (19, 1, Decimal("6.00"), "WECHAT")


def test_null_is_not_free(client, db):
    db.replies = [[{"amount_due": None, "gross_fee": 0}]]
    assert client.get("/api/records/1/quote").status_code == 409


def test_usage_locks_and_account_mutation(client, db):
    db.replies = [[{"floor_label": None, "area_name": "a", "is_enabled": True}], [{"busy": 1}]]
    assert client.patch("/api/areas/1", json={"is_enabled": False}).status_code == 409
    assert "XLOCK" in db.calls[0][0]
    db.replies = [[{"area_id": 1}], [{}], [{"service_state": "OPEN"}], [{"record_id": 2}]]
    assert client.patch("/api/spaces/1", json={"service_state": "REPAIR"}).status_code == 409
    for change in [{"role_code": "CASHIER"}, {"is_enabled": False}]:
        assert client.patch("/api/users/1", json=change).status_code == 409
    assert not db.audits


def test_publish_rule_cannot_backdate_or_mutate_old_version(client, db):
    now = datetime(2026, 1, 2)
    payload = dict(type_id=1, first_minutes=60, first_fee=5, free_minutes=20,
                   step_minutes=60, step_fee=1, cap_minutes=1440, cap_fee=28)
    db.replies = [[{"local_time": now}], [{"local_time": now}], [{"rule_id": 9}]]
    assert client.post("/api/rules", json={**payload, "effective_at": "2026-01-01T23:59:59"}).status_code == 422
    assert client.post("/api/rules", json={**payload, "free_minutes": 61}).status_code == 422
    assert client.post("/api/rules", json=payload).json() == {"rule_id": 9}
    assert "INSERT dbo.ChargingRule" in db.calls[-1][0] and db.calls[-1][1][1] == now
    assert db.audits[0][:4] == (1, "RULE_PUBLISH", "ChargingRule", 9)


def test_pagination_and_cashier_scope(client, db):
    db.actor["role_code"] = "CASHIER"
    db.replies = [[{"row_total": 12, "amount": 3}], [], [{"n": 12}]]
    search = "车牌'%"
    result = client.get("/api/payments", params={"plate": search, "page": 2, "page_size": 10})
    assert result.json() == {"items": [{"amount": 3}], "total": 12}
    statement, params = db.calls[0]
    assert search not in statement and "collected_by=?" in statement and params == (1, search, search, 10, 10)
    assert client.get("/api/payments?page=3&page_size=10").json() == {"items": [], "total": 12}
    assert client.get("/api/records?page_size=101").status_code == 422
    assert client.get("/api/logs?page=0").status_code == 422


def test_reports_fill_gaps_and_filter_payments(client, db):
    today = date(2026, 12, 21)
    db.actor["role_code"] = "CASHIER"
    db.replies = [
        [{"today": today}], [{"day_key": today, "n": 1}], [],
        [{"day_key": today, "channel": None, "total_revenue": 6, "payment_count": 1,
          "parking_revenue": 6, "card_revenue": 0},
         {"day_key": None, "channel": "CASH", "total_revenue": 6}],
    ]
    result = client.get("/api/reports").json()
    assert result["today"] == "2026-12-21" and len(result["days"]) == 7
    assert result["days"][0]["total_revenue"] == 0 and result["days"][-1]["entries"] == 1
    assert result["days"][-1]["total_revenue"] == 6
    assert result["channels"] == [{"channel": "CASH", "amount": 6}]
    assert "collected_by=?" in db.calls[-1][0] and db.calls[-1][1][-1] == db.actor["user_id"]
    assert client.get("/api/reports?date_from=2026-01-02&date_to=2026-01-01").status_code == 422


def test_driver_contract_reads_trailing_results_and_maps_native_failures():
    class Cursor:
        calls = 0
        description = None

        def execute(self, statement, values):
            assert statement == "EXEC test ?" and values == ("token",)

        def nextset(self):
            self.calls += 1
            self.description = [("answer",), ("amount",), ("paid_date",)]
            return self.calls < 2

        def fetchall(self):
            return [(7, Decimal("199999999999999999.88"), date(2026, 1, 1))]

    cursor = Cursor()
    assert Database(cursor).one("EXEC test ?", "token") == {
        "answer": 7, "amount": "199999999999999999.88", "paid_date": date(2026, 1, 1),
    }
    assert cursor.calls == 2
    for number, status in ((51404, 409), (51400, 403), (51508, 409), (None, 503), (51409, 404)):
        assert database_error(number).status_code == status


def test_report_date_and_pagination_boundaries(client, db):
    for invalid in ("2025-02-29", "1672531200"):
        assert client.get("/api/reports", params={"date_from": invalid}).status_code == 422
    db.replies = [[{"today": date(2026, 1, 1)}], [{"today": date(2026, 1, 1)}], [], [], []]
    assert client.get("/api/reports?date_from=2024-01-01&date_to=2025-01-01").status_code == 422
    result = client.get("/api/reports?date_from=2024-02-29&date_to=2024-02-29")
    assert result.json()["days"][0]["date"] == "2024-02-29"
    assert result.json()["channels"] == []


def test_cashier_cannot_read_or_replay_other_operators_receipts(client, db):
    db.actor["role_code"] = "CASHIER"
    db.replies = [
        [{"row_total": 1, "exited_by": 2, "gross_fee": 8, "amount_due": 5, "channel": "CASH", "payment_id": 3}],
        [{"exited_by": 2}],
        [{"card_id": 9}],
        [{"term_id": 1, "collected_by": 2, "amount": 120, "channel": "CASH", "paid_at": "2026-10-01"},
         {"term_id": 2, "collected_by": 1, "amount": 100, "channel": "WECHAT", "paid_at": "2026-11-01"}],
    ]
    stay = client.get("/api/records?status=closed").json()["items"][0]
    assert all(stay[k] is None for k in ("gross_fee", "amount_due", "channel", "payment_id"))
    assert client.post("/api/records/7/exit", json={"expected_amount": 5, "channel": "CASH"}).status_code == 409
    older, own = client.get("/api/cards/9/terms").json()
    assert (older["amount"], older["channel"], older["paid_at"]) == (None, None, None)
    assert (own["amount"], own["channel"]) == (100, "WECHAT")


def test_card_procedure_arguments_and_amount_precision(client, db):
    charge = {"package_id": 7, "confirmed_amount": "12.50", "channel": "CASH"}
    db.replies = [[{"card_id": 3, "term_id": 4}], [{"card_id": 3, "term_id": 6}], [{"card_id": 3}]]
    assert client.post("/api/cards", json={**charge, "vehicle_id": 8}).json()["card_id"] == 3
    assert db.calls[-1][1] == (8, 7, Decimal("12.50"), "CASH", 1)
    assert client.post("/api/cards/3/renew", json={**charge, "expected_term_id": 4}).json()["term_id"] == 6
    assert db.calls[-1][1] == (3, 4, 7, Decimal("12.50"), "CASH", 1)
    assert client.post("/api/cards/3/disable").json()["card_id"] == 3
    assert db.calls[-1] == ("EXEC dbo.usp_DisableMonthlyCard ?,?", (3, 1))


def test_connection_failure_does_not_leak_driver_messages(monkeypatch):
    import sys
    from types import SimpleNamespace

    class DriverError(Exception):
        native_error = 18456

    def fail(*args, **kwargs):
        raise DriverError("secret diagnostic details")

    module = SimpleNamespace(connect=fail, Error=DriverError, ConnectionStringParseError=ValueError)
    monkeypatch.setitem(sys.modules, "mssql_python", module)
    monkeypatch.setenv("PSTOP_DB_CONNECTION", "secret connection details")
    with TestClient(main.app, base_url=LOCAL) as c:
        result = c.get("/api/health")
        assert result.status_code == 503
        assert "secret" not in result.text
        DriverError.native_error = 51403
        result = c.get("/api/health")
        assert result.status_code == 409 and "车位" in result.json()["detail"]


def test_search_prioritizes_exact_plate_and_zero_fee_remains_visible(client, db):
    db.actor["role_code"] = "CASHIER"
    db.replies = [[{"row_total": 1, "plate": "豫A00001", "exited_by": 2, "payment_id": None,
                    "amount_due": "0.00", "gross_fee": "5.00", "channel": None}]]
    answer = client.get("/api/records", params={"status": "closed", "plate": " 豫a·00001 "})
    assert answer.json()["items"][0]["amount_due"] == "0.00"
    sql, args = db.calls[-1]
    assert "ORDER BY CASE WHEN x.plate=? THEN 0 ELSE 1 END" in sql
    assert args[0] == args[2] == "豫A00001"
