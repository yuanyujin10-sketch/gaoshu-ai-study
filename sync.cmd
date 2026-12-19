@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/3] 检查本地未提交改动...
for /f "delims=" %%i in ('git status --porcelain') do (
  echo 本地有未提交的改动：%%i
  echo 请先 commit 或 stash，再运行 sync.cmd。
  pause
  exit /b 1
)
echo [2/3] 拉取 GitHub 最新代码...
git pull --ff-only
if errorlevel 1 (
  echo 拉取失败：本地分支可能和远端分叉，请先处理再同步。
  pause
  exit /b 1
)
echo [3/3] 运行后端测试...
python -m pytest tests -q
if errorlevel 1 (
  echo 测试失败，请先修复再重启服务。
  pause
  exit /b 1
)
echo.
echo 同步完成。如果后端或前端代码有变化，请重启 start.cmd 让服务生效。
pause
