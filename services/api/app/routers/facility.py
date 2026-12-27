from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import AfterValidator, Field, StrictBool

from ..inputs import Form, Id, Name, Number, Short, Money, local_time
from ..security import access

router = APIRouter()


class NewType(Form):
    type_name: Short


class NewArea(Form):
    area_code: Short
    area_name: Name
    floor_label: Short | None = None


class EditArea(Form):
    area_name: Name | None = None
    floor_label: Short | None = None
    is_enabled: StrictBool | None = None


class BatchSpaces(Form):
    area_id: Number
    codes: list[Short] = Field(min_length=1, max_length=500)
    space_type: Short


class EditSpace(Form):
    service_state: Literal["OPEN", "REPAIR", "DISABLED"] | None = None
    space_type: Short | None = None


class Rule(Form):
    type_id: Number
    free_minutes: Annotated[int, Field(strict=True, ge=0)]
    first_minutes: Number
    first_fee: Money
    step_minutes: Number
    step_fee: Money
    cap_minutes: Number
    cap_fee: Money
    effective_at: Annotated[datetime, AfterValidator(local_time)] | None = None


class NewPackage(Form):
    type_id: Number
    package_name: Name
    months: Number
    price: Annotated[Money, Field(gt=0)]


class EditPackage(Form):
    is_enabled: StrictBool


@router.get("/types")
def types(request: Request):
    with access(request) as (db, _):
        return db.query("SELECT type_id,type_name FROM dbo.VehicleType ORDER BY type_id")


@router.post("/types")
def add_type(data: NewType, request: Request):
    with access(request, admin=True) as (db, actor):
        row = db.one("INSERT dbo.VehicleType(type_name) OUTPUT inserted.type_id VALUES (?)", data.type_name)
        db.audit(actor["user_id"], "TYPE_CREATE", "VehicleType", row["type_id"], "新增计费车型")
        return row


@router.get("/areas")
def areas(request: Request):
    with access(request) as (db, _):
        return db.query(
            """SELECT a.*, p.floor_label,p.is_enabled FROM dbo.v_AreaUsage AS a
               JOIN dbo.ParkingArea AS p ON p.area_id=a.area_id ORDER BY a.area_code"""
        )


@router.post("/areas")
def add_area(data: NewArea, request: Request):
    with access(request, admin=True) as (db, actor):
        row = db.one(
            """INSERT dbo.ParkingArea(area_code,area_name,floor_label,is_enabled)
               OUTPUT inserted.area_id VALUES (?,?,?,1)""",
            data.area_code, data.area_name, data.floor_label,
        )
        db.audit(actor["user_id"], "AREA_CREATE", "ParkingArea", row["area_id"], "新建停车区域")
        return row


@router.patch("/areas/{area_id}")
def edit_area(area_id: Id, data: EditArea, request: Request):
    with access(request, admin=True) as (db, actor):
        if data.area_name is None and data.is_enabled is None and "floor_label" not in data.model_fields_set:
            raise HTTPException(422, "请填写需要修改的区域信息。")
        # 区域独占锁与入场过程的 HOLDLOCK 在同一行互斥。
        old = db.one("SELECT * FROM dbo.ParkingArea WITH (XLOCK,HOLDLOCK) WHERE area_id=?", area_id)
        if data.is_enabled is False and db.query(
            """SELECT TOP (1) 1 AS busy FROM dbo.Space AS s
               JOIN dbo.ParkingRecord AS p ON p.space_id=s.space_id
               WHERE s.area_id=? AND p.exited_at IS NULL""", area_id,
        ):
            raise HTTPException(409, "该区域仍有车辆在场，不能停用。")
        floor = data.floor_label if "floor_label" in data.model_fields_set else old["floor_label"]
        enabled = old["is_enabled"] if data.is_enabled is None else data.is_enabled
        db.query(
            "UPDATE dbo.ParkingArea SET area_name=?,floor_label=?,is_enabled=? WHERE area_id=?",
            data.area_name or old["area_name"], floor, enabled, area_id,
        )
        db.audit(actor["user_id"], "AREA_UPDATE", "ParkingArea", area_id, "更新区域，" + ("启用" if enabled else "停用"))
        return {"ok": True}


@router.get("/spaces")
def spaces(request: Request):
    with access(request) as (db, _):
        return db.query(
            """SELECT s.*,v.plate,p.entered_at,p.card_id,t.type_name,
                      DATEDIFF_BIG(second,p.entered_at,COALESCE(p.exited_at,dbo.fn_LocalNow())) AS elapsed_seconds
               FROM dbo.v_SpaceStatus AS s
               LEFT JOIN dbo.ParkingRecord AS p ON p.record_id=s.record_id
               LEFT JOIN dbo.Vehicle AS v ON v.vehicle_id=p.vehicle_id
               LEFT JOIN dbo.VehicleType AS t ON t.type_id=v.type_id
               ORDER BY s.area_code,s.code"""
        )


