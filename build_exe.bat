@echo off
REM 打包 Kimi 用量悬浮窗为 onedir 目录版（使用项目内 .venv 隔离环境）
REM onedir 相比 onefile：少一个 bootloader 进程、启动不解压临时目录、内存更省
REM 构建后把 dist\KimiUsageWidget\ 拍平为 dist\KimiUsageWidget.exe + dist\_internal\
cd /d %~dp0
if not exist .venv (
    python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -q pyinstaller
pyinstaller --noconfirm --clean KimiUsageWidget.spec
if errorlevel 1 exit /b 1

REM 拍平到 dist 根目录
xcopy "dist\KimiUsageWidget\*" "dist\" /E /I /Y /Q >nul
rmdir /S /Q "dist\KimiUsageWidget"
echo.
echo 完成：dist\KimiUsageWidget.exe（依赖 dist\_internal\，移动时需整目录一起）
pause
