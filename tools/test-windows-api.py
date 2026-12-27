"""Run only against the disposable Windows LocalDB + loopback service prepared by CI."""

import json
import os
import re
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from http.cookiejar import CookieJar
from threading import Barrier
from urllib import error, parse, request


def test_origin():
    env = os.environ
    if not (__debug__ and sys.platform == "win32" and env.get("GITHUB_ACTIONS") == "true"
            and env.get("RUNNER_ENVIRONMENT") == "github-hosted" and env.get("RUNNER_OS") == "Windows"
            and re.fullmatch(r"\(localdb\)\\PStop[a-f0-9]{32}", env.get("PSTOP_TEST_SERVER", ""), re.I)):
        raise SystemExit("Requires an isolated GitHub-hosted Windows LocalDB runner.")
    origin = env["PSTOP_E2E_URL"].rstrip("/").removesuffix("/api")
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
        headers = {"Content-Type": "application/json", "X-PStop-Request": "1", "Origin": self.origin}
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
            return json.loads(raw, parse_float=Decimal)

    def get(self, path, expected=200, **filters):
        query = "?" + parse.urlencode(filters) if filters else ""
        return self.call("GET", path + query, expected=expected)

    def post(self, path, body=None, expected=200):
        return self.call("POST", path, body, expected)

    def patch(self, path, body, expected=200):
        return self.call("PATCH", path, body, expected)


def accounts(admin, cashier):
    print("API: sessions, role isolation, password changes", flush=True)
    assert admin.get("/health")["ok"]
    admin.get("/auth/me", 401)
    actor = admin.post("/auth/login", {
        "username": os.environ["PSTOP_E2E_ADMIN"], "password": os.environ["PSTOP_E2E_PASSWORD"],
    })
    assert actor["role_code"] == "ADMIN"
    admin.patch(f"/users/{actor['user_id']}", {"is_enabled": False}, 409)
    login = {"username": "api-e2e-cashier", "password": secrets.token_urlsafe(24)}
    uid = admin.post("/users", {**login, "display_name": "API-E2E", "role_code": "CASHIER"})["user_id"]
    assert any(user["user_id"] == uid for user in admin.get("/users"))
    assert cashier.post("/auth/login", login)["user_id"] == uid
    cashier.get("/users", 403)
    cashier.get("/logs", 403)
    admin.patch(f"/users/{uid}", {"is_enabled": False})
    cashier.get("/auth/me", 401)
    admin.patch(f"/users/{uid}", {"is_enabled": True})
    cashier.post("/auth/login", login)
    new = secrets.token_urlsafe(24)
    cashier.post("/auth/password", {"current_password": login["password"], "new_password": new})
    cashier.get("/auth/me", 401)
    cashier.post("/auth/login", {**login, "password": new})
    assert cashier.get("/auth/me")["role_code"] == "CASHIER"
    return uid


def facility(admin, cashier):
    print("API: spaces, batch rollback and rate validation", flush=True)
    area = admin.post("/areas", {"area_code": "API-E2E", "area_name": "API-E2E"})["area_id"]
    batch = {"area_id": area, "codes": ["E-1", "E-2"], "space_type": "普通"}
    cashier.post("/spaces/batch", batch, 403)
    admin.post("/spaces/batch", batch)
    admin.post("/spaces/batch", {**batch, "codes": ["E-3", "E-1"]}, 409)
    slots = {s["code"]: s["space_id"] for s in admin.get("/spaces") if s["area_id"] == area}
    assert slots.keys() == set(batch["codes"])
    admin.patch(f"/spaces/{slots['E-2']}", {"service_state": "REPAIR"})
    default = next(t["type_id"] for t in admin.get("/types") if t["type_name"] == "小型汽车")
    type_id = admin.post("/types", {"type_name": "API-E2E"})["type_id"]
    # Zero free minutes allow real positive settlement without modifying the database clock.
    rule = dict(type_id=type_id, free_minutes=0, first_minutes=60, first_fee=5,
                step_minutes=60, step_fee=1, cap_minutes=1440, cap_fee=28)
    cashier.post("/rules", rule, 403)
    admin.post("/rules", {**rule, "step_minutes": 0}, 422)
    rule_id = admin.post("/rules", rule)["rule_id"]
    assert any(r["rule_id"] == rule_id and r["is_current"] for r in admin.get("/rules"))
    return area, slots, default, rule


def contend(admin, cashier, area, slots, default):
    print("API: simultaneous entries and free exit", flush=True)
    data = dict(space_id=slots["E-1"], type_id=default)
    admin.post("/entries", {**data, "plate": " "}, 422)
    admin.post("/entries", {**data, "plate": "豫Z9EA01", "space_id": slots["E-2"]}, 409)
    ready = Barrier(2)

    def enter(client, plate):
        ready.wait(timeout=15)
        return client.post("/entries", {**data, "plate": plate}, (200, 409))

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(enter, [admin, cashier], ["豫Z9EA01", "豫Z9EA02"]))
    assert sum("detail" in result for result in results) == 1
    record = next(r["record_id"] for r in results if "record_id" in r)
    active = admin.get("/records", status="active", plate="豫Z9EA")
    assert active["total"] == 1 and active["items"][0]["record_id"] == record
    assert next(a["occupied_count"] for a in admin.get("/areas") if a["area_id"] == area) == 1
    admin.patch(f"/areas/{area}", {"is_enabled": False}, 409)
    admin.patch(f"/spaces/{slots['E-1']}", {"service_state": "REPAIR"}, 409)
    quote = cashier.get(f"/records/{record}/quote")
    assert Decimal(quote["amount_due"]) == 0
    receipt = cashier.post(f"/records/{record}/exit", {"expected_amount": 0, "channel": None})
    assert receipt["payment_id"] is None
    assert admin.get("/payments", plate="豫Z9EA")["total"] == 0


