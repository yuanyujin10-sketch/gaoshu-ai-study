@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在生成 Windows 桌面版（自带 .NET 运行时）...
dotnet publish desktop\app.csproj -c Release -r win-x64 --self-contained true -p:PublishSingleFile=false -o "dist\desktop"
if errorlevel 1 (
  echo 桌面版生成失败。请确认已安装 .NET SDK 9。
  exit /b 1
)
if not exist "dist\desktop\desktop-config.json" if exist "desktop\desktop-config.json" copy /Y "desktop\desktop-config.json" "dist\desktop\desktop-config.json" >nul
if exist "desktop\使用说明.txt" copy /Y "desktop\使用说明.txt" "dist\desktop\使用说明.txt" >nul
if exist "desktop\创建桌面快捷方式.cmd" copy /Y "desktop\创建桌面快捷方式.cmd" "dist\desktop\创建桌面快捷方式.cmd" >nul
if exist "dist\desktop\wv2data" rmdir /s /q "dist\desktop\wv2data"
if exist "dist\desktop\desktop.log" del /q "dist\desktop\desktop.log"
if not exist "dist\desktop\MicrosoftEdgeWebView2Setup.exe" (
  echo 正在下载 WebView2 运行时安装包...
  powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' -OutFile 'dist\desktop\MicrosoftEdgeWebView2Setup.exe' -UseBasicParsing" >nul 2>nul
)
echo 桌面版已生成：dist\desktop\GaoshuAI.exe
