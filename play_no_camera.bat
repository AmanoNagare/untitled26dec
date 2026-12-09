@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0play_no_camera.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo Untitled26Dec exited with error code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%
