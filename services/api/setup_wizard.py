"""仅允许启动者在浏览器里执行一次数据库配置。"""
import os
import secrets
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from local_settings import read_private, write_private

router = APIRouter()


class SetupForm(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    server: str = Field(min_length=1, max_length=256)
    database: str = Field(min_length=1, max_length=128)
    sql_user: str = Field(default="", max_length=128)
    sql_password: str = Field(default="", max_length=1024, repr=False)
    trust_certificate: StrictBool = False
    admin_name: str = Field(default="", max_length=64)
    admin_password: str = Field(default="", max_length=128, repr=False)


class Wizard:
    def __init__(self, file: Path):
        self.file = file
        self.key = secrets.token_urlsafe()
        self.lock = Lock()
        self.message = ""
        self.defaults = {"database": os.getenv("CAMPUS_DEFAULT_DB", "CampusRecords")}

    def restore(self, configure: bool) -> None:
        from provision import ProvisionError, provision

        if configure:
            os.environ.pop("CAMPUS_DB_CONNECTION", None)
        if os.getenv("CAMPUS_DB_CONNECTION"):
            self.key = ""
            return
        if not self.file.is_file():
            return
        try:
            settings = read_private(self.file)
            form = SetupForm(**settings)
        except (OSError, ValueError, TypeError):
            self.message = "无法读取本机连接设置，请重新填写。"
            return
        self.defaults.update(form.model_dump(exclude={"sql_password", "admin_name", "admin_password"}))
        if not configure:
            try:
                os.environ["CAMPUS_DB_CONNECTION"] = provision(**settings)
                self.key = ""
            except ProvisionError as exc:
                self.message = str(exc)

    def authorized(self, request: Request) -> bool:
        return bool(self.key) and secrets.compare_digest(
            request.headers.get("x-setup-token", "").encode(), self.key.encode()
        )


@router.get("/setup")
def status(request: Request):
    wizard = getattr(request.app.state, "wizard", None)
    if not wizard or not wizard.key:
        return {"required": False}
    if not wizard.authorized(request):
        return {"required": True, "locked": True}
    return {"required": True, "message": wizard.message, **wizard.defaults}


@router.post("/setup")
def configure(data: SetupForm, request: Request):
    from provision import NeedsAdmin, ProvisionError, provision

    wizard = getattr(request.app.state, "wizard", None)
    if not wizard or not wizard.authorized(request):
        raise HTTPException(403, "请通过一键启动窗口打开配置页。")
    with wizard.lock:
        if not wizard.authorized(request):
            raise HTTPException(409, "已完成配置，请刷新并登录。")
        try:
            connection = provision(**data.model_dump())
        except NeedsAdmin:
            return {"needs_admin": True}
        except ProvisionError as exc:
            raise HTTPException(400, str(exc)) from None
        try:
            write_private(wizard.file, data.model_dump(exclude={"admin_name", "admin_password"}))
        except OSError:
            raise HTTPException(500, "数据库已就绪，本机设置保存失败。请检查项目目录写入权限后重新连接。") from None
        os.environ["CAMPUS_DB_CONNECTION"] = connection
        wizard.key = ""
        return {"required": False}
