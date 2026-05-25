@echo off
REM ============================================================
REM  M2 Attack DLL 编译脚本
REM  自动查找并初始化 VS 环境，无需手动打开 Developer Command Prompt
REM ============================================================

setlocal

cd /d "%~dp0"

echo === M2 Attack DLL Build ===

REM 检查 cl.exe 是否已在 PATH 中
where cl.exe >nul 2>&1
if %errorlevel%==0 (
    goto :found_msvc
)

REM 自动查找 vcvarsall.bat 并初始化 VS 环境
set VCVARS=
if exist "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat" set VCVARS="C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvarsall.bat" set VCVARS="C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvarsall.bat" set VCVARS="C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" set VCVARS="C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2019\Community\VC\Auxiliary\Build\vcvarsall.bat" set VCVARS="C:\Program Files\Microsoft Visual Studio\2019\Community\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2019\Professional\VC\Auxiliary\Build\vcvarsall.bat" set VCVARS="C:\Program Files\Microsoft Visual Studio\2019\Professional\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2019\Enterprise\VC\Auxiliary\Build\vcvarsall.bat" set VCVARS="C:\Program Files\Microsoft Visual Studio\2019\Enterprise\VC\Auxiliary\Build\vcvarsall.bat"
if exist "C:\Program Files\Microsoft Visual Studio\2019\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" set VCVARS="C:\Program Files\Microsoft Visual Studio\2019\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"

REM VS Insiders / Preview
for /f "delims=" %%i in ('dir /b /s "C:\Program Files\Microsoft Visual Studio\*vcvarsall.bat" 2^>nul') do (
    if not defined VCVARS set VCVARS="%%i"
)

if defined VCVARS (
    echo [VS] Initializing MSVC environment...
    call %VCVARS% x86 >nul 2>&1
    where cl.exe >nul 2>&1
    if %errorlevel%==0 (
        goto :found_msvc
    )
    echo [VS] MSVC init failed, trying x86 native...
    call %VCVARS% x86_native >nul 2>&1
    where cl.exe >nul 2>&1
    if %errorlevel%==0 (
        goto :found_msvc
    )
)

:found_msvc
echo [MSVC] Using cl.exe ...
cl /nologo /LD /MD /W3 /O2 /D_CRT_SECURE_NO_WARNINGS m2_attack_dll.c /Fe:m2_attack_dll.dll /link /DEF:m2_attack_dll.def user32.lib
if %errorlevel%==0 (
    echo.
    echo [MSVC] Build OK: m2_attack_dll.dll
    goto :done
) else (
    echo.
    echo [MSVC] Build FAILED
    goto :try_mingw
)

:try_mingw
REM 检查 MinGW
where i686-w64-mingw32-gcc >nul 2>&1
if %errorlevel%==0 (
    echo [MinGW] Using i686-w64-mingw32-gcc ...
    i686-w64-mingw32-gcc -shared -o m2_attack_dll.dll m2_attack_dll.c m2_attack_dll.def -lkernel32 -s -O2 -D_CRT_SECURE_NO_WARNINGS
    if %errorlevel%==0 (
        echo.
        echo [MinGW] Build OK: m2_attack_dll.dll
        goto :done
    ) else (
        echo [MinGW] Build FAILED
        goto :done
    )
)

where gcc >nul 2>&1
if %errorlevel%==0 (
    echo [GCC] Using gcc ...
    gcc -shared -o m2_attack_dll.dll m2_attack_dll.c m2_attack_dll.def -lkernel32 -s -O2 -D_CRT_SECURE_NO_WARNINGS -m32
    if %errorlevel%==0 (
        echo.
        echo [GCC] Build OK: m2_attack_dll.dll
        goto :done
    ) else (
        echo [GCC] Build FAILED - ensure 32-bit target with -m32
        goto :done
    )
)

echo ERROR: No C compiler found.
goto :done

:done
pause
