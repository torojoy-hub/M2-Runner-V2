@echo off
setlocal
cd /d "%~dp0"

set "OUT=%~1"
if "%OUT%"=="" set "OUT=m2_out"
for %%F in ("%OUT%") do set "OUT_BASE=%%~nF"

echo === M2 attack DLL build ===
echo Output: %OUT%.dll

where cl.exe >nul 2>&1
if %errorlevel%==0 goto :build

set "VCVARS="
for %%P in (
  "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat"
  "C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvarsall.bat"
  "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvarsall.bat"
  "C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
  "C:\Program Files\Microsoft Visual Studio\2019\Community\VC\Auxiliary\Build\vcvarsall.bat"
  "C:\Program Files\Microsoft Visual Studio\2019\Professional\VC\Auxiliary\Build\vcvarsall.bat"
  "C:\Program Files\Microsoft Visual Studio\2019\Enterprise\VC\Auxiliary\Build\vcvarsall.bat"
  "C:\Program Files\Microsoft Visual Studio\2019\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
) do (
  if not defined VCVARS if exist %%~P set "VCVARS=%%~P"
)

if not defined VCVARS (
  for /f "delims=" %%P in ('dir /b /s "C:\Program Files\Microsoft Visual Studio\*vcvarsall.bat" 2^>nul') do (
    if not defined VCVARS set "VCVARS=%%P"
  )
)

if not defined VCVARS (
  echo ERROR: vcvarsall.bat not found.
  exit /b 1
)

echo MSVC: %VCVARS%
call "%VCVARS%" x86 >nul
if errorlevel 1 exit /b 1

:build
cl /nologo /LD /MT /W3 /O2 /D_CRT_SECURE_NO_WARNINGS m2_attack_dll.c /Fe:%OUT% /link /DEF:m2_attack_dll.def user32.lib advapi32.lib
if errorlevel 1 (
  echo BUILD FAILED: %OUT%.dll
  exit /b 1
)

if exist "%OUT_BASE%.exp" del /f /q "%OUT_BASE%.exp"
if exist "%OUT_BASE%.lib" del /f /q "%OUT_BASE%.lib"
if exist "m2_attack_dll.obj" del /f /q "m2_attack_dll.obj"

echo BUILD OK: %OUT%.dll
exit /b 0
