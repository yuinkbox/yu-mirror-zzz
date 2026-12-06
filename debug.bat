@echo off
rem 带控制台调试启动：报错会留在窗口里。
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo 还没有运行环境，请先双击 run.bat 完成初始化。
    pause
    exit /b 1
)

".venv\Scripts\python.exe" "%~dp0main.py"
pause
