"""启动单个 Windows 本机服务，重复双击只重新打开网页；--dev 仅供本机前后端分离调试。"""
import argparse
import os
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn

from local_settings import read_private, write_private
from setup_wizard import Wizard

STATE = Path(__file__).resolve().parent / ".campus"
SESSION = STATE / "running.bin"
DEV_HOST = "127.0.0.1"
DEV_PORT = 8000
DEV_ORIGIN = "http://127.0.0.1:5173"


def show(url: str) -> None:
    if os.environ.get("CAMPUS_NO_BROWSER") != "1":
        os.startfile(url)


def open_ready(server: uvicorn.Server, url: str) -> None:
    while not server.started:
        time.sleep(0.1)
    print(f"高校学籍管理系统已启动  {url.split('#')[0]}\n保持此窗口开启。按 Ctrl+C 停止服务。", flush=True)
    try:
        show(url)
    except OSError:
        print("浏览器无法自动打开，请将下方本机链接复制到浏览器，勿分享此链接。", url, flush=True)


def open_dev_ready(server: uvicorn.Server, fragment: str) -> None:
    while not server.started:
        time.sleep(0.1)
    print(f"开发模式后端已启动  http://{DEV_HOST}:{DEV_PORT}", flush=True)
    if fragment:
        print(f"首次配置入口（请先启动 npm run dev）：{DEV_ORIGIN}/{fragment}", flush=True)
    else:
        print(f"前端开发地址（请先启动 npm run dev）：{DEV_ORIGIN}/", flush=True)
    print("请在 apps/admin 运行 npm run dev；按 Ctrl+C 停止后端。", flush=True)


def run(configure: bool, dev: bool = False) -> int:
    import msvcrt
    from app.main import app, dist

    if not dev and not (dist / "index.html").exists():
        raise RuntimeError("网页构建文件缺失，请重新运行一键启动。")
    STATE.mkdir(exist_ok=True)
    with (STATE / "server.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            if configure:
                raise RuntimeError("请先关闭正在运行的学籍系统，再重新配置。") from None
            if dev:
                raise RuntimeError("已有学籍系统实例正在运行，请先关闭后再启动开发模式。") from None
            if not SESSION.is_file():
                print("启动窗口正在准备，请稍候。")
                return 0
            existing = read_private(SESSION)
            show(f"http://127.0.0.1:{int(existing['port'])}/" + existing["fragment"])
            return 0

        SESSION.unlink(missing_ok=True)
        wizard = Wizard(STATE / "connection.bin")
        print("正在检查本机设置和数据库连接…", flush=True)
        wizard.restore(configure)
        app.state.wizard = wizard
        if dev:
            fragment = f"#setup={wizard.key}" if wizard.key else ""
            server = uvicorn.Server(uvicorn.Config(
                app, host=DEV_HOST, port=DEV_PORT, log_level="info",
            ))
            threading.Thread(target=open_dev_ready, args=(server, fragment), daemon=True).start()
            server.run()
            return 0
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            fragment = f"#setup={wizard.key}" if wizard.key else ""
            url = f"http://127.0.0.1:{port}/{fragment}"
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
            write_private(SESSION, {"port": port, "fragment": fragment})
            try:
                threading.Thread(target=open_ready, args=(server, url), daemon=True).start()
                server.run(sockets=[sock])
            finally:
                SESSION.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--configure", action="store_true")
    parser.add_argument("--dev", action="store_true", help="开发模式：仅在本机 8000 端口提供 API，供 Vite 代理")
    try:
        arguments = parser.parse_args()
        sys.exit(run(arguments.configure, arguments.dev))
    except KeyboardInterrupt:
        pass
    except RuntimeError as exc:
        sys.exit(str(exc))
    except OSError:
        sys.exit("无法启动本机服务，请确认当前用户拥有项目目录写入权限。")
