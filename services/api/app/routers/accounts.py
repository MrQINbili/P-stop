from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import AfterValidator, Field, StrictBool

from ..db import database
from ..inputs import Form, Id, Name, Role
from ..security import COOKIE, LIFETIME, USER_COLUMNS, access, hash_password, issue, revoke, revoke_user, verify_password

router = APIRouter()


def not_blank(password: str) -> str:
    if not password.strip():
        raise ValueError("请设置有效的密码。")
    return password


Password = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(not_blank)]
EnteredPassword = Annotated[str, Field(min_length=1, max_length=128)]


class Login(Form):
    username: Name
    password: EnteredPassword


class ChangePassword(Form):
    current_password: EnteredPassword
    new_password: Password


class NewUser(Form):
    username: Name
    display_name: Name
    role_code: Role
    password: Password


class EditUser(Form):
    display_name: Name | None = None
    role_code: Role | None = None
    is_enabled: StrictBool | None = None
    password: Password | None = None


@router.post("/auth/login")
def login(data: Login, request: Request, response: Response):
    with database() as db:
        rows = db.query(
            f"""SELECT {USER_COLUMNS},u.password_hash FROM dbo.SysUser AS u WITH (HOLDLOCK)
                JOIN dbo.[Role] AS r ON r.role_id=u.role_id
                WHERE u.username=? AND u.is_enabled=1 AND r.role_code IN ('ADMIN','REGISTRAR')""",
            data.username,
        )
        if not rows or not verify_password(rows[0].pop("password_hash"), data.password):
            raise HTTPException(401, "账号或密码错误，或账号已停用。")
        user = rows[0]
        revoke(request.cookies.get(COOKIE, ""))
        token = issue(user["user_id"])
    response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True, samesite="strict", path="/api")
    return user


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    revoke(request.cookies.get(COOKIE, ""))
    response.delete_cookie(COOKIE, path="/api")
    return {"ok": True}


@router.get("/auth/me")
def me(request: Request):
    with access(request) as (_, actor):
        return actor


@router.post("/auth/password")
def change_password(data: ChangePassword, request: Request, response: Response):
    with access(request) as (db, actor):
        uid = actor["user_id"]
        old = db.one("SELECT password_hash FROM dbo.SysUser WITH (UPDLOCK) WHERE user_id=?", uid)
        if not verify_password(old["password_hash"], data.current_password):
            raise HTTPException(403, "当前密码错误。")
        if data.current_password == data.new_password:
            raise HTTPException(422, "新密码必须与当前密码不同。")
        db.query("UPDATE dbo.SysUser SET password_hash=? WHERE user_id=?", hash_password(data.new_password), uid)
        db.audit(uid, "PASSWORD_CHANGE", "SysUser", uid, "修改本人密码")
    revoke_user(uid)
    response.delete_cookie(COOKIE, path="/api")
    return {"ok": True}


@router.get("/users")
def users(request: Request):
    with access(request, admin=True) as (db, _):
        return db.query(f"""SELECT {USER_COLUMNS} FROM dbo.SysUser AS u
                            JOIN dbo.[Role] AS r ON r.role_id=u.role_id ORDER BY u.user_id""")


@router.post("/users")
def add_user(data: NewUser, request: Request):
    with access(request, admin=True) as (db, actor):
        user = db.one(
            """INSERT dbo.SysUser(role_id,username,password_hash,display_name,is_enabled)
               OUTPUT inserted.user_id
               SELECT role_id,?,?,?,1 FROM dbo.[Role] WHERE role_code=?""",
            data.username, hash_password(data.password), data.display_name, data.role_code,
        )
        db.audit(actor["user_id"], "USER_CREATE", "SysUser", user["user_id"], f"新建账号，角色 {data.role_code}")
        return user


@router.patch("/users/{user_id}")
def edit_user(user_id: Id, data: EditUser, request: Request):
    changes = data.model_dump(exclude_none=True)
    with access(request, admin=True) as (db, actor):
        if not changes:
            raise HTTPException(422, "请提供需要修改的内容。")
        if user_id == actor["user_id"] and changes.keys() - {"display_name"}:
            raise HTTPException(409, "不能更改本人角色或状态，请在个人设置中修改密码。")
        old = db.one(
            f"""SELECT {USER_COLUMNS} FROM dbo.SysUser AS u WITH (UPDLOCK,HOLDLOCK)
                JOIN dbo.[Role] AS r ON r.role_id=u.role_id WHERE u.user_id=?""",
            user_id,
        )
        role = data.role_code or old["role_code"]
        enabled = old["is_enabled"] if data.is_enabled is None else data.is_enabled
        db.one(
            """UPDATE dbo.SysUser SET display_name=?, is_enabled=?,
                   role_id=(SELECT role_id FROM dbo.[Role] WHERE role_code=?),
                   password_hash=COALESCE(?,password_hash)
               OUTPUT inserted.user_id WHERE user_id=?""",
            data.display_name or old["display_name"], enabled, role,
            hash_password(data.password) if data.password else None, user_id,
        )
        summary = f"更新账号，角色 {role}，{'启用' if enabled else '停用'}"
        if data.password:
            summary += "，重置密码"
        db.audit(actor["user_id"], "USER_UPDATE", "SysUser", user_id, summary)
    if data.password or role != old["role_code"] or not enabled:
        revoke_user(user_id)
    return {"ok": True}
