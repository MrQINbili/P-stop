"""Exercise the actual CMD launcher on a disposable GitHub Windows runner."""

import json
import os
import re
import secrets
import subprocess
import sys
import time
from contextlib import contextmanager
from http.cookiejar import CookieJar
from pathlib import Path
from urllib import error, request

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "services" / "api"
STATE = API / ".campus"
SESSION = STATE / "running.bin"
CONFIG = STATE / "connection.bin"


def check_runner():
    env = os.environ
    if not (__debug__ and sys.platform == "win32" and env.get("GITHUB_ACTIONS") == "true"
            and env.get("RUNNER_ENVIRONMENT") == "github-hosted" and env.get("RUNNER_OS") == "Windows"
            and re.fullmatch(r"\(localdb\)\\Campus[a-f0-9]{32}", env.get("CAMPUS_TEST_SERVER", ""), re.I)
            and re.fullmatch(r"np:\\\\\.\\pipe\\LOCALDB#[a-f0-9]+\\tsql\\query", env.get("CAMPUS_TEST_PIPE", ""), re.I)):
        raise SystemExit("Expected the temporary Windows LocalDB instance created by this CI run.")
    if CONFIG.exists() or SESSION.exists() or env.get("CAMPUS_DB_CONNECTION"):
        raise SystemExit("Refusing to reuse existing application state.")


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Browser:
    def __init__(self, port):
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise RuntimeError("Invalid launcher port")
        self.origin = f"http://127.0.0.1:{port}"
        self.http = request.build_opener(request.ProxyHandler({}), NoRedirect(),
                                         request.HTTPCookieProcessor(CookieJar()))

    def api(self, path, body=None, token=None):
        headers = {"Origin": self.origin, "X-Campus-Request": "1", "Content-Type": "application/json"}
        if token:
            headers["X-Setup-Token"] = token
        data = None if body is None else json.dumps(body).encode()
        req = request.Request(self.origin + "/api/" + path, data, headers)
        with self.http.open(req, timeout=120) as response:
            return json.load(response)


@contextmanager
def command():
    # Use the exact child PID only. A timed out second launch must not leave a server behind.
    system = Path(os.environ["SystemRoot"]) / "System32"
    child = subprocess.Popen(
        [system / "cmd.exe", "/d", "/c", "一键启动.cmd"], cwd=ROOT,
        env={**os.environ, "CAMPUS_NO_BROWSER": "1", "PYTHONUTF8": "1"},
        stdin=subprocess.DEVNULL,
    )
    try:
        yield child
    finally:
        if child.poll() is None:
            subprocess.run(
                [system / "taskkill.exe", "/PID", str(child.pid), "/T", "/F"],
                check=True, timeout=30, stdout=subprocess.DEVNULL,
            )
            child.wait(timeout=30)


def wait_ready(child, previous):
    from local_settings import read_private

    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise RuntimeError(f"Launcher exited during startup (exit {child.returncode})")
        try:
            if SESSION.read_bytes() != previous:
                state = read_private(SESSION)
                browser = Browser(state["port"])
                with browser.http.open(browser.origin + "/", timeout=5) as page:
                    assert b'id="app"' in page.read(), "Missing Vue application shell"
                return browser, state["fragment"]
        except (FileNotFoundError, PermissionError, error.URLError, TimeoutError):
            # The launcher publishes the private session just before Uvicorn starts listening.
            pass
        time.sleep(0.25)
    raise TimeoutError("No new usable launcher session within 150 seconds")


def configure(browser, fragment, admin, password):
    from local_settings import read_private

    assert fragment.startswith("#setup=")
    token = fragment.removeprefix("#setup=")
    assert browser.api("setup").get("locked") is True
    assert browser.api("setup", token=token)["required"] is True
    form = {"database": "CampusCI_" + secrets.token_hex(8), "server": os.environ["CAMPUS_TEST_SERVER"]}
    try:
        probe = browser.api("setup", form, token)
    except error.HTTPError as exc:
        if exc.code != 400:
            raise
        print("LocalDB instance name probe failed; retrying the local pipe", flush=True)
        form["server"] = os.environ["CAMPUS_TEST_PIPE"]
        probe = browser.api("setup", form, token)
    assert probe == {"needs_admin": True} and not CONFIG.exists(), "Unexpected first-run probe"
    print("Launcher: create dedicated database and first administrator", flush=True)
    # Exercise the real first-launch form. Keep the one-time token out of arguments and logs.
    env = dict(os.environ, CAMPUS_E2E_ADMIN=admin, CAMPUS_E2E_PASSWORD=password, CAMPUS_E2E_URL=browser.origin,
               CAMPUS_SETUP_FRAGMENT=fragment, CAMPUS_SETUP_INSTANCE=form["server"], CAMPUS_SETUP_NAME=form["database"])
    subprocess.run(["node", "apps/admin/tests/live.mjs", "--setup"], cwd=ROOT, env=env, check=True, timeout=180)
    saved = read_private(CONFIG)
    assert saved["database"] == form["database"] and saved["server"] == form["server"]
    assert not saved.get("sql_user") and "admin_password" not in saved and "admin_name" not in saved
    assert browser.api("setup") == {"required": False} and browser.api("health")["ok"]


