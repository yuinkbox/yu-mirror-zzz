@echo off
rem 双击启动。优先用项目内的 .venv；没有就建一个；也可以复用已有环境。
setlocal
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
set "PYW=.venv\Scripts\pythonw.exe"

if not exist "%PY%" goto :bootstrap

"%PY%" -c "import ok, PySide6" >nul 2>nul
if errorlevel 1 (
    echo 运行环境缺少依赖，正在补齐...
    "%PY%" -m pip install --disable-pip-version-check --timeout 120 -r requirements.txt
    if errorlevel 1 goto :failed
)

start "" "%PYW%" "%~dp0main.py"
exit /b 0

:bootstrap
if defined YM_PYTHON (
    echo 使用指定的 Python：%YM_PYTHON%
    start "" "%YM_PYTHON%" "%~dp0main.py"
    exit /b 0
)

echo 首次运行：正在创建运行环境（需要 Python 3.12，联网下载依赖）...
py -3.12 -m venv .venv
if errorlevel 1 goto :failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -U pip
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --timeout 120 -r requirements.txt
if errorlevel 1 goto :failed

start "" ".venv\Scripts\pythonw.exe" "%~dp0main.py"
exit /b 0

:failed
echo.
echo 环境准备失败。可以试试：
echo   1) 检查网络后重新运行本文件；
echo   2) 复用已有环境：set YM_PYTHON=某个 pythonw.exe 的完整路径，再运行本文件。
pause
exit /b 1
