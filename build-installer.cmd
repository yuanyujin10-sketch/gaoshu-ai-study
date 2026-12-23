@echo off
setlocal
set "ROOT=%~dp0"
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=D:\Apps\InnoSetup6\ISCC.exe"
if not exist "%ISCC%" exit /b 1
"%ISCC%" "%ROOT%installer-web\GaoshuAI-Setup-Offline.iss"
if errorlevel 1 exit /b 1
echo Setup built under dist\
exit /b 0
