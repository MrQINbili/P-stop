"""校内学生档案、学期注册、异动审批及统计。"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import model_validator

from ..db import Database
from ..inputs import Day, Form, Id, Name, Number, Page, Short, text
from ..security import access

router = APIRouter()
Pagination = Annotated[Page, Depends()]
Search = Annotated[str, Query(max_length=64)]
Status = Literal["ACTIVE", "SUSPENDED", "WITHDRAWN", "GRADUATED"]
ChangeType = Literal["TRANSFER_MAJOR", "TRANSFER_CLASS", "SUSPEND", "RESUME", "WITHDRAW", "GRADUATE"]
Decision = Literal["APPROVED", "REJECTED"]
Note = text(500, multiline=True)


class StudentInfo(Form):
    student_name: Name
    gender: Literal["M", "F"]


class EditStudent(StudentInfo):
    registration_id: Number | None = None
    semester_id: Number | None = None

    @model_validator(mode="after")
    def check_registration(self):
        if (self.registration_id is None) != (self.semester_id is None):
            raise ValueError("更改学期时须指定注册记录和目标学期。")
        return self


class NewStudent(StudentInfo):
    student_no: Short
    admission_date: Day
    class_id: Number


class Registration(Form):
    student_id: Number
    semester_id: Number


class Change(Form):
    student_id: Number
    change_type: ChangeType
    target_class_id: Number | None = None
    reason: Note

    @model_validator(mode="after")
    def check_target(self):
        transfer = self.change_type in ("TRANSFER_MAJOR", "TRANSFER_CLASS")
        if transfer != (self.target_class_id is not None):
            raise ValueError("只有转专业和转班需要选择目标班级。")
        return self


class Review(Form):
    decision: Decision
    review_note: Note


def paginate(db: Database, page: Page, sql: str, order: str, q: str = "", **filters):
    # 列名和排序由各端点限定，搜索文字按原样匹配，通配符没有特殊含义。
    clauses = [f"x.{name}=?" for name, value in filters.items() if value is not None]
    args = [value for value in filters.values() if value is not None]
    search = q.strip()
    if search:
        clauses.append("(CHARINDEX(?,x.student_no)>0 OR CHARINDEX(?,x.student_name)>0)")
        args.extend([search, search])
        order = "CASE WHEN x.student_no=? THEN 0 ELSE 1 END, " + order
    source = f"FROM ({sql}) AS x"
    if clauses:
        source += " WHERE " + " AND ".join(clauses)
    items = db.query(
        f"SELECT x.*,COUNT_BIG(*) OVER () AS row_total {source} ORDER BY {order} OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
        *args, *([search] if search else []), page.offset, page.size,
    )
    if items:
        total = items[0]["row_total"]
        for item in items:
            del item["row_total"]
    else:
        total = db.one(f"SELECT COUNT_BIG(*) AS n {source}", *args)["n"] if page.offset else 0
    return {"items": items, "total": total}


ROSTER = """SELECT s.*,p.request_id AS pending_request_id, term.semester_id, term.semester_name
            FROM dbo.v_StudentRoster s LEFT JOIN dbo.ChangeRequest p
            ON p.student_id=s.student_id AND p.status='PENDING'
            OUTER APPLY (
                SELECT TOP (1) t.semester_id,t.semester_name
                FROM dbo.Registration r JOIN dbo.Semester t ON t.semester_id=r.semester_id
                WHERE r.student_id=s.student_id
                ORDER BY t.start_date DESC, r.registration_id DESC
            ) term"""
REGISTRATIONS = "SELECT r.*,r.registered_by_name AS operator_name FROM dbo.v_RegistrationHistory r"
CHANGES = """SELECT c.*, c.submitted_by_name AS submitter_name,c.reviewed_by_name AS reviewer_name
             FROM dbo.v_ChangeHistory c"""


@router.get("/students")
def students(request: Request, page: Pagination, q: Search = "", department_id: Id | None = None,
             major_id: Id | None = None, class_id: Id | None = None, status: Status | None = None):
    with access(request) as (db, _):
        return paginate(db, page, ROSTER, "student_id DESC", q, department_id=department_id,
                        major_id=major_id, class_id=class_id, status=status)


@router.get("/students/{student_id}")
def details(student_id: Id, request: Request):
    with access(request) as (db, _):
        return {
            "student": db.one(ROSTER + " WHERE s.student_id=?", student_id),
            "registrations": db.query(REGISTRATIONS + " WHERE r.student_id=? ORDER BY registration_id DESC", student_id),
            "changes": db.query(CHANGES + " WHERE c.student_id=? ORDER BY request_id DESC", student_id),
        }


@router.post("/students")
def create_student(data: NewStudent, request: Request):
    with access(request) as (db, actor):
        return db.one("EXEC dbo.usp_CreateStudent ?,?,?,?,?,?", data.student_no, data.student_name,
                      data.gender, data.admission_date, data.class_id, actor["user_id"])


@router.patch("/students/{student_id}")
def edit_student(student_id: Id, data: EditStudent, request: Request):
    with access(request) as (db, actor):
        db.one("""UPDATE dbo.Student SET student_name=?,gender=?
                  OUTPUT inserted.student_id WHERE student_id=?""", data.student_name, data.gender, student_id)
        if data.registration_id is not None:
            # 学生行锁与注册过程串行。更正学期时保留注册时的班级和经办历史。
            db.one("""SELECT registration_id FROM dbo.Registration WITH (UPDLOCK,HOLDLOCK)
                      WHERE registration_id=? AND student_id=?""", data.registration_id, student_id)
            valid = db.query("""SELECT t.semester_id FROM dbo.Semester t CROSS JOIN dbo.Student s
                                WHERE t.semester_id=? AND s.student_id=? AND t.end_date>=s.admission_date""",
                             data.semester_id, student_id)
            if not valid:
                raise HTTPException(422, "所选学期不存在或早于入学日期。")
            if db.query("""SELECT registration_id FROM dbo.Registration
                           WHERE student_id=? AND semester_id=? AND registration_id<>?""",
                        student_id, data.semester_id, data.registration_id):
                raise HTTPException(409, "该生已注册目标学期。")
            db.query("UPDATE dbo.Registration SET semester_id=? WHERE registration_id=?",
                     data.semester_id, data.registration_id)
            db.audit(actor["user_id"], "REGISTRATION_UPDATE", "Registration", data.registration_id, "更正注册学期")
        db.audit(actor["user_id"], "STUDENT_UPDATE", "Student", student_id, "更正学生基本信息")
        return {"ok": True}


@router.get("/registrations")
def registrations(request: Request, page: Pagination, q: Search = "", semester_id: Id | None = None,
                  class_id: Id | None = None):
    with access(request) as (db, _):
        return paginate(db, page, REGISTRATIONS, "registration_id DESC", q, semester_id=semester_id, class_id=class_id)


@router.post("/registrations")
def register(data: Registration, request: Request):
    with access(request) as (db, actor):
        return db.one("EXEC dbo.usp_RegisterStudent ?,?,?", data.student_id, data.semester_id, actor["user_id"])


@router.get("/changes")
def changes(request: Request, page: Pagination, q: Search = "",
            status: Literal["PENDING", "APPROVED", "REJECTED"] | None = None,
            change_type: ChangeType | None = None):
    with access(request) as (db, _):
        return paginate(db, page, CHANGES, "request_id DESC", q, status=status, change_type=change_type)


@router.post("/changes")
def submit(data: Change, request: Request):
    with access(request) as (db, actor):
        return db.one("EXEC dbo.usp_SubmitChange ?,?,?,?,?", data.student_id, data.change_type,
                      data.target_class_id, data.reason, actor["user_id"])


@router.post("/changes/{request_id}/review")
def review(request_id: Id, data: Review, request: Request):
    with access(request, admin=True) as (db, actor):
        return db.one("EXEC dbo.usp_ReviewChange ?,?,?,?", request_id, data.decision, data.review_note, actor["user_id"])


@router.get("/logs")
def logs(request: Request, page: Pagination):
    with access(request, admin=True) as (db, _):
        return paginate(db, page, """SELECT l.*,u.display_name AS operator_name FROM dbo.OperationLog l
                        JOIN dbo.SysUser u ON u.user_id=l.user_id""", "log_id DESC")


@router.get("/reports")
def reports(request: Request, semester_id: Id | None = None):
    with access(request) as (db, _):
        today = db.one("SELECT CONVERT(date,dbo.fn_LocalNow()) AS today")["today"]
        if semester_id is None:
            terms = db.query("""SELECT TOP (1) semester_id FROM dbo.Semester
                ORDER BY CASE WHEN ? BETWEEN start_date AND end_date THEN 0 ELSE 1 END,
                         start_date DESC,semester_id DESC""", today)
            semester_id = terms[0]["semester_id"] if terms else None
        elif not db.query("SELECT semester_id FROM dbo.Semester WHERE semester_id=?", semester_id):
            raise HTTPException(404, "未找到对应学期。")

        # 当前学籍按现班归属统计，学期注册按当时班级统计。分开聚合以免跨院系转专业导致双计。
        departments = db.query("""WITH totals AS (
                SELECT department_id, COUNT_BIG(*) AS student_count,
                    SUM(CASE WHEN status='ACTIVE' THEN 1 ELSE 0 END) AS active_count,
                    SUM(CASE WHEN status='SUSPENDED' THEN 1 ELSE 0 END) AS suspended_count,
                    SUM(CASE WHEN status='WITHDRAWN' THEN 1 ELSE 0 END) AS withdrawn_count,
                    SUM(CASE WHEN status='GRADUATED' THEN 1 ELSE 0 END) AS graduated_count
                FROM dbo.v_StudentRoster GROUP BY department_id
            ), registered AS (
                SELECT department_id, COUNT_BIG(*) AS registered_count FROM dbo.v_RegistrationHistory
                WHERE semester_id=? GROUP BY department_id
            )
            SELECT d.department_id,d.department_name,COALESCE(s.student_count,0) AS student_count,
                COALESCE(s.active_count,0) AS active_count, COALESCE(s.suspended_count,0) AS suspended_count,
                COALESCE(s.withdrawn_count,0) AS withdrawn_count, COALESCE(s.graduated_count,0) AS graduated_count,
                COALESCE(r.registered_count,0) AS registered_count
            FROM dbo.Department d LEFT JOIN totals s ON s.department_id=d.department_id
            LEFT JOIN registered r ON r.department_id=d.department_id ORDER BY d.department_code""", semester_id)
        changes_summary = db.query("""SELECT change_type, COUNT_BIG(*) AS total,
                SUM(CASE WHEN status='PENDING' THEN 1 ELSE 0 END) AS pending,
                SUM(CASE WHEN status='APPROVED' THEN 1 ELSE 0 END) AS approved,
                SUM(CASE WHEN status='REJECTED' THEN 1 ELSE 0 END) AS rejected
            FROM dbo.ChangeRequest GROUP BY change_type ORDER BY change_type""")
        fields = ("student_count", "active_count", "suspended_count", "withdrawn_count",
                  "graduated_count", "registered_count")
        return {
            "today": today, "semester_id": semester_id,
            **{key: sum(d[key] for d in departments) for key in fields},
            "pending_count": sum(c["pending"] for c in changes_summary),
            "departments": departments, "changes": changes_summary,
        }
