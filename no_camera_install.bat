@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0no_camera_install.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo Untitled26Dec No-Camera setup/bridge exited with error code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%
