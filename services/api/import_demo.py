"""通过当前用户保存的 Windows 数据库配置执行单批次演示 SQL。"""
from pathlib import Path

from app.db import Database
from local_settings import read_private
from provision import make_connection
from launcher import STATE

SCRIPT = Path(__file__).resolve().parents[2] / 'database/seed/002_demo.sql'


def main():
    import mssql_python as driver

    try:
        settings = read_private(STATE / 'connection.bin')
        connection = make_connection(**settings)
    except (OSError, ValueError, TypeError):
        raise SystemExit('请先双击一键启动.cmd，在浏览器完成首次数据库配置。') from None
    print(f"本次目标：{settings['server']} / {settings['database']}")
    if input('仅可用于演示库。确认添加模拟数据？[Y/N] ').strip().upper() != 'Y':
        return
    try:
        with driver.connect(connection, autocommit=True, timeout=10) as conn:
            conn.timeout = 60
            with conn.cursor() as cur:
                row = Database(cur).one(SCRIPT.read_text(encoding='utf-8-sig'))
                print(row['result'])
    except driver.Error as exc:
        code = getattr(exc, 'native_error', None)
        raise SystemExit(f'导入失败（{code}）。请核对连接、专用库权限和演示编号是否冲突。') from None


if __name__ == '__main__':
    main()
