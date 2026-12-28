"""初始化隔离测试。Windows 真实 SQL Server 路径另由手动联调测试负责。"""

import re
from contextlib import contextmanager
from unittest.mock import Mock

import pytest

import provision as p
from app.security import verify_password

SERVER = r"(localdb)\CampusTest"
PIPE = r"np:\\.\pipe\LOCALDB#F365A78E\tsql\query"
ADMIN = {"admin_name": "学籍负责人", "admin_password": "for-tests-only"}


def test_connection_options():
    integrated = p.make_connection(r"server\SQLEXPRESS", "Campus")
    assert "Trusted_Connection=yes" in integrated and "Encrypt=yes" in integrated
    assert "TrustServerCertificate=no" in integrated
    credentials = p.make_connection("tcp:server,1433", "学籍系统", "a;b", "x};Trusted_Connection=yes;", True)
    assert "UID={a;b};PWD={x}};Trusted_Connection=yes;};Encrypt=yes;TrustServerCertificate=yes;" in credentials
    for instance in (SERVER, PIPE):
        assert "Encrypt=no" in p.make_connection(instance, "学籍系统")


@pytest.mark.parametrize("values", [
    ("host;Encrypt=no", "Campus"), ("host", "Campus]"), ("host", "x;foo"), ("host", "x\n"),
    ("host,0", "x"), ("host,65536", "x"), (r"np:\\remote\pipe\q", "x"),
    ("host", "x", "uid"), ("host", "x", "", "password"), ("host", "x", "uid", "p\0x"),
    ("host", "x", "", "", "false"), (SERVER, "x", "uid", "password"),
])
def test_invalid_connection(values):
    with pytest.raises(p.ProvisionError):
        p.make_connection(*values)


@pytest.mark.parametrize("target", ["master", "TEMPDB", "msdb", "Model", "distribution"])
def test_system_db_never_connected(target, monkeypatch):
    session = Mock()
    monkeypatch.setattr(p, "_session", session)
    with pytest.raises(p.ProvisionError):
        p.provision(SERVER, target, **ADMIN)
    session.assert_not_called()


def test_other_versions_do_not_initialize():
    db = Mock()
    db.one.return_value = {"db_id": None, "major": 16}
    with pytest.raises(p.ProvisionError, match="SQL Server 2025"):
        p._ensure_database(db, SERVER, "Campus", True)
    db.query.assert_not_called()


def test_no_creation_on_probe_and_no_credentials_in_error(monkeypatch):
    db = Mock()
    db.one.return_value = {"db_id": None, "major": 17, "local_db": 0}
    with pytest.raises(p.NeedsAdmin):
        p._ensure_database(db, "host", "Campus", False)
    db.query.assert_not_called()
    p._ensure_database(db, "host", "Campus", True)
    db.query.assert_called_once_with("CREATE DATABASE [Campus]")
    monkeypatch.setattr(p, "_session", Mock(side_effect=Exception("sensitive")))
    with pytest.raises(p.ProvisionError) as exc:
        p.provision("host", "Campus", "uid", "sensitive")
    assert "sensitive" not in str(exc.value)


