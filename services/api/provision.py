"""首次配置与非破坏性启动检查。驱动只在 Windows 实际连接时载入。"""

import os
import re
from contextlib import contextmanager
from pathlib import Path

from app.db import Database
from app.security import hash_password

_DATABASE = Path(__file__).resolve().parents[2] / "database"
_SYSTEM = {"master", "model", "msdb", "tempdb", "distribution", "mssqlsystemresource"}
_LOCAL = re.compile(r"(?:\(localdb\)\\[\w.-]+|np:\\\\\.\\pipe\\LOCALDB#[\da-f]+\\tsql\\query)", re.I)
_HOST = re.compile(r"(?:tcp:)?(?:[\w.-]+|\(local\)|\[[\da-f:]+\])(?:\\[\w$-]+)?(?:,(\d{1,5}))?", re.I)


class ProvisionError(Exception):
    """只允许向配置向导返回不含用户输入和驱动诊断的提示。"""


class NeedsAdmin(ProvisionError):
    def __init__(self):
        super().__init__("需要设置首位管理员，请核对实例和库名后确认初始化。")


def _quoted(value: str) -> str:
    # ODBC braced value 内部以两个右花括号表示一个右花括号。
    return "{" + value.replace("}", "}}") + "}"


def make_connection(server: str, database: str, sql_user: str = "", sql_password: str = "",
                    trust_certificate: bool = False) -> str:
    if any(not isinstance(v, str) or not v.isprintable() for v in (server, database, sql_user, sql_password)):
        raise ProvisionError("数据库连接参数不可包含控制字符。")
    local = _LOCAL.fullmatch(server)
    host = _HOST.fullmatch(server)
    if not local and (not host or (host[1] and not 1 <= int(host[1]) <= 65535)):
        raise ProvisionError("请填写服务器名、实例名或主机与端口，端口前使用英文逗号。")
    if not re.fullmatch(r"\w[\w .-]*", database) or database != database.strip() or len(database.encode("utf-16-le")) > 256:
        raise ProvisionError("库名请使用中文、字母、数字、下划线、空格、点或短横线，最长 128 位。")
    if bool(sql_user) != bool(sql_password) or (sql_user and not sql_user.strip()):
        raise ProvisionError("SQL 登录需要同时填写账号和密码。")
    if local and sql_user:
        raise ProvisionError("本机 LocalDB 仅使用 Windows 身份验证。")
    if not isinstance(trust_certificate, bool):
        raise ProvisionError("请确认数据库证书设置。")
    auth = f"UID={_quoted(sql_user)};PWD={_quoted(sql_password)}" if sql_user else "Trusted_Connection=yes"
    return (f"Server={server};Database={_quoted(database)};{auth};Encrypt={'no' if local else 'yes'};"
            f"TrustServerCertificate={'yes' if trust_certificate else 'no'};")


@contextmanager
def _session(connection_string: str, *, autocommit: bool):
    import mssql_python

    # 已锁定的驱动在 with 正常结束时提交，异常退出时回滚。Database.query 会排空结果集。
    with mssql_python.connect(connection_string, autocommit=autocommit, timeout=10) as conn:
        conn.timeout = 60
        with conn.cursor() as cursor:
            yield Database(cursor)


def _ensure_database(db: Database, server: str, database: str, confirmed: bool):
    info = db.one("""SELECT CONVERT(int, SERVERPROPERTY('ProductMajorVersion')) AS major,
                     CONVERT(int, SERVERPROPERTY('IsLocalDB')) AS local_db, DB_ID(?) AS db_id""", database)
    compatibility_test = (info["major"] == 16 and info["local_db"] == 1 and _LOCAL.fullmatch(server)
                          and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
                          and os.getenv("RUNNER_OS") == "Windows"
                          and server in (os.getenv("PSTOP_TEST_SERVER"), os.getenv("PSTOP_TEST_PIPE")))
    if info["major"] != 17 and not compatibility_test:
        raise ProvisionError("需要 SQL Server 2025，请检查实例版本。")
    if info["db_id"] is None:
        if not confirmed:
            raise NeedsAdmin()
        # CREATE DATABASE 必须单独自动提交。并发创建时由 SQL Server 拒绝重名，绝不删除已有库。
        db.query(f"CREATE DATABASE [{database}]")
    elif info["db_id"] <= 4:
        raise ProvisionError("禁止使用系统数据库。")


