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
