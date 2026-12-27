"""SQL Server 请求边界。每次处理使用同一个工作线程、连接和事务。"""

import os
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator

from fastapi import HTTPException

Row = dict[str, Any]

# 只公开业务诊断，不回显数据库名、查询、连接参数或约束冲突原值。
_CONFLICTS = {
    2601: "记录已存在，请刷新后核对。",
    2627: "编号或名称已存在，请重新核对。",
    547: "引用的记录不存在或字段不符合约束。",
    1205: "其他操作正在修改这些数据，请先刷新核对。",
    51401: "该车已有在场记录。",
    51402: "车位不存在、维修中或所属区域已停用。",
    51403: "车位已占用，请重新选位。",
    51404: "金额已变化或无法计费，请重新核对报价与实收。",
    51405: "请核对收款渠道，免费出场无需选择渠道。",
    51406: "请核对车牌。",
    51407: "新车需选择有效车型，已登记车辆的车型须与档案一致。",
    51408: "该车型没有生效的收费规则。",
    51501: "请核对线下收款渠道。",
    51502: "请核对车辆、卡号和最新权益期。",
    51504: "套餐不存在、已下架或车型不符。",
    51505: "实收与套餐价格不符，请重新核对。",
    51506: "该车辆已有未停用月卡，请核对原卡。",
    51507: "月卡已停用或绑定车辆已变化。",
    51508: "月卡权益已变化，请先核对最新权益和收款流水。",
    51510: "月卡不存在或已经停用。",
}


def database_error(number: int | None) -> HTTPException:
    if number in _CONFLICTS:
        return HTTPException(409, _CONFLICTS[number])
    if number in (51400, 51500, 51509):
        return HTTPException(403, "当前账号无权执行此操作。")
    if number in (51409, 51503):
        return HTTPException(404, "未找到对应记录。")
    if number in (8115, 517):
        return HTTPException(422, "金额或日期超出可存储范围。")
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
                # SQL 聚合金额能达到 decimal(38,2)，以定点串交给 JSON 编码器，避免先转 float。
                result = [
                    {k: format(v, "f") if isinstance(v, Decimal) else v
                     for k, v in zip(fields, row, strict=True)}
                    for row in cursor.fetchall()
                ]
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
    connection_string = os.getenv("PSTOP_DB_CONNECTION")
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
