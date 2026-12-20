@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PORT=8000
if exist "%~dp0.venv\Scripts\python.exe" (
  set "PY=%~dp0.venv\Scripts\python.exe"
) else (
  set "PY=python"
)
echo 启动高数 AI 学习包：http://127.0.0.1:%PORT%
echo 首次使用请先运行 update.cmd 安装依赖；按 Ctrl+C 停止服务。
"%PY%" -m uvicorn app.main:app --host 0.0.0.0 --port %PORT%
