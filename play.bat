@echo off
setlocal
cd /d "%~dp0"

set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"

where uv >nul 2>&1
if errorlevel 1 (
    echo [Error] uv is not installed yet.
    echo Please double-click install.bat first to set up Untitled26Dec.
    pause
    exit /b 1
)

if not exist "%~dp0.venv" (
    echo [Error] Virtual environment not found.
    echo Please double-click install.bat first to set up Untitled26Dec.
    pause
    exit /b 1
)

uv run python main.py %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo Untitled26Dec exited with error code %EXIT_CODE%.
    pause
)

exit /b %EXIT_CODE%
