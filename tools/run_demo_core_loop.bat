@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo.
echo  RUNNER V2 - core 打怪演示
echo  请先开游戏并进图，旁边要有怪
echo.
python tools\demo_core_loop.py %*
echo.
pause
