@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0database" || exit /b 1
where sqlcmd.exe >nul 2>&1
if errorlevel 1 (
    echo 未找到 sqlcmd.exe，请先安装 Microsoft sqlcmd 并重新打开窗口。
    goto failed
)
echo 使用 Windows 当前登录身份。只选择已新建的专用空白测试库。
echo 脚本保留数据库结构，回滚测试行，不删除已有数据库。
set "server="
set "dbname="
set /p "server=SQL Server 2025 实例名或地址: "
set /p "dbname=空白测试库名: "
if not defined server goto failed
if not defined dbname goto failed
echo 目标为 !server! 上的 !dbname!
choice /C YN /N /M "确认初始化并运行测试？[Y/N] "
if not "!errorlevel!"=="1" goto failed
sqlcmd.exe -S "!server!" -d "!dbname!" -E -b -I -f 65001 -i verify.sql
if errorlevel 1 goto failed
echo 验收通过。请保留窗口输出，另行验证双会话并发。
popd
pause
exit /b 0
:failed
echo 验收未完成。请检查上方提示，不要在已有数据的库中重试。
popd
pause
exit /b 1
