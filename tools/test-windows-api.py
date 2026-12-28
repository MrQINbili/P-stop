"""Run only against the disposable Windows LocalDB + loopback service prepared by CI."""

import json
import os
import re
import secrets
import sys
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from threading import Barrier
from urllib import error, parse, request


def test_origin():
    env = os.environ
    if not (__debug__ and sys.platform == "win32" and env.get("GITHUB_ACTIONS") == "true"
            and env.get("RUNNER_ENVIRONMENT") == "github-hosted" and env.get("RUNNER_OS") == "Windows"
            and re.fullmatch(r"\(localdb\)\\Campus[a-f0-9]{32}", env.get("CAMPUS_TEST_SERVER", ""), re.I)):
        raise SystemExit("Requires an isolated GitHub-hosted Windows LocalDB runner.")
    origin = env["CAMPUS_E2E_URL"].rstrip("/").removesuffix("/api")
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", origin):
        raise SystemExit("Expected an HTTP loopback URL with a port.")
    return origin


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Client:
    def __init__(self, origin):
        self.origin = origin
        self.opener = request.build_opener(
            request.ProxyHandler({}), NoRedirect(), request.HTTPCookieProcessor(CookieJar())
        )

    def call(self, method, path, body=None, expected=200):
        data = None if body is None else json.dumps(body).encode()
        headers = {"Content-Type": "application/json", "X-Campus-Request": "1", "Origin": self.origin}
        req = request.Request(self.origin + "/api" + path, data, headers, method=method)
        try:
            response = self.opener.open(req, timeout=45)
        except error.HTTPError as exc:
            response = exc
        with response:
            allowed = expected if isinstance(expected, tuple) else (expected,)
            if response.status not in allowed:
                # Never log the request body, auth cookie, or arbitrary server output.
                raise AssertionError(f"{method} {path.split('?')[0]} expected {expected}, got {response.status}")
            raw = response.read()
            assert b"password_hash" not in raw
            return json.loads(raw)

    def get(self, path, expected=200, **filters):
        query = "?" + parse.urlencode(filters) if filters else ""
        return self.call("GET", path + query, expected=expected)

    def post(self, path, body=None, expected=200):
        return self.call("POST", path, body, expected)

    def patch(self, path, body, expected=200):
        return self.call("PATCH", path, body, expected)


def accounts(admin, registrar):
    print("API: sessions, role isolation, password changes", flush=True)
    assert admin.get("/health")["ok"]
    admin.get("/auth/me", 401)
    actor = admin.post("/auth/login", {
        "username": os.environ["CAMPUS_E2E_ADMIN"], "password": os.environ["CAMPUS_E2E_PASSWORD"],
    })
    assert actor["role_code"] == "ADMIN"
    admin.patch(f"/users/{actor['user_id']}", {"is_enabled": False}, 409)
    login = {"username": "api-e2e-registrar", "password": secrets.token_urlsafe(24)}
    uid = admin.post("/users", {**login, "display_name": "API-E2E", "role_code": "REGISTRAR"})["user_id"]
    assert any(user["user_id"] == uid for user in admin.get("/users"))
    assert registrar.post("/auth/login", login)["user_id"] == uid
    registrar.get("/users", 403)
    registrar.get("/logs", 403)
    admin.patch(f"/users/{uid}", {"is_enabled": False})
    registrar.get("/auth/me", 401)
    admin.patch(f"/users/{uid}", {"is_enabled": True})
    registrar.post("/auth/login", login)
    new = secrets.token_urlsafe(24)
    registrar.post("/auth/password", {"current_password": login["password"], "new_password": new})
    registrar.get("/auth/me", 401)
    registrar.post("/auth/login", {**login, "password": new})
    assert registrar.get("/auth/me")["role_code"] == "REGISTRAR"
    return uid


def catalog(admin, registrar):
    print("API: directory and semester setup", flush=True)
    org = {"department_code": "API-E2E", "department_name": "接口测试院系"}
    registrar.post("/departments", org, 403)
    dept = admin.post("/departments", org)["department_id"]
    admin.post("/departments", org, 409)
    admin.patch(f"/departments/{dept}", {"department_name": "接口测试学院"})
    other = admin.post("/departments", {"department_code": "API-ALT", "department_name": "异动测试学院"})["department_id"]
    assert any(d["department_id"] == dept for d in registrar.get("/departments"))
    majors = [admin.post("/majors", {"department_id": uid, "major_code": f"API-M{i}",
                                    "major_name": f"测试专业{i}"})["major_id"]
              for i, uid in enumerate([dept, other])]
    admin.patch(f"/majors/{majors[0]}", {"major_name": "接口测试专业"})
    assert len(registrar.get("/majors")) >= 2
    report = admin.get("/reports")
    assert report["semester_id"] is None and report["student_count"] == 0
    today = report["today"]
    classes = [admin.post("/classes", {"major_id": major, "class_code": f"API-C{i}",
                                      "class_name": f"测试班{i}", "entry_year": int(today[:4])})["class_id"]
               for i, major in enumerate([majors[0], majors[0], majors[1]])]
    admin.patch(f"/classes/{classes[0]}", {"class_name": "接口测试班"})
    assert len(registrar.get("/classes")) >= 3
    term = admin.post("/semesters", {"semester_name": "接口临时学期",
                                   "start_date": today, "end_date": today})["semester_id"]
    admin.patch(f"/semesters/{term}", {"semester_name": "接口测试学期"})
    assert any(s["semester_id"] == term for s in registrar.get("/semesters"))
    return dept, classes, term, today


def change(client, student_id, kind, target=None, expected=200):
    return client.post("/changes", {"student_id": student_id, "change_type": kind,
                                   "target_class_id": target, "reason": "接口测试"}, expected)


