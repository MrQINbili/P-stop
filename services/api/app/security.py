"""本机单进程登录会话。会话不写磁盘，重启或改密后重新登录。"""

import secrets
from contextlib import contextmanager
from threading import Lock
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request

from .db import database

COOKIE = "campus_session"
LIFETIME = 12 * 60 * 60
_hasher = PasswordHasher()
_lock = Lock()
_sessions: dict[str, tuple[int, float]] = {}


def hash_password(password: str) -> str:
    if not 8 <= len(password) <= 128 or not password.strip():
        raise ValueError("请使用 8 至 128 位非空白密码。")
    return _hasher.hash(password)


def verify_password(encoded: str, password: str) -> bool:
    try:
        return _hasher.verify(encoded, password)
    except (InvalidHashError, VerificationError):
        return False


def issue(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = monotonic()
    with _lock:
        for key, (_, expires) in list(_sessions.items()):
            if expires <= now:
                del _sessions[key]
        _sessions[token] = (user_id, now + LIFETIME)
    return token


def revoke(token: str):
    with _lock:
        _sessions.pop(token, None)


def revoke_user(user_id: int):
    with _lock:
        for key, (uid, _) in list(_sessions.items()):
            if uid == user_id:
                del _sessions[key]


USER_COLUMNS = "u.user_id,u.username,u.display_name,r.role_code,u.is_enabled"


@contextmanager
def access(request: Request, *, admin: bool = False):
    token = request.cookies.get(COOKIE, "")
    with _lock:
        uid, expires = _sessions.get(token, (None, 0))
    if uid is None or expires <= monotonic():
        revoke(token)
        raise HTTPException(401, "请先登录。")

    with database() as db:
        # 不信任客户端身份；每次读取最新权限，写入时持锁至提交。
        lock = "" if request.method in ("GET", "HEAD") else "WITH (HOLDLOCK)"
        rows = db.query(
            f"""SELECT {USER_COLUMNS} FROM dbo.SysUser AS u {lock}
                JOIN dbo.[Role] AS r ON r.role_id=u.role_id
                WHERE u.user_id=? AND u.is_enabled=1 AND r.role_code IN ('ADMIN','REGISTRAR')""",
            uid,
        )
        if not rows:
            revoke(token)
            raise HTTPException(401, "账号已停用，请重新登录。")
        user = rows[0]
        if admin and user["role_code"] != "ADMIN":
            raise HTTPException(403, "此操作仅管理员可用。")
        yield db, user
