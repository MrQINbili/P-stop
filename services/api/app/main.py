"""同源提供 Vue 静态文件与本机 API。只通过本机回环地址启动单进程。"""

import re
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from setup_wizard import router as setup_router

from .db import database
from .routers import accounts, catalog, students

app = FastAPI(title="高校学籍管理系统", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def local_only(request: Request, call_next):
    host = request.headers.get("host", "").lower()
    if not re.fullmatch(r"(?:localhost|127\.0\.0\.1)(?::[0-9]{1,5})?", host):
        return JSONResponse({"detail": "仅允许本机访问。"}, 403)
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if (request.headers.get("x-campus-request") != "1"
                or (origin and origin != f"{request.url.scheme}://{host}")
                or request.headers.get("sec-fetch-site") not in (None, "same-origin")):
            return JSONResponse({"detail": "请从学籍系统原页面提交。"}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
    if request.url.path.startswith("/api/") or request.url.path in ("/", "/index.html"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, error: RequestValidationError):
    # FastAPI 默认校验异常会包含用户输入，登录与改密接口不能回显。
    issue = error.errors()[0]
    field = issue.get("loc", ())[-1:]
    detail = "提交的内容不符合要求，请检查必填项、格式和取值范围。"
    if field in (("student_no",), ("student_name",)):
        detail = "请核对学号或姓名的长度及格式。"
    elif field in (("password",), ("new_password",), ("admin_password",)):
        detail = "请核对密码，新密码为 8 至 128 位，不能全为空白。"
    elif field in (("admission_date",), ("start_date",), ("end_date",)):
        detail = "请使用有效日期，格式为 YYYY-MM-DD。"
    elif field in (("reason",), ("review_note",)):
        detail = "请输入 1 至 500 字的说明。"
    elif issue["type"] == "extra_forbidden":
        detail = "请求包含不支持的字段。"
    return JSONResponse({"detail": detail}, 422)


@app.get("/api/health")
def health():
    with database() as db:
        db.one("SELECT dbo.fn_LocalNow() AS server_time")
    return {"ok": True}


for router in (setup_router, accounts.router, catalog.router, students.router):
    app.include_router(router, prefix="/api")
dist = Path(__file__).resolve().parents[3] / "apps" / "admin" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="admin")
