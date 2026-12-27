"""车辆档案、停车进出、月卡和经营报表。"""

from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request

from ..db import Database
from ..inputs import Channel, DateRange, Form, Id, Money, Number, Page, Plate, PlateSearch, normalize_plate
from ..security import access

router = APIRouter()
Pagination = Annotated[Page, Depends()]
Dates = Annotated[DateRange, Depends()]


class NewVehicle(Form):
    plate: Plate
    type_id: Number


class Entry(Form):
    plate: Plate
    space_id: Number
    type_id: Number | None = None


class Exit(Form):
    expected_amount: Money
    channel: Channel | None = None


class CardCharge(Form):
    package_id: Number
    confirmed_amount: Money
    channel: Channel


class Issue(CardCharge):
    vehicle_id: Number


class Renew(CardCharge):
    expected_term_id: Number


def paginate(db: Database, page: Page, sql: str, order: str, filters: list[tuple[str, object]],
             *, plate: str = "") -> dict:
    # sql、order 与谓词都是本模块固定文本，用户值一律单独绑定。
    active = [(condition, value) for condition, value in filters if value is not None]
    if active:
        sql += " WHERE " + " AND ".join(condition for condition, _ in active)
    args = [value for _, value in active]
    priority = []
    if value := normalize_plate(plate):
        order = "CASE WHEN x.plate=? THEN 0 ELSE 1 END, " + order
        priority.append(value)
    items = db.query(
        f"""SELECT x.*, COUNT_BIG(*) OVER () AS row_total FROM ({sql}) AS x
            ORDER BY {order} OFFSET ? ROWS FETCH NEXT ? ROWS ONLY""",
        *args, *priority, page.offset, page.size,
    )
    if not items:
        total = db.one(f"SELECT COUNT_BIG(*) AS n FROM ({sql}) AS x", *args)["n"] if page.offset else 0
    else:
        total = items[0]["row_total"]
        for row in items:
            del row["row_total"]
    return {"items": items, "total": total}


def plate_filter(plate: str):
    return "CHARINDEX(?,v.plate)>0", normalize_plate(plate) or None


@router.get("/vehicles")
def vehicles(request: Request, page: Pagination, plate: PlateSearch = ""):
    with access(request) as (db, _):
        return paginate(
            db, page,
            """SELECT v.*,t.type_name,history.visit_count,history.active_record_id
               FROM dbo.Vehicle AS v JOIN dbo.VehicleType AS t ON t.type_id=v.type_id
               CROSS APPLY (SELECT COUNT_BIG(*) AS visit_count,
                       MAX(CASE WHEN p.exited_at IS NULL THEN p.record_id END) AS active_record_id
                   FROM dbo.ParkingRecord AS p WHERE p.vehicle_id=v.vehicle_id) AS history""",
            "vehicle_id DESC", [plate_filter(plate)], plate=plate,
        )


@router.post("/vehicles")
def add_vehicle(data: NewVehicle, request: Request):
    with access(request) as (db, actor):
        row = db.one(
            "INSERT dbo.Vehicle(plate,type_id) OUTPUT inserted.vehicle_id VALUES (?,?)",
            data.plate, data.type_id,
        )
        db.audit(actor["user_id"], "VEHICLE_CREATE", "Vehicle", row["vehicle_id"], "建立车辆档案")
        return row


@router.post("/entries")
def enter(data: Entry, request: Request):
    with access(request) as (db, actor):
        return db.one("EXEC dbo.usp_VehicleEntry ?,?,?,?", data.plate, data.space_id, actor["user_id"], data.type_id)


@router.get("/records")
def records(request: Request, page: Pagination, dates: Dates, plate: PlateSearch = "",
            status: Literal["active", "closed"] | None = None):
    with access(request) as (db, actor):
        filters = [
            plate_filter(plate),
            ("CONVERT(date,p.entered_at)>=?", dates.start),
            ("CONVERT(date,p.entered_at)<=?", dates.end),
        ]
        if status:
            filters.append(("CASE WHEN p.exited_at IS NULL THEN 1 ELSE 0 END=?", int(status == "active")))
        result = paginate(
            db, page,
            """SELECT p.*,v.plate,t.type_name,a.area_id,a.area_code,a.area_name,s.code,
                      i.display_name AS entered_by_name,o.display_name AS exited_by_name,
                      pay.payment_id,pay.channel,
                      DATEDIFF_BIG(second,p.entered_at,COALESCE(p.exited_at,dbo.fn_LocalNow())) AS elapsed_seconds
               FROM dbo.ParkingRecord AS p
               JOIN dbo.Vehicle AS v ON v.vehicle_id=p.vehicle_id
               JOIN dbo.VehicleType AS t ON t.type_id=v.type_id
               JOIN dbo.Space AS s ON s.space_id=p.space_id
               JOIN dbo.ParkingArea AS a ON a.area_id=s.area_id
               JOIN dbo.SysUser AS i ON i.user_id=p.entered_by
               LEFT JOIN dbo.SysUser AS o ON o.user_id=p.exited_by
               LEFT JOIN dbo.Payment AS pay ON pay.record_id=p.record_id""",
            "entered_at DESC,record_id DESC", filters, plate=plate,
        )
        for row in result["items"]:
            if actor["role_code"] == "CASHIER" and row["exited_by"] != actor["user_id"] and row["payment_id"] is not None:
                row.update(gross_fee=None, amount_due=None, payment_id=None, channel=None)
        return result