def review(client, req, decision="APPROVED", expected=200):
    return client.post(f"/changes/{req['request_id']}/review", {
        "decision": decision, "review_note": "接口审批测试",
    }, expected)


def simultaneous(admin, registrar, task, field):
    ready = Barrier(2)

    def attempt(client):
        ready.wait(timeout=15)
        return task(client)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, [admin, registrar]))
    assert sum(field in r for r in results) == 1
    assert sum("detail" in r for r in results) == 1


def main():
    origin = test_origin()
    admin, registrar = Client(origin), Client(origin)
    uid = accounts(admin, registrar)
    dept, classes, term, today = catalog(admin, registrar)

    print("API: student files and concurrent enrollment", flush=True)
    student = dict(student_no="000API01", student_name="合成测试甲", gender="F", admission_date=today, class_id=classes[0])
    sid = registrar.post("/students", student)["student_id"]
    admin.post("/students", student, 409)
    admin.patch(f"/students/{sid}", {"status": "GRADUATED"}, 422)
    registrar.patch(f"/students/{sid}", {"student_name": "合成测试乙", "gender": "F"})
    assert admin.get("/students", q=student["student_no"], department_id=dept)["items"][0]["student_name"] == "合成测试乙"
    reg = dict(student_id=sid, semester_id=term)
    simultaneous(admin, registrar, lambda c: c.post("/registrations", reg, (200, 409)), "registration_id")
    assert registrar.get("/registrations", semester_id=term)["total"] == 1
    registered = registrar.get("/students", q=student["student_no"])["items"][0]
    assert registered["semester_id"] == term
    registration = registrar.get("/registrations", q=student["student_no"])["items"][0]
    registrar.patch(f"/students/{sid}", {"student_name":"合成测试乙","gender":"F",
        "registration_id":registration["registration_id"],"semester_id":2147483647}, 422)
    correction = {"student_name":"合成测试乙","gender":"F","registration_id":registration["registration_id"]}
    other_term = admin.post("/semesters", {"semester_name":"冲突测试学期","start_date":today,"end_date":today})["semester_id"]
    temp = registrar.post("/registrations", {"student_id":sid,"semester_id":other_term})["registration_id"]
    registrar.patch(f"/students/{sid}", {**correction,"semester_id":other_term}, 409)
    # 再次确认目标和原注册记录都保留。
    assert registrar.get("/registrations", semester_id=other_term)["items"][0]["registration_id"] == temp
    assert registrar.get("/registrations", semester_id=term)["items"][0]["registration_id"] == registration["registration_id"]

    print("API: administrator approval, rejection, no duplicate pending requests", flush=True)
    own = change(admin, sid, "SUSPEND")
    review(registrar, own, expected=403)
    second = Client(origin)
    second.post("/auth/login", {"username": os.environ["CAMPUS_E2E_ADMIN"], "password": os.environ["CAMPUS_E2E_PASSWORD"]})
    review(second, own, "REJECTED")
    reviewer = Client(origin)
    login = {"username": "api-e2e-reviewer", "password": secrets.token_urlsafe(24)}
    rid = admin.post("/users", {**login, "display_name": "接口复核", "role_code": "ADMIN"})["user_id"]
    reviewer.post("/auth/login", login)
    assert registrar.get(f"/students/{sid}")["student"]["status"] == "ACTIVE"
    change(registrar, sid, "TRANSFER_CLASS", classes[2], 409)
    req = change(registrar, sid, "TRANSFER_CLASS", classes[1])
    change(admin, sid, "SUSPEND", expected=409)
    assert admin.get("/changes", status="PENDING")["total"] == 1
    simultaneous(admin, reviewer, lambda c: review(c, req, expected=(200, 409)), "request_id")
    review(admin, req, expected=409)
    assert admin.get(f"/students/{sid}")["student"]["class_id"] == classes[1]

    print("API: historical class, suspension, resumption, graduation and withdrawal", flush=True)
    review(admin, change(registrar, sid, "TRANSFER_MAJOR", classes[2]))
    detail = registrar.get(f"/students/{sid}")
    assert detail["student"]["class_id"] == classes[2]
    assert detail["registrations"][0]["class_id"] == classes[0]
    report = registrar.get("/reports", semester_id=term)
    original = next(d for d in report["departments"] if d["department_id"] == dept)
    assert original["registered_count"] == 1 and original["student_count"] == 0
    review(admin, change(registrar, sid, "SUSPEND"))
    registrar.post("/registrations", reg, 409)
    assert registrar.get(f"/students/{sid}")["student"]["status"] == "SUSPENDED"
    review(admin, change(registrar, sid, "RESUME"))
    review(admin, change(registrar, sid, "GRADUATE"))
    change(registrar, sid, "SUSPEND", expected=409)
    alternate = registrar.post("/students", {**student, "student_no": "000API02"})["student_id"]
    review(admin, change(registrar, alternate, "WITHDRAW"))
    report = registrar.get("/reports")
    assert report["graduated_count"] == report["withdrawn_count"] == 1
    assert report["pending_count"] == report["active_count"] == 0
    logs = admin.get("/logs", page_size=100)["items"]
    assert {"REGISTER", "STUDENT_UPDATE", "CHANGE_REJECT", "CHANGE_APPROVE"} <= {r["action_code"] for r in logs}
    for client in [registrar, reviewer, second]:
        client.post("/auth/logout")
        client.get("/auth/me", 401)
    for user_id in (uid, rid):
        admin.patch(f"/users/{user_id}", {"is_enabled": False})
    admin.post("/auth/logout")
    print("PASS - university records API end-to-end checks")


if __name__ == "__main__":
    main()
