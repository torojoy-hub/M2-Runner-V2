@echo off
call "C:\Program Files\Microsoft Visual Studio\18\Insiders\VC\Auxiliary\Build\vcvarsall.bat" x86 >nul 2>&1
cd /d "%~dp0"
cl /nologo /LD /MT /W3 /O2 /D_CRT_SECURE_NO_WARNINGS m2_attack_dll.c /Fe:m2_attack_dll2.dll /link /DEF:m2_attack_dll.def user32.lib
echo.
if exist m2_attack_dll2.dll (
    echo BUILD SUCCESS: m2_attack_dll2.dll
) else (
    echo BUILD FAILED
)
