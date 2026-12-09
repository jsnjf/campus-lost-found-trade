@echo off
rem 一键门禁入口（Windows）。
rem 双击或在终端执行：gate.bat
rem 只跑部分：gate.bat -SkipFrontend    gate.bat -SkipPytest
rem
rem 为什么要有这个包装：很多 Windows 机器默认 ExecutionPolicy=Restricted，
rem 直接双击 .ps1 会被安全策略拒绝；这里用进程级 Bypass 调起，不改系统设置。
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\gate.ps1" %*
set "code=%errorlevel%"
endlocal & exit /b %code%
