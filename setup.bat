@echo off
rem Sets up Jarvis: Python packages, wake word model and shortcuts.
rem Add --no-startup to leave out starting at sign-in.
setlocal
cd /d "%~dp0"
py -3.10 --version >nul 2>&1
if errorlevel 1 (
  echo Python 3.10 was not found. Install it from https://www.python.org/downloads/ and run this again.
  goto failed
)
if not exist .venv\Scripts\python.exe py -3.10 -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 goto failed
if not exist config.json copy config.example.json config.json >nul
.venv\Scripts\python install.py %*
if errorlevel 1 goto failed
where claude >nul 2>&1
if errorlevel 1 echo Claude Code was not found. Install it, or choose Gemini in Jarvis's settings.
echo.
echo Jarvis is ready. Open it from the Desktop shortcut.
pause
exit /b 0
:failed
echo.
echo Setup did not finish.
pause
exit /b 1