def test_contract_matches_dictionary():
    scripts = p._sources()
    assert len(scripts) == 14
    assert not any(re.search(r"(?im)^GO$|\b(?:DROP|DELETE|COMMIT|ROLLBACK)\s", s)
                   for s in scripts[:1])
    assert not any(re.search(r"(?im)^GO$", s) for s in scripts)
    # 以已提交的字段字典分别核对列名、类型、空值、自增和对象类型。
    dictionary = (p._DATABASE.parent / "docs/字段字典.md").read_text(encoding="utf-8")
    columns, objects = [], []
    for name, body in re.findall(r"## \d+\. .*? · (\w+)\n(.*?)(?=## |\Z)", dictionary, re.S):
        objects.append(dict(name=name, owner_name="dbo", kind="U"))
        for row in body.splitlines():
            if re.match(r"^\|[a-z]", row):
                _, field, typ, null, key, _, _ = row.split("|")
                columns.append(dict(tbl=name, col_name=field, sql_type=typ, is_nullable=null == "是",
                                    is_identity="IDENTITY" in key))
    for script in scripts[1:]:
        for name in re.findall(r"CREATE OR ALTER \w+ dbo\.(\w+)", script):
            kind = {"usp": "P", "fn": "FN", "v": "V"}[name.split("_")[0]]
            objects.append(dict(name=name, owner_name="dbo", kind=kind))
    assert len(columns) == 60 and len(objects) == 19
    db = Mock()
    indexes = [dict(name=k, tbl=t) for k, t in re.findall(r"INDEX (\w+) ON dbo\.\[(\w+)\]", dictionary)]
    assert len(indexes) == 4
    db.query.side_effect = [columns, indexes]
    db.one.return_value = {"fk": 15, "ck": 14, "uq": 23}
    assert len(p._validate(db, objects, scripts)) == 10
    for wrong in [objects[:-1], [dict(objects[0], owner_name="other"), *objects[1:]]]:
        with pytest.raises(p.ProvisionError):
            p._validate(db, wrong, scripts)
    db.query.side_effect = [columns, indexes[:-1]]
    with pytest.raises(p.ProvisionError):
        p._validate(db, objects, scripts)
    db.query.side_effect = [columns, [dict(columns[0], is_nullable=True), *columns[1:]], columns]
    db.one.return_value["uq"] -= 1
    with pytest.raises(p.ProvisionError):
        p._validate(db, objects, scripts)
    db.one.return_value["uq"] += 1
    with pytest.raises(p.ProvisionError):
        p._validate(db, objects, scripts)
    columns.pop()
    with pytest.raises(p.ProvisionError):
        p._validate(db, objects, scripts)


@pytest.fixture
def sessions(monkeypatch):
    master, target = Mock(), Mock()
    master.one.return_value = dict(db_id=5, major=17, local_db=1)
    target.one.return_value = dict(id=5, visible=1, upgraded=False)

    @contextmanager
    def session(connection, *, autocommit):
        yield master if autocommit else target

    monkeypatch.setattr(p, "_session", session)
    return master, target


def test_partial_and_foreign_databases_not_touched(sessions):
    _, target = sessions
    target.query.side_effect = [[], [dict(name="UserAccount", kind="U", owner_name="dbo")]]
    with pytest.raises(p.ProvisionError, match="不是完整"):
        p.provision(SERVER, "Campus", **ADMIN)
    assert target.query.call_count == 2


@pytest.mark.parametrize("name,password", [("", "temporary"), ("   ", "temporary"), ("user", ""),
                                             ("user", "short"), ("user", " " * 10), ("𠮷" * 33, "temporary")])
def test_invalid_admin_prevents_database_creation(sessions, name, password):
    master, target = sessions
    with pytest.raises(p.ProvisionError):
        p.provision(SERVER, "Campus", admin_name=name, admin_password=password)
    master.one.assert_not_called()
    target.query.assert_not_called()


def test_probe_then_seed_then_restart(sessions, monkeypatch):
    _, target = sessions
    monkeypatch.setattr(p, "_validate", lambda *args: ["Role", "SysUser"])
    scripts = p._sources()
    # 首次空库不提供管理员时，只探测并退出。
    target.query.side_effect = [[], []]
    with pytest.raises(p.NeedsAdmin):
        p.provision(SERVER, "Campus")
    assert target.query.call_count == 2
    target.reset_mock()
    target.query.side_effect = [[], [], *([[]] * len(scripts)), [{}], [], [], []]
    connection = p.provision(SERVER, "Campus", **ADMIN)
    assert ADMIN["admin_password"] not in connection
    seed, login, digest = target.query.call_args.args
    assert login == ADMIN["admin_name"] and verify_password(digest, ADMIN["admin_password"])
    assert "'ADMIN'" in seed and "'REGISTRAR'" in seed
    assert len(re.findall(r"INSERT dbo", seed)) == 2
    assert "INSERT dbo.Student" not in seed
    # 即使重复传管理员信息也不得覆盖已有账号或重新运行种子。
    target.reset_mock()
    target.query.side_effect = [[], [{}], [{}], [{}]]
    assert p.provision(SERVER, "Campus", **ADMIN) == connection
    assert target.query.call_count == 4
    for rows, error in (([], p.NeedsAdmin), ([{}], p.ProvisionError)):
        target.query.side_effect = [[], [{}], [], rows]
        with pytest.raises(error) as failed:
            p.provision(SERVER, "Campus")
        assert type(failed.value) is error
