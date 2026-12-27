"""用 Windows 当前用户的 DPAPI 保存本机配置。明文仅在进程内使用。"""
import ctypes
import json
import os
from pathlib import Path


class _Blob(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _protect(data: bytes, *, decrypt: bool) -> bytes:
    library = ctypes.WinDLL("crypt32", use_last_error=True)
    transform = library.CryptUnprotectData if decrypt else library.CryptProtectData
    source = ctypes.create_string_buffer(data)
    encrypted = _Blob(len(data), ctypes.addressof(source))
    out = _Blob()
    # CRYPTPROTECT_UI_FORBIDDEN，禁止系统另弹密码提示。
    if not transform(ctypes.byref(encrypted), None, None, None, None, 1, ctypes.byref(out)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out.data, out.length)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.data))


def read_private(path: Path) -> dict:
    return json.loads(_protect(path.read_bytes(), decrypt=True))


def write_private(path: Path, values: dict) -> None:
    encrypted = _protect(json.dumps(values).encode(), decrypt=False)
    pending = path.with_suffix(".tmp")
    pending.write_bytes(encrypted)
    os.replace(pending, path)
