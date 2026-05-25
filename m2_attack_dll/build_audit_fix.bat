@echo off
REM Audit-fix -> m2_attack_dll2.dll (Runner default dll_attack_path)
setlocal
cd /d "%~dp0"

echo === M2 Attack DLL audit-fix build (m2_attack_dll2.dll) ===

cd /d "%~dp0\.."
python tools\sync_dll_offsets.py
if %errorlevel% neq 0 (
    echo [WARN] sync_dll_offsets failed — using existing offsets_from_python.h
)
cd /d "%~dp0"

where cl.exe >nul 2>&1
if %errorlevel%==0 goto :do_msvc

set "VCVARS="
if exist "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvarsall.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvarsall.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2019\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2019\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2019\Community\VC\Auxiliary\Build\vcvarsall.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2019\Community\VC\Auxiliary\Build\vcvarsall.bat"

for /f "delims=" %%i in ('dir /b /s "C:\Program Files\Microsoft Visual Studio\*\VC\Auxiliary\Build\vcvarsall.bat" 2^>nul') do (
    if not defined VCVARS set "VCVARS=%%i"
)

if defined VCVARS (
    echo [VS] Initializing x86: %VCVARS%
    call "%VCVARS%" x86 >nul 2>&1
    where cl.exe >nul 2>&1
    if %errorlevel%==0 goto :do_msvc
    call "%VCVARS%" x86_native >nul 2>&1
    where cl.exe >nul 2>&1
    if %errorlevel%==0 goto :do_msvc
)

goto :try_mingw

:do_msvc
echo [MSVC] Building 32-bit DLL ...
cl /nologo /LD /MT /W3 /O2 /D_CRT_SECURE_NO_WARNINGS m2_attack_dll.c /Fe:m2_attack_dll2.dll /link /DEF:m2_attack_dll.def user32.lib advapi32.lib
if %errorlevel%==0 goto :ok
echo [MSVC] Build FAILED
goto :try_mingw

:try_mingw
where i686-w64-mingw32-gcc >nul 2>&1
if %errorlevel%==0 (
    echo [MinGW] Building with i686-w64-mingw32-gcc ...
    i686-w64-mingw32-gcc -shared -o m2_attack_dll2.dll m2_attack_dll.c m2_attack_dll.def -luser32 -ladvapi32 -lkernel32 -s -O2 -D_CRT_SECURE_NO_WARNINGS
    if %errorlevel%==0 goto :ok
    echo [MinGW] Build FAILED
    exit /b 1
)

if exist "C:\msys64\mingw32\bin\gcc.exe" (
    echo [MinGW] Using C:\msys64\mingw32\bin\gcc ...
    "C:\msys64\mingw32\bin\gcc.exe" -shared -o m2_attack_dll2.dll m2_attack_dll.c m2_attack_dll.def -luser32 -ladvapi32 -lkernel32 -s -O2 -D_CRT_SECURE_NO_WARNINGS
    if %errorlevel%==0 goto :ok
)

where gcc >nul 2>&1
if %errorlevel%==0 (
    echo [GCC] Building with gcc -m32 ...
    gcc -shared -o m2_attack_dll2.dll m2_attack_dll.c m2_attack_dll.def -luser32 -ladvapi32 -lkernel32 -s -O2 -D_CRT_SECURE_NO_WARNINGS -m32
    if %errorlevel%==0 goto :ok
    echo [GCC] Build FAILED - need 32-bit MinGW (i686)
)

echo.
echo ERROR: No C compiler found on this PC.
echo Run from repo root:  powershell -File tools\build_dll_easy.ps1
echo Or install VS Build Tools (see docs\编译DLL-三步.md)
exit /b 1

:ok
if not exist m2_attack_dll2.dll (
    echo BUILD FAILED: m2_attack_dll2.dll not created
    exit /b 1
)
del /q m2_attack_dll.obj 2>nul
del /q m2_attack_dll2.exp 2>nul
del /q m2_attack_dll2.lib 2>nul
echo.
echo BUILD OK: %CD%\m2_attack_dll2.dll
echo Restart game and Runner completely.
exit /b 0
