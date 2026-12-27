@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules;%ProgramFiles%\WindowsPowerShell\Modules"
set "mode="
if /i "%~1"=="--configure" set "mode=-Configure"
if /i "%~1"=="--build-only" set "mode=-BuildOnly"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0tools\start.ps1" %mode%
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
exit /b %rc%
