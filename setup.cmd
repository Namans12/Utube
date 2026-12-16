@echo off
setlocal
cd /d "%~dp0"
where ffmpeg >nul 2>&1 || goto :missing
where ffprobe >nul 2>&1 || goto :missing
where node >nul 2>&1 || goto :missing
if not exist ".venv\Scripts\python.exe" py -3.14 -m venv .venv
if not exist ".venv\Scripts\python.exe" goto :failed
".venv\Scripts\python.exe" -m pip install --upgrade --pre --only-binary=:all: -r requirements.txt || goto :failed
".venv\Scripts\python.exe" -c "import sys,tkinter,yt_dlp,yt_dlp_ejs; assert sys.version_info[:2]==(3,14)" || goto :failed
echo Ready. Double-click Launch.cmd.
exit /b 0

:missing
echo Install FFmpeg including ffprobe and Node.js, then reopen your terminal.
:failed
echo Setup did not finish. Check README.md and the messages above.
pause
exit /b 1
