@echo off
net session >nul 2>&1
if not "%errorlevel%"=="0" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [RUNNER V2] Local environment not found.
    echo Please run INSTALL_RUNNER_V2_ENV.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" run_v2.py
pause