@router.get("/records/{record_id}/quote")
def quote(record_id: Id, request: Request):
    with access(request) as (db, _):
        row = db.one(
            """SELECT q.*,r.* FROM dbo.fn_ParkingQuote(?,dbo.fn_LocalNow()) AS q
               JOIN dbo.ParkingRecord AS p ON p.record_id=q.record_id
               JOIN dbo.ChargingRule AS r ON r.rule_id=p.rule_id""", record_id,
        )
        if row["amount_due"] is None or row["gross_fee"] is None:
            raise HTTPException(409, "报价无效，请检查收费规则。")
        return row


@router.post("/records/{record_id}/exit")
def exit_vehicle(record_id: Id, data: Exit, request: Request):
    with access(request) as (db, actor):
        if actor["role_code"] == "CASHIER":
            previous = db.one(
                "SELECT exited_by FROM dbo.ParkingRecord WITH (UPDLOCK,HOLDLOCK) WHERE record_id=?", record_id,
            )
            if previous["exited_by"] not in (None, actor["user_id"]):
                raise HTTPException(409, "其他操作员已办理出场，请核对记录。")
        return db.one(
            "EXEC dbo.usp_VehicleExit ?,?,?,?", record_id, actor["user_id"], data.expected_amount, data.channel,
        )


@router.get("/cards")
def cards(request: Request, page: Pagination, plate: PlateSearch = ""):
    with access(request) as (db, _):
        return paginate(
            db, page,
            """SELECT c.*,v.plate,v.type_id,t.type_name,term.term_id,term.valid_from,
                      term.valid_until,pkg.package_name,
                      DATEDIFF(day,dbo.fn_LocalNow(),term.valid_until) AS remaining_days,
                      CASE WHEN c.disabled_at IS NOT NULL THEN 'DISABLED'
                           WHEN dbo.fn_IsMonthlyCardValid(c.card_id,dbo.fn_LocalNow())=1 THEN 'ACTIVE'
                           ELSE 'EXPIRED' END AS status
               FROM dbo.MonthlyCard AS c
               JOIN dbo.Vehicle AS v ON v.vehicle_id=c.vehicle_id
               JOIN dbo.VehicleType AS t ON t.type_id=v.type_id
               OUTER APPLY (SELECT TOP (1) x.* FROM dbo.CardTerm AS x WHERE x.card_id=c.card_id
                            ORDER BY x.valid_until DESC,x.term_id DESC) AS term
               LEFT JOIN dbo.CardPackage AS pkg ON pkg.package_id=term.package_id""",
            "card_id DESC", [plate_filter(plate)], plate=plate,
        )


@router.get("/cards/{card_id}/terms")
def terms(card_id: Id, request: Request):
    with access(request) as (db, actor):
        db.one("SELECT card_id FROM dbo.MonthlyCard WHERE card_id=?", card_id)
        rows = db.query(
            """SELECT t.*,pkg.package_name,p.amount,p.channel,p.paid_at,p.collected_by
               FROM dbo.CardTerm AS t
               JOIN dbo.CardPackage AS pkg ON pkg.package_id=t.package_id
               LEFT JOIN dbo.Payment AS p ON p.term_id=t.term_id
               WHERE t.card_id=? ORDER BY t.valid_until DESC,t.term_id DESC""", card_id,
        )
        for row in rows:
            owner = row.pop("collected_by")
            if actor["role_code"] == "CASHIER" and owner != actor["user_id"]:
                row.update(amount=None, channel=None, paid_at=None)
        return rows


@router.post("/cards")
def issue_card(data: Issue, request: Request):
    with access(request) as (db, actor):
        return db.one(
            "EXEC dbo.usp_IssueMonthlyCard ?,?,?,?,?",
            data.vehicle_id, data.package_id, data.confirmed_amount, data.channel, actor["user_id"],
        )


@router.post("/cards/{card_id}/renew")
def renew_card(card_id: Id, data: Renew, request: Request):
    with access(request) as (db, actor):
        return db.one(
            "EXEC dbo.usp_RenewMonthlyCard ?,?,?,?,?,?",
            card_id, data.expected_term_id, data.package_id, data.confirmed_amount, data.channel, actor["user_id"],
        )