def settle(admin, cashier, space_id, rule):
    print("API: rate snapshot, amount checks, idempotent paid exit", flush=True)
    plate = "豫Z9EB01"
    data = dict(plate=plate, space_id=space_id, type_id=rule["type_id"])
    entry = cashier.post("/entries", data)
    path = f"/records/{entry['record_id']}"
    deadline = time.monotonic() + 15
    while cashier.get(path + "/quote")["total_seconds"] < 1:
        if time.monotonic() > deadline:
            raise AssertionError("Database clock did not advance")
        time.sleep(0.2)
    admin.post("/rules", {**rule, "first_fee": 7})
    quote = cashier.get(path + "/quote")
    assert quote["rule_id"] == entry["rule_id"] and Decimal(quote["amount_due"]) == 5
    charge = {"expected_amount": 5, "channel": "CASH"}
    cashier.post(path + "/exit", {**charge, "expected_amount": 7}, 409)
    first = cashier.post(path + "/exit", charge)
    assert first["payment_id"] and first == cashier.post(path + "/exit", charge)
    cashier.get(path + "/quote", 404)
    history = admin.get("/records", plate=plate, status="closed")
    assert history["total"] == 1 and history["items"][0]["payment_id"] == first["payment_id"]
    payments = cashier.get("/payments", plate=plate, kind="parking")
    assert payments["total"] == 1 and Decimal(payments["items"][0]["amount"]) == 5


def cards(admin, cashier, space_id, rule):
    print("API: card payment, coverage, renewal replay and disable", flush=True)
    plate = "豫Z9EC01"
    vehicle = admin.post("/vehicles", {"plate": plate, "type_id": rule["type_id"]})["vehicle_id"]
    assert cashier.get("/vehicles", plate=plate)["items"][0]["vehicle_id"] == vehicle
    pkg = dict(type_id=rule["type_id"], package_name="API-E2E", months=1, price="12.50")
    package = admin.post("/packages", pkg)["package_id"]
    assert any(row["package_id"] == package for row in cashier.get("/packages"))
    charge = dict(package_id=package, confirmed_amount="12.50", channel="WECHAT")
    issue = admin.post("/cards", {**charge, "vehicle_id": vehicle})
    path = f"/cards/{issue['card_id']}"
    assert cashier.get("/cards", plate=plate)["items"][0]["status"] == "ACTIVE"
    record = cashier.post("/entries", {"plate": plate, "space_id": space_id})["record_id"]
    quote = cashier.get(f"/records/{record}/quote")
    assert quote["covered_seconds"] == quote["total_seconds"] and Decimal(quote["amount_due"]) == 0
    cashier.post(f"/records/{record}/exit", {"expected_amount": 0})
    renew = {**charge, "expected_term_id": issue["term_id"]}
    assert cashier.post(path + "/renew", renew)["valid_from"] == issue["valid_until"]
    cashier.post(path + "/renew", renew, 409)
    terms = cashier.get(path + "/terms")
    assert len(terms) == 2 and terms[1]["amount"] is None
    assert cashier.get("/payments", plate=plate, kind="card")["total"] == 1
    assert admin.get("/payments", plate=plate, kind="card")["total"] == 2
    cashier.post(path + "/disable", expected=403)
    admin.post(path + "/disable")
    assert cashier.get("/cards", plate=plate)["items"][0]["status"] == "DISABLED"
    admin.patch(f"/packages/{package}", {"is_enabled": False})


def main():
    origin = test_origin()
    admin, cashier = Client(origin), Client(origin)
    uid = accounts(admin, cashier)
    area, slots, default, rule = facility(admin, cashier)
    contend(admin, cashier, area, slots, default)
    settle(admin, cashier, slots["E-1"], rule)
    cards(admin, cashier, slots["E-1"], rule)
    print("API: cashier report, audit and session logout", flush=True)
    stats = cashier.get("/reports")
    assert sum(Decimal(day["total_revenue"]) for day in stats["days"]) == Decimal("17.50")
    assert sum(Decimal(row["amount"]) for row in stats["channels"]) == Decimal("17.50")
    logs = admin.get("/logs", page_size=100)["items"]
    assert {"RULE_PUBLISH", "CARD_RENEW", "EXIT"} <= {log["action_code"] for log in logs}
    cashier.post("/auth/logout")
    cashier.get("/auth/me", 401)
    admin.patch(f"/users/{uid}", {"is_enabled": False})
    admin.patch(f"/areas/{area}", {"is_enabled": False})
    admin.post("/auth/logout")
    print("PASS - Windows API end-to-end checks", flush=True)


if __name__ == "__main__":
    main()