def check_demo(browser, admin, password):
    browser.api("auth/login", {"username": admin, "password": password})
    original = browser.api("students")["total"]

    def import_rows(answer):
        subprocess.run(["cmd.exe", "/d", "/c", "一键导入演示数据.cmd"], cwd=ROOT,
                       input=answer + b"\r\n\r\n", timeout=120, check=True)

    import_rows(b"N")
    assert browser.api("students")["total"] == original
    import_rows(b"Y")
    import_rows(b"Y")
    assert browser.api("students")["total"] == original + 120
    assert browser.api("students?q=UI2026001")["total"] == 1
    for path, code, count in [("departments","department_code",3), ("majors","major_code",6),
                             ("classes","class_code",24)]:
        assert sum(r[code].startswith("DEMO-") for r in browser.api(path)) == count
    assert browser.api("registrations?q=DEMO-")["total"] == 234
    assert browser.api("changes?q=DEMO-")["total"] == 11
    pending = browser.api("changes?q=DEMO-&status=PENDING")
    assert pending["total"] == 3
    moved = browser.api("students?q=DEMO-001")["items"][0]
    history = browser.api(f"students/{moved['student_id']}")["registrations"]
    assert len(history) == 2 and all(r["class_id"] != moved["class_id"] for r in history)
    req = pending["items"][0]["request_id"]
    browser.api(f"changes/{req}/review", {"decision":"APPROVED", "review_note":"演示复核"})
    semester = next(t for t in browser.api("semesters") if t["semester_name"].startswith("演示学期") and t["is_current"])
    student = browser.api("students?q=DEMO-010")["items"][0]
    browser.api("registrations", {"student_id":student["student_id"], "semester_id":semester["semester_id"]})
    import_rows(b"Y")
    assert browser.api("changes?q=DEMO-&status=PENDING")["total"] == 2
    assert browser.api("registrations?q=DEMO-")["total"] == 235
    print("PASS - demo import, cancel, repeat, historical class, live review and registration")


def simulate_old_review_rules():
    from local_settings import read_private
    from provision import _session, _sources, make_connection

    # 只在 check_runner 守护的临时库中，重现旧版约束和过程。
    with _session(make_connection(**read_private(CONFIG)), autocommit=False) as db:
        db.query("""DECLARE @name sysname, @definition nvarchar(max);
                    SELECT @name=name, @definition=definition FROM sys.check_constraints
                    WHERE parent_object_id=OBJECT_ID(N'dbo.ChangeRequest')
                      AND definition LIKE N'%reviewed_at%';
                    DECLARE @sql nvarchar(max)=N'ALTER TABLE dbo.ChangeRequest DROP CONSTRAINT '+QUOTENAME(@name)
                      +N'; ALTER TABLE dbo.ChangeRequest ADD CHECK ('+@definition
                      +N' AND (reviewed_by IS NULL OR reviewed_by <> submitted_by));';
                    EXEC sys.sp_executesql @sql;""")
        proc = next(s for s in _sources() if s.startswith("CREATE OR ALTER PROCEDURE dbo.usp_ReviewChange"))
        block = """        IF EXISTS (SELECT 1 FROM dbo.ChangeRequest
                     WHERE request_id=@request_id AND submitted_by=@operator_id)
            THROW 51400, N'申请人不能审核本人的申请。', 1;
"""
        db.query(proc.replace("        SET @now = dbo.fn_LocalNow();", block+"        SET @now = dbo.fn_LocalNow();", 1))
    print("Launcher: installed legacy review rules for upgrade regression", flush=True)


def main():
    check_runner()
    sys.path.insert(0, str(API))
    admin = "ci-admin-" + secrets.token_hex(6)
    password = secrets.token_urlsafe(32)
    # Never write these child-only variables into the runner's shared environment file.
    env = dict(os.environ, CAMPUS_E2E_ADMIN=admin, CAMPUS_E2E_PASSWORD=password, PYTHONUTF8="1")

    print("Launcher: start with no saved configuration", flush=True)
    with command() as child:
        browser, fragment = wait_ready(child, None)
        configure(browser, fragment, admin, password)
        session = SESSION.read_bytes()
        print("Launcher: second double-click must reuse the original process", flush=True)
        with command() as another:
            assert another.wait(timeout=90) == 0
        assert child.poll() is None and SESSION.read_bytes() == session


    simulate_old_review_rules()
    print("Launcher: restart, restore DPAPI configuration and verify retained data", flush=True)
    with command() as child:
        browser, fragment = wait_ready(child, session)
        assert fragment == "" and browser.api("setup") == {"required": False}
        assert browser.api("auth/login", {"username": admin, "password": password})["role_code"] == "ADMIN"
        subprocess.run([sys.executable, "tools/test-windows-api.py"], cwd=ROOT, check=True,
                       env=dict(env, CAMPUS_E2E_URL=browser.origin), timeout=300)
        assert any(area["department_code"] == "API-E2E" for area in browser.api("departments"))
        browser.api("auth/logout", {})
        print("Launcher: live browser checks", flush=True)
        subprocess.run(["node", "apps/admin/tests/live.mjs"], cwd=ROOT, check=True,
                       env=dict(env, CAMPUS_E2E_URL=browser.origin), timeout=300)
        check_demo(browser, admin, password)
    print("PASS - Windows startup, setup, restart, retention, API and UI")


if __name__ == "__main__":
    try:
        main()
    except error.HTTPError as exc:
        # No redirects, request bodies, passwords, tokens or server responses in CI diagnostics.
        raise SystemExit(f"Local application returned HTTP {exc.code} at {exc.url.split('/')[-1]}") from None
