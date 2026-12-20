@echo off
chcp 65001 >nul
setlocal EnableExtensions DisableDelayedExpansion
set "PS1=%~dp0在线管理.ps1"
set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS1%" (
  echo 未找到在线管理.ps1，请确认它与本入口位于同一文件夹。
  pause
  exit /b 1
)
if not exist "%PS_EXE%" (
  echo 未找到 Windows PowerShell 5.1，无法启动在线管理工具。
  pause
  exit /b 1
)
start "" "%PS_EXE%" -NoLogo -NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File "%PS1%"
endlocal
