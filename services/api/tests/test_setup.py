"""使用内存中的替身核对首次授权、配置保存与重新打开，不操作用户的真实数据库。"""
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

import provision
import setup_wizard
from app.main import app

BASE = "http://127.0.0.1:8081"
SETTINGS = {"server": "test", "database": "Campus", "sql_user": "", "sql_password": "", "trust_certificate": False}


@pytest.fixture
def wizard(tmp_path, monkeypatch):
    monkeypatch.delenv("CAMPUS_DB_CONNECTION", raising=False)
    wizard = setup_wizard.Wizard(tmp_path / "connection.bin")
    app.state.wizard = wizard
    yield wizard
    del app.state.wizard


def test_configure_requires_a_local_one_use_key(wizard, monkeypatch):
    connect = Mock(side_effect=[provision.NeedsAdmin(), "temporary-connection"])
    save = Mock()
    monkeypatch.setattr(provision, 'provision', connect)
    monkeypatch.setattr(setup_wizard, 'write_private', save)
    headers = {"X-Setup-Token": wizard.key, "X-Campus-Request": "1", "Origin": BASE}
    with TestClient(app, base_url=BASE) as c:
        assert c.get("/api/setup").json() == {"required": True, "locked": True}
        assert c.post("/api/setup", json=SETTINGS).status_code == 403
        for rejected in [{"Origin": "https://other.invalid"}, {"Host": "other.invalid"}, {"X-Setup-Token": "other"}]:
            assert c.post("/api/setup", json=SETTINGS, headers=headers | rejected).status_code == 403
        connect.assert_not_called()
        assert c.post("/api/setup", json=SETTINGS, headers=headers).json() == {"needs_admin": True}
        save.assert_not_called()
        setup = SETTINGS | {"admin_name": "tester", "admin_password": "test-only"}
        assert c.post("/api/setup", json=setup, headers=headers).json() == {"required": False}
        save.assert_called_once_with(wizard.file, SETTINGS)
        assert c.post("/api/setup", json=setup, headers=headers).status_code == 403
        assert c.get("/api/setup").json() == {"required": False}


def test_invalid_input_hidden(wizard):
    with TestClient(app, base_url=BASE) as c:
        resp = c.post("/api/setup", json={"admin_password": "sensitive", "sql_password":"sensitive"},
                      headers={"X-Campus-Request":"1", "X-Setup-Token":wizard.key})
        assert resp.status_code == 422 and "sensitive" not in resp.text


def test_restoring_configuration_never_returns_secrets(wizard, monkeypatch):
    wizard.file.touch()
    monkeypatch.setattr(setup_wizard, "read_private",
                        lambda _: SETTINGS | {"sql_user": "test-user", "sql_password": "sensitive"})
    connect = Mock(side_effect=provision.ProvisionError("连接不可用"))
    monkeypatch.setattr(provision, "provision", connect)
    wizard.restore(True)
    connect.assert_not_called()
    wizard.restore(False)
    with TestClient(app, base_url=BASE) as c:
        r = c.get("/api/setup",headers={"X-Setup-Token":wizard.key})
        assert r.json()["message"] == "连接不可用"
        assert r.json()["sql_user"] == "test-user"
        assert "sensitive" not in r.text and "sql_password" not in r.text
        assert "test-user" not in c.get("/api/setup").text