def _sources():
    # 001 独立运行含自己的事务；向导取同一份表定义，在目标库同一事务内安装全部对象。
    schema = _DATABASE / "schema"
    raw = (schema / "001_parking.sql").read_text(encoding="utf-8-sig")
    ddl = raw[raw.index("CREATE TABLE "):raw.index("COMMIT TRANSACTION;")]
    batches = [ddl]
    for name in ("002_functions", "003_views", "004_parking", "005_cards"):
        script = (schema / f"{name}.sql").read_text(encoding="utf-8-sig")
        batches.extend(b.strip() for b in re.split(r"(?im)^GO[ \t]*$", script) if b.strip())
    return batches


def _validate(db: Database, objects: list[dict], scripts: list[str]):
    ddl = scripts[0]
    bad = ProvisionError("目标库不是完整的本项目数据库，请换专用空库或检查原库结构。未覆盖原数据。")
    columns = set()
    expected = {}
    for name, body in re.findall(r"CREATE TABLE dbo\.\[(\w+)\] \((.*?)\n\);", ddl, re.S):
        expected[name] = "U"
        for field, kind, flags in re.findall(r"^    (\w+) (\w+(?:\([\d,]+\))?) (.*?)(?:,| )+ --", body, re.M):
            columns.add((name, field, kind, "NOT NULL" not in flags, "IDENTITY" in flags))
    for batch in scripts[1:]:
        match = re.search(r"CREATE OR ALTER (FUNCTION|VIEW|PROCEDURE) dbo\.(\w+)", batch)
        if match:
            kind, name = match.groups()
            expected[name] = {"FUNCTION": "IF" if "RETURNS TABLE" in batch else "FN",
                              "VIEW": "V", "PROCEDURE": "P"}[kind]
    if any(x["owner_name"] != "dbo" for x in objects) or {x["name"]: x["kind"] for x in objects} != expected:
        raise bad

    actual = db.query("""SELECT t.name AS tbl, c.name AS col_name, c.is_nullable, c.is_identity,
        ty.name + CASE ty.name
          WHEN 'nvarchar' THEN CONCAT('(',c.max_length / 2,')')
          WHEN 'varchar' THEN CONCAT('(',c.max_length,')')
          WHEN 'decimal' THEN CONCAT('(',c.precision,',',c.scale,')')
          WHEN 'datetime2' THEN CONCAT('(',c.scale,')') ELSE '' END AS sql_type
        FROM sys.tables t JOIN sys.columns c ON c.object_id = t.object_id
        JOIN sys.types ty ON c.user_type_id = ty.user_type_id WHERE t.is_ms_shipped = 0""")
    if columns != {(c["tbl"], c["col_name"], c["sql_type"], c["is_nullable"], c["is_identity"]) for c in actual}:
        raise bad
    constraints = db.one("""SELECT
        (SELECT COUNT(*) FROM sys.foreign_keys WHERE is_ms_shipped=0 AND is_disabled=0 AND is_not_trusted=0) AS fk,
        (SELECT COUNT(*) FROM sys.check_constraints WHERE is_ms_shipped=0 AND is_disabled=0 AND is_not_trusted=0) AS ck,
        (SELECT COUNT(*) FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id
         WHERE t.is_ms_shipped=0 AND i.is_unique=1 AND i.is_disabled=0) AS uq""")
    if (constraints["fk"], constraints["ck"], constraints["uq"]) != (
        ddl.count("REFERENCES "), ddl.count("CHECK ("), ddl.count("PRIMARY KEY") + ddl.count("UNIQUE")
    ):
        raise bad
    indexes = db.query("""SELECT t.name AS tbl, i.name FROM sys.indexes i
        JOIN sys.tables t ON t.object_id=i.object_id
        WHERE t.is_ms_shipped=0 AND i.is_primary_key=0 AND i.is_unique_constraint=0 AND i.is_disabled=0""")
    expected_indexes = re.findall(r"INDEX (\w+) ON dbo\.\[(\w+)\]", ddl)
    if not set(expected_indexes).issubset({(i["name"], i["tbl"]) for i in indexes}):
        raise bad
    return [name for name, kind in expected.items() if kind == "U"]


# SQL Server 部分内部索引表仍标为非系统对象。约束另查目录，其他额外用户对象拒绝初始化。
_OBJECTS = """SELECT name, RTRIM(type) AS kind, SCHEMA_NAME(schema_id) AS owner_name
              FROM sys.objects WHERE is_ms_shipped=0 AND type NOT IN ('IT','ST','S','C','F','PK','UQ')"""


