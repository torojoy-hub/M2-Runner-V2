@echo off
setlocal
cd /d "%~dp0"

set "TMP=m2_out"
set "TARGET=m2_attack_dll2.dll"

tasklist /fi "imagename eq game_m2.exe" 2>nul | find /i "game_m2.exe" >nul
if not errorlevel 1 (
  echo ERROR: game_m2.exe is running. Close the game before replacing %TARGET%.
  set "RC=1"
  goto :finish
)

call build.bat "%TMP%"
if errorlevel 1 (
  set "RC=1"
  goto :finish
)

copy /Y "%TMP%.dll" "%TARGET%" >nul
if errorlevel 1 (
  echo COPY FAILED: %TARGET% may be loaded by game_m2.exe. Close the game and run again.
  set "RC=1"
  goto :finish
)

echo UPDATED: %TARGET%
echo.
echo DLL OPS (required before valid runtime test):
echo   1. Close game_m2.exe completely, then reopen
echo   2. Restart Runner (fresh inject)
echo   3. Logs must show build time/route matching this file
echo   4. Must NOT see: TEST_INVALID WARN already_injected
echo.
set "RC=0"

:finish
if not defined M2_BUILD_NO_PAUSE (
  echo.
  if "%RC%"=="0" (
    echo BUILD_AND_COPY SUCCESS.
  ) else (
    echo BUILD_AND_COPY FAILED. Read the message above.
  )
  pause
)
exit /b %RC%
