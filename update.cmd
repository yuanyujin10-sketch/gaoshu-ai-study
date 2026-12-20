@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在安装/更新依赖...
python -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
  echo 依赖安装失败，请检查网络或 Python 环境。
  exit /b 1
)
echo 依赖已就绪。
if exist "desktop\app.csproj" (
  where dotnet >nul 2>nul
  if not errorlevel 1 (
    echo 正在更新 Windows 桌面版...
    call "%~dp0build-desktop.cmd"
  )
) else (
  echo 未找到 desktop\app.csproj，跳过桌面版构建。
)
exit /b 0