@router.post("/cards/{card_id}/disable")
def disable_card(card_id: Id, request: Request):
    with access(request, admin=True) as (db, actor):
        return db.one("EXEC dbo.usp_DisableMonthlyCard ?,?", card_id, actor["user_id"])


@router.get("/payments")
def payments(request: Request, page: Pagination, dates: Dates, plate: PlateSearch = "",
             channel: Channel | None = None, kind: Literal["parking", "card"] | None = None):
    with access(request) as (db, actor):
        operator = actor["user_id"] if actor["role_code"] == "CASHIER" else None
        return paginate(
            db, page,
            """SELECT p.*,v.plate,u.display_name AS operator_name,t.term_kind,pkg.package_name,
                      CASE WHEN p.record_id IS NULL THEN 'card' ELSE 'parking' END AS kind
               FROM dbo.Payment AS p
               JOIN dbo.SysUser AS u ON u.user_id=p.collected_by
               LEFT JOIN dbo.ParkingRecord AS r ON r.record_id=p.record_id
               LEFT JOIN dbo.CardTerm AS t ON t.term_id=p.term_id
               LEFT JOIN dbo.CardPackage AS pkg ON pkg.package_id=t.package_id
               LEFT JOIN dbo.MonthlyCard AS c ON c.card_id=t.card_id
               JOIN dbo.Vehicle AS v ON v.vehicle_id=COALESCE(r.vehicle_id,c.vehicle_id)""",
            "paid_at DESC,payment_id DESC",
            [
                ("p.collected_by=?", operator), plate_filter(plate),
                ("CONVERT(date,p.paid_at)>=?", dates.start),
                ("CONVERT(date,p.paid_at)<=?", dates.end), ("p.channel=?", channel),
                ("CASE WHEN p.record_id IS NULL THEN 'card' ELSE 'parking' END=?", kind),
            ], plate=plate,
        )


@router.get("/logs")
def logs(request: Request, page: Pagination):
    with access(request, admin=True) as (db, _):
        return paginate(
            db, page,
            """SELECT l.*,u.display_name AS operator_name FROM dbo.OperationLog AS l
               JOIN dbo.SysUser AS u ON u.user_id=l.user_id""",
            "occurred_at DESC,log_id DESC", [],
        )


@router.get("/reports")
def reports(request: Request, dates: Dates):
    with access(request) as (db, actor):
        today = db.one("SELECT CONVERT(date, dbo.fn_LocalNow()) AS today")["today"]
        end = dates.end or today
        start = dates.start or end - timedelta(days=min(6, end.toordinal() - 1))
        count = (end - start).days + 1
        if not 1 <= count <= 366:
            raise HTTPException(422, "请选择连续 1 至 366 天。")
        days = {}
        for i in range(count):
            day = start + timedelta(days=i)
            days[day] = dict(date=day, entries=0, exits=0, parking_revenue=0,
                             card_revenue=0, total_revenue=0, payment_count=0)

        for column, key in (("entered_at", "entries"), ("exited_at", "exits")):
            traffic = db.query(
                f"""SELECT CONVERT(date,{column}) AS day_key,COUNT_BIG(*) AS n
                    FROM dbo.ParkingRecord WHERE CONVERT(date,{column}) BETWEEN ? AND ?
                    GROUP BY CONVERT(date,{column})""",
                start, end,
            )
            for row in traffic:
                days[row["day_key"]][key] = row["n"]

        # 一次聚合同时返回分日收入和渠道汇总，避免收款恰好发生在两次查询之间。
        condition = "AND collected_by=?" if actor["role_code"] == "CASHIER" else ""
        values = [start, end]
        if condition:
            values.append(actor["user_id"])
        income = db.query(
            f"""SELECT CONVERT(date,paid_at) AS day_key,channel,
                   SUM(CASE WHEN record_id IS NOT NULL THEN amount ELSE 0 END) AS parking_revenue,
                   SUM(CASE WHEN term_id IS NOT NULL THEN amount ELSE 0 END) AS card_revenue,
                   SUM(amount) AS total_revenue, COUNT_BIG(*) AS payment_count
                FROM dbo.Payment WHERE CONVERT(date,paid_at) BETWEEN ? AND ? {condition}
                GROUP BY GROUPING SETS ((CONVERT(date,paid_at)),(channel))
                ORDER BY channel""", *values,
        )
        channels = []
        for row in income:
            if row["channel"] is not None:
                channels.append(dict(channel=row["channel"], amount=row["total_revenue"]))
            else:
                day = row.pop("day_key")
                del row["channel"]
                days[day].update(row)
        return {"today": today, "days": list(days.values()), "channels": channels}
