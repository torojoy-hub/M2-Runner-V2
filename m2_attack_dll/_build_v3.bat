@echo off
echo === Building M2 Attack DLL V3 (SetTimer) ===
call "C:\Program Files (x86)\Microsoft Visual Studio\2019\Community\VC\Auxiliary\Build\vcvars32.bat" >nul 2>&1
if errorlevel 1 (
    call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars32.bat" >nul 2>&1
)
cl /nologo /LD /MT /W3 /O2 /D_CRT_SECURE_NO_WARNINGS m2_attack_dll.c /Fe:m2_attack_dll3.dll /link /DEF:m2_attack_dll.def user32.lib
if errorlevel 1 (
    echo BUILD FAILED
    pause
    exit /b 1
)
echo BUILD OK: m2_attack_dll3.dll
del /q m2_attack_dll.obj 2>nul
del /q m2_attack_dll3.exp 2>nul
del /q m2_attack_dll3.lib 2>nul
