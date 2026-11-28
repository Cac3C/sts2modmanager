@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   杀戮尖塔 2 模组管理器 - 单文件 EXE 打包
echo ==========================================
echo.

python -c "import PyInstaller" >nul 2>nul
if %errorlevel% neq 0 (
    echo 未检测到 PyInstaller，正在安装...
    pip install pyinstaller
    if %errorlevel% neq 0 (
        echo [错误] PyInstaller 安装失败，请检查 Python / pip 环境。
        pause
        exit /b 1
    )
)

echo 正在打包 dist\STS2ModManager.exe ...
python -m PyInstaller --clean --noconfirm sts2_manager.spec
if %errorlevel% neq 0 (
    echo [错误] 打包失败。
    pause
    exit /b 1
)

echo.
echo [成功] 已生成单文件程序: %~dp0dist\STS2ModManager.exe
echo 可直接将 STS2ModManager.exe 上传至 GitHub Releases 或分发使用。
pause
