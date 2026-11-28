@echo off
chcp 65001 >nul
cd /d "%~dp0"

where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0main.py"
    exit /b 0
)

where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw "%~dp0main.py"
    exit /b 0
)

where python >nul 2>nul
if %errorlevel%==0 (
    python "%~dp0main.py"
    if %errorlevel% neq 0 pause
    exit /b %errorlevel%
)

echo [错误] 未检测到 Python 环境。
echo 请先安装 Python 3.10+ 并执行: pip install -r requirements.txt
pause
exit /b 1
