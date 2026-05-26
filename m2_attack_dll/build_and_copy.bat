@echo off
setlocal
cd /d "%~dp0"

set "TMP=m2_out"
set "TARGET=m2_attack_dll2.dll"

call build.bat "%TMP%"
if errorlevel 1 exit /b 1

copy /Y "%TMP%.dll" "%TARGET%" >nul
if errorlevel 1 (
  echo COPY FAILED: %TARGET% may be loaded by game_m2.exe. Close the game and run again.
  exit /b 1
)

echo UPDATED: %TARGET%
echo.
echo DLL OPS (required before valid runtime test):
echo   1. Close game_m2.exe completely, then reopen
echo   2. Restart Runner (fresh inject)
echo   3. Logs must show build time/route matching this file
echo   4. Must NOT see: TEST_INVALID WARN already_injected
echo.
exit /b 0
