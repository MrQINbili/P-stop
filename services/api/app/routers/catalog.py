"""教学组织与学期。已使用的代码、层级和时间范围固定，管理员可以更正名称。"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from ..inputs import Day, Form, Id, Name, Number, Short
from ..security import access

router = APIRouter()


class DepartmentName(Form):
    department_name: Name


class Department(DepartmentName):
    department_code: Short


class MajorName(Form):
    major_name: Name


class Major(MajorName):
    department_id: Number
    major_code: Short


class ClassName(Form):
    class_name: Name


class ClassGroup(ClassName):
    major_id: Number
    class_code: Short
    entry_year: Annotated[int, Field(strict=True, ge=1000, le=9999)]


class SemesterName(Form):
    semester_name: Name


class Semester(SemesterName):
    start_date: Day
    end_date: Day


def save(request: Request, data: Form, table: str, prefix: str, key: int | None = None):
    # 标识符仅来自路由常量和 DTO 字段。用户提供的所有值都单独绑定。
    values = data.model_dump()
    column = prefix + "_id"
    with access(request, admin=True) as (db, actor):
        if key is None:
            placeholders = ",".join("?" for _ in values)
            result = db.one(
                f"INSERT dbo.[{table}] ({','.join(values)}) OUTPUT inserted.{column} VALUES ({placeholders})",
                *values.values(),
            )
            db.audit(actor["user_id"], prefix.upper() + "_CREATE", table, result[column], "新增基础资料")
            return result
        db.one(
            f"UPDATE dbo.[{table}] SET {prefix}_name=? OUTPUT inserted.{column} WHERE {column}=?",
            values[prefix + "_name"], key,
        )
        db.audit(actor["user_id"], prefix.upper() + "_UPDATE", table, key, "更正名称")
        return {"ok": True}


@router.get("/departments")
def departments(request: Request):
    with access(request) as (db, _):
        return db.query("SELECT * FROM dbo.Department ORDER BY department_code")


@router.post("/departments")
def add_department(data: Department, request: Request):
    return save(request, data, "Department", "department")


@router.patch("/departments/{department_id}")
def rename_department(department_id: Id, data: DepartmentName, request: Request):
    return save(request, data, "Department", "department", department_id)


@router.get("/majors")
def majors(request: Request):
    with access(request) as (db, _):
        return db.query("""SELECT m.*, d.department_name FROM dbo.Major m
                           JOIN dbo.Department d ON d.department_id=m.department_id
                           ORDER BY d.department_code,m.major_code""")


@router.post("/majors")
def add_major(data: Major, request: Request):
    return save(request, data, "Major", "major")


@router.patch("/majors/{major_id}")
def rename_major(major_id: Id, data: MajorName, request: Request):
    return save(request, data, "Major", "major", major_id)


@router.get("/classes")
def classes(request: Request):
    with access(request) as (db, _):
        return db.query("""SELECT c.*,m.major_name,m.department_id,d.department_name
                           FROM dbo.ClassGroup c JOIN dbo.Major m ON c.major_id=m.major_id
                           JOIN dbo.Department d ON d.department_id=m.department_id
                           ORDER BY c.entry_year DESC,d.department_code,m.major_code,c.class_code""")


@router.post("/classes")
def add_class(data: ClassGroup, request: Request):
    return save(request, data, "ClassGroup", "class")


@router.patch("/classes/{class_id}")
def rename_class(class_id: Id, data: ClassName, request: Request):
    return save(request, data, "ClassGroup", "class", class_id)


@router.get("/semesters")
def semesters(request: Request):
    with access(request) as (db, _):
        return db.query("""SELECT *, CONVERT(bit,CASE WHEN CONVERT(date,dbo.fn_LocalNow())
                           BETWEEN start_date AND end_date THEN 1 ELSE 0 END) AS is_current
                           FROM dbo.Semester ORDER BY start_date DESC,semester_id DESC""")


@router.post("/semesters")
def add_semester(data: Semester, request: Request):
    if data.end_date < data.start_date:
        raise HTTPException(422, "学期结束日期不能早于开始日期。")
    return save(request, data, "Semester", "semester")


@router.patch("/semesters/{semester_id}")
def rename_semester(semester_id: Id, data: SemesterName, request: Request):
    return save(request, data, "Semester", "semester", semester_id)
