@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0services\api" || exit /b 1
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
    echo 请先运行一键启动.cmd 并完成数据库配置。
    popd
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m import_demo
set "rc=%errorlevel%"
popd
pause
exit /b %rc%