@router.post("/spaces/batch")
def batch_spaces(data: BatchSpaces, request: Request):
    with access(request, admin=True) as (db, actor):
        if len({code.casefold() for code in data.codes}) != len(data.codes):
            raise HTTPException(422, "本批车位编号重复。")
        db.one("SELECT area_id FROM dbo.ParkingArea WITH (HOLDLOCK) WHERE area_id=?", data.area_id)
        # 只生成参数占位符，不拼接用户输入。整批一个 INSERT，唯一性冲突整体回滚。
        marks = ",".join("(?,?,?,'OPEN')" for _ in data.codes)
        values = [v for code in data.codes for v in (data.area_id, code, data.space_type)]
        db.query("INSERT dbo.Space(area_id,code,space_type,service_state) VALUES " + marks, *values)
        db.audit(actor["user_id"], "SPACE_CREATE", "ParkingArea", data.area_id, f"新增 {len(data.codes)} 个车位")
        return {"ok": True}


@router.patch("/spaces/{space_id}")
def edit_space(space_id: Id, data: EditSpace, request: Request):
    with access(request, admin=True) as (db, actor):
        if data.service_state is None and data.space_type is None:
            raise HTTPException(422, "请填写需要修改的车位信息。")
        area_id = db.one("SELECT area_id FROM dbo.Space WHERE space_id=?", space_id)["area_id"]
        db.one("SELECT area_id FROM dbo.ParkingArea WITH (HOLDLOCK) WHERE area_id=?", area_id)
        old = db.one("SELECT * FROM dbo.Space WITH (UPDLOCK,HOLDLOCK) WHERE space_id=?", space_id)
        state = data.service_state or old["service_state"]
        if state != "OPEN" and db.query(
            "SELECT record_id FROM dbo.ParkingRecord WHERE space_id=? AND exited_at IS NULL", space_id,
        ):
            raise HTTPException(409, "车位正在使用，请先办理出场。")
        db.query(
            "UPDATE dbo.Space SET space_type=?,service_state=? WHERE space_id=?",
            data.space_type or old["space_type"], state, space_id,
        )
        db.audit(actor["user_id"], "SPACE_UPDATE", "Space", space_id, f"更新车位，状态 {state}")
        return {"ok": True}


@router.get("/rules")
def rules(request: Request):
    with access(request) as (db, _):
        return db.query(
            """SELECT r.*,t.type_name, CONVERT(bit,CASE WHEN r.rule_id=live.rule_id THEN 1 ELSE 0 END) AS is_current
               FROM dbo.ChargingRule AS r JOIN dbo.VehicleType AS t ON t.type_id=r.type_id
               OUTER APPLY (SELECT TOP (1) rule_id FROM dbo.ChargingRule
                            WHERE type_id=r.type_id AND effective_at<=dbo.fn_LocalNow()
                            ORDER BY effective_at DESC) AS live
               ORDER BY r.effective_at DESC, r.rule_id DESC"""
        )


@router.post("/rules")
def publish_rule(data: Rule, request: Request):
    with access(request, admin=True) as (db, actor):
        if not (data.free_minutes < data.first_minutes <= data.cap_minutes
                and data.step_minutes <= data.cap_minutes and data.first_fee <= data.cap_fee):
            raise HTTPException(422, "请核对免费时长、首段时长、续费单位与封顶限制。")
        now = db.one("SELECT dbo.fn_LocalNow() AS local_time")["local_time"]
        if data.effective_at and data.effective_at < now:
            raise HTTPException(422, "生效时间不能早于数据库当前时间。")
        row = db.one(
            """INSERT dbo.ChargingRule(type_id,effective_at,free_minutes,first_minutes,
                       first_fee,step_minutes,step_fee,cap_minutes,cap_fee,published_by)
               OUTPUT inserted.rule_id VALUES (?,?,?,?,?,?,?,?,?,?)""",
            data.type_id, data.effective_at or now, data.free_minutes, data.first_minutes,
            data.first_fee, data.step_minutes, data.step_fee, data.cap_minutes, data.cap_fee,
            actor["user_id"],
        )
        db.audit(actor["user_id"], "RULE_PUBLISH", "ChargingRule", row["rule_id"], f"发布车型 {data.type_id} 的新费率")
        return row


@router.get("/packages")
def packages(request: Request):
    with access(request) as (db, _):
        return db.query(
            """SELECT p.*, t.type_name FROM dbo.CardPackage AS p
               JOIN dbo.VehicleType AS t ON t.type_id=p.type_id ORDER BY p.package_id DESC"""
        )


@router.post("/packages")
def add_package(data: NewPackage, request: Request):
    with access(request, admin=True) as (db, actor):
        row = db.one(
            """INSERT dbo.CardPackage(type_id,package_name,months,price,is_enabled)
               OUTPUT inserted.package_id VALUES (?,?,?,?,1)""",
            data.type_id, data.package_name, data.months, data.price,
        )
        db.audit(actor["user_id"], "PACKAGE_CREATE", "CardPackage", row["package_id"], "新建月卡套餐")
        return row


@router.patch("/packages/{package_id}")
def edit_package(package_id: Id, data: EditPackage, request: Request):
    with access(request, admin=True) as (db, actor):
        db.one(
            "UPDATE dbo.CardPackage SET is_enabled=? OUTPUT inserted.package_id WHERE package_id=?",
            data.is_enabled, package_id,
        )
        db.audit(actor["user_id"], "PACKAGE_UPDATE", "CardPackage", package_id,
                 "上架套餐" if data.is_enabled else "下架套餐")
        return {"ok": True}
