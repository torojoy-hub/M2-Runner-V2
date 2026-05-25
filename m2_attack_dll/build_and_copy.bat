@echo off
cd /d "%~dp0"
call _build_now.bat
if not exist m2_attack_dll.dll (
    echo BUILD FAILED
    exit /b 1
)
copy /Y m2_attack_dll.dll m2_attack_dll2.dll
echo OK: m2_attack_dll2.dll updated
exit /b 0
