@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/3] Checking local changes...
for /f "delims=" %%i in ('git status --porcelain') do (
  echo Local change: %%i
  echo Please commit or stash first.
  pause
  exit /b 1
)
echo [2/3] Pulling latest GitHub...
git pull --ff-only
if errorlevel 1 (
  echo Pull failed: local branch may have diverged. Please resolve.
  pause
  exit /b 1
)
echo [3/3] Running tests...
python -m pytest tests -q
if errorlevel 1 (
  echo Tests failed. Please fix before restarting.
  pause
  exit /b 1
)
echo.
echo Sync complete. Restart start.cmd if code changed.
pause
