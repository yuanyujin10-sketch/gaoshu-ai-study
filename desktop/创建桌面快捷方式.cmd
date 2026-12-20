@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws = New-Object -ComObject WScript.Shell; $lnk = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) '高数 AI 学习包.lnk'; $sc = $ws.CreateShortcut($lnk); $sc.TargetPath = '%~dp0GaoshuAI.exe'; $sc.WorkingDirectory = '%~dp0'; $sc.IconLocation = '%~dp0GaoshuAI.exe,0'; $sc.Description = '高数 AI 学习包'; $sc.Save(); Write-Output ('已创建：' + $lnk)"
