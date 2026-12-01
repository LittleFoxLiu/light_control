@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements-voice.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m scripts.setup_voice
if errorlevel 1 goto fail
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\configure_startup.ps1"
if errorlevel 1 goto fail
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\create_desktop_shortcut.ps1"
if errorlevel 1 goto fail
start "" ".venv\Scripts\pythonw.exe" "%~dp0launch_web.py" --background
echo Setup complete. Light bar runs in the background and starts at Windows sign-in.
pause
exit /b 0
:fail
echo Setup failed. Check the messages above, then retry.
pause
exit /b 1