def _install(db: Database, scripts: list[str], username: str, digest: str):
    # 从系统视图读取会开启驱动的隐式事务。先锁定当前库的初始化，再读取实际状态。
    access = db.one("""SELECT database_id AS id, HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'VIEW DEFINITION') AS visible
                       FROM sys.databases WHERE database_id = DB_ID()""")
    if access["id"] <= 4 or not access["visible"]:
        raise ProvisionError("请使用专用用户数据库，连接账号需要查看数据库定义的权限。")
    db.query("""SET NOCOUNT ON; SET XACT_ABORT ON; SET ANSI_NULLS ON; SET ANSI_PADDING ON;
        SET ANSI_WARNINGS ON; SET ARITHABORT ON; SET CONCAT_NULL_YIELDS_NULL ON;
        SET QUOTED_IDENTIFIER ON; SET NUMERIC_ROUNDABORT OFF;
        DECLARE @lock_result int;
        EXEC @lock_result = sys.sp_getapplock @Resource=N'PStop.Install', @LockMode='Exclusive',
             @LockOwner='Transaction', @LockTimeout=10000;
        IF @lock_result < 0 THROW 51700, N'初始化繁忙，请稍后重试。', 1;""")
    objects = db.query(_OBJECTS)
    if not objects:
        if not digest:
            raise NeedsAdmin()
        for batch in scripts:
            db.query(batch)
        objects = db.query(_OBJECTS)
    tables = _validate(db, objects, scripts)
    if db.query("SELECT TOP (1) user_id FROM dbo.SysUser"):
        if not db.query("""SELECT TOP (1) u.user_id FROM dbo.SysUser u
                JOIN dbo.[Role] r ON r.role_id=u.role_id WHERE r.role_code='ADMIN' AND u.is_enabled=1
                AND EXISTS (SELECT 1 FROM dbo.[Role] WHERE role_code='CASHIER')
                AND EXISTS (SELECT 1 FROM dbo.ChargingRule f JOIN dbo.VehicleType t ON t.type_id=f.type_id
                            WHERE t.type_name=N'小型汽车' AND f.effective_at<=dbo.fn_LocalNow())"""):
            raise ProvisionError("库内已有数据，但缺少可用管理员、角色或生效费率，请核实原库。")
        return
    if db.query(" UNION ALL ".join(f"SELECT TOP (1) 1 AS present FROM dbo.[{t}]" for t in tables)):
        raise ProvisionError("库内已有业务数据，不能补建初始账号。请先核查原库。")
    if not digest:
        raise NeedsAdmin()
    seed = (_DATABASE / "seed/001_initial.sql").read_text(encoding="utf-8-sig")
    db.query("DECLARE @login nvarchar(64) = ?, @digest varchar(255) = ?;\n" + seed, username, digest)


def provision(server: str, database: str, sql_user: str = "", sql_password: str = "",
              trust_certificate: bool = False, admin_name: str = "", admin_password: str = "") -> str:
    """探测不写数据。确认管理员后允许新建库；任何失败均不删除库，也不自动补写已有业务数据。"""
    conn = make_connection(server, database, sql_user, sql_password, trust_certificate)
    if database.casefold() in _SYSTEM:
        raise ProvisionError("禁止使用系统数据库。")
    username = admin_name.strip()
    digest = ""
    if admin_name or admin_password:
        if not username or not username.isprintable() or len(username.encode("utf-16-le")) > 128:
            raise ProvisionError("管理员账号请填写 1 至 64 位可见字符。")
        try:
            digest = hash_password(admin_password)
        except ValueError:
            raise ProvisionError("管理员密码请填写 8 至 128 位非空白字符。") from None
    phase = "读取项目 SQL 脚本失败，请重新获取完整源码。"
    try:
        scripts = _sources()
        phase = "无法连接实例或创建专用库，请检查实例、认证、证书和建库权限。"
        master = make_connection(server, "master", sql_user, sql_password, trust_certificate)
        with _session(master, autocommit=True) as db:
            _ensure_database(db, server, database, bool(digest))
        phase = "无法初始化或校验项目库，请检查目标库的访问权限和表结构。"
        with _session(conn, autocommit=False) as db:
            _install(db, scripts, username, digest)
    except ProvisionError:
        raise
    except Exception as error:
        if getattr(error, "native_error", None) == 51700:
            phase = "数据库正在初始化，请稍后重试。"
        raise ProvisionError(phase) from None
    return conn
