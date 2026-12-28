"""SQL Server 请求边界。每次处理使用同一个工作线程、连接和事务。"""

import os
from contextlib import contextmanager
from typing import Any, Iterator

from fastapi import HTTPException

Row = dict[str, Any]

# 只公开业务诊断，不回显数据库名、查询、连接参数或约束冲突原值。
_CONFLICTS = {
    2601: "记录已存在，请刷新后核对。",
    2627: "编号或名称已存在，请重新核对。",
    547: "引用的记录不存在或字段不符合约束。",
    1205: "其他操作正在修改这些数据，请先刷新核对。",
    51402: "学号已存在。",
    51403: "入学日期或性别不符合要求。",
    51404: "仅在籍学生可办理学期注册。",
    51405: "该生已在此学期注册。",
    51406: "该生已有待审申请，请先处理。",
    51407: "该生当前状态不允许此项异动。",
    51408: "请核对目标班级、入学年及专业。",
    51409: "请检查异动说明或审批决定。",
    51410: "这项申请已审核，请刷新记录。",
    51411: "学生状态或班级已经变化，请重新核对。",
}

def database_error(number: int | None) -> HTTPException:
    if number in _CONFLICTS:
        return HTTPException(409, _CONFLICTS[number])
    if number == 51400:
        return HTTPException(403, "当前账号无权执行此操作，且不能审批本人提交的申请。")
    if number == 51401:
        return HTTPException(404, "未找到对应记录。")
    if number in (8115, 517):
        return HTTPException(422, "数值或日期超出可存储范围。")
    return HTTPException(503, "数据库暂不可用，请检查连接并核对最新记录。")


class Database:
    def __init__(self, cursor):
        self.cursor = cursor

    def query(self, sql: str, *values: Any) -> list[Row]:
        # 读取所有结果集，避免遗漏过程尾部抛出的错误。
        cursor = self.cursor
        if values:
            cursor.execute(sql, values)
        else:
            cursor.execute(sql)
        result = []
        while True:
            if cursor.description:
                fields = [column[0] for column in cursor.description]
                result = [dict(zip(fields, row, strict=True)) for row in cursor.fetchall()]
            if not cursor.nextset():
                return result

    def one(self, sql: str, *values: Any) -> Row:
        rows = self.query(sql, *values)
        if not rows:
            raise HTTPException(404, "未找到对应记录。")
        return rows[0]

    def audit(self, actor: int, action: str, target: str, key: int, detail: str):
        self.query(
            """INSERT dbo.OperationLog(user_id, occurred_at, action_code, target_type, target_id, detail)
               VALUES (?, dbo.fn_LocalNow(), ?, ?, ?, ?)""",
            actor, action, target, key, detail,
        )


@contextmanager
def database() -> Iterator[Database]:
    # 只在访问数据库时加载 Microsoft 驱动，静态校验和密码初始化不需要连接。
    connection_string = os.getenv("CAMPUS_DB_CONNECTION")
    if not connection_string:
        raise database_error(None)
    import mssql_python as sql

    try:
        with sql.connect(connection_string, autocommit=False, timeout=10) as connection:
            connection.timeout = 30
            with connection.cursor() as cursor:
                db = Database(cursor)
                db.query(
                    """SET NOCOUNT ON; SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON;
                       SET ANSI_WARNINGS ON; SET ANSI_PADDING ON; SET ARITHABORT ON;
                       SET CONCAT_NULL_YIELDS_NULL ON; SET NUMERIC_ROUNDABORT OFF;"""
                )
                yield db
    except (sql.Error, sql.ConnectionStringParseError) as error:
        raise database_error(getattr(error, "native_error", None)) from None
