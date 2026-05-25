@echo off
setlocal
cd /d "%~dp0"

echo [RUNNER V2] Preparing local Python environment...

set "PY_CMD="
where py >nul 2>nul
if "%errorlevel%"=="0" (
    py -3 --version >nul 2>nul
    if "%errorlevel%"=="0" set "PY_CMD=py -3"
)

if "%PY_CMD%"=="" (
    where python >nul 2>nul
    if "%errorlevel%"=="0" set "PY_CMD=python"
)

if "%PY_CMD%"=="" (
    echo ERROR: Python was not found.
    echo Please install Python 3.10+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [RUNNER V2] Creating .venv...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo ERROR: Failed to create .venv
        pause
        exit /b 1
    )
)

set "VENV_PY=.venv\Scripts\python.exe"
echo [RUNNER V2] Installing dependencies...
"%VENV_PY%" -m pip install --upgrade pip setuptools wheel
"%VENV_PY%" -m pip install -r requirements_v2.txt
if errorlevel 1 (
    echo ERROR: Dependency install failed.
    pause
    exit /b 1
)

echo [RUNNER V2] Environment ready.
pause
