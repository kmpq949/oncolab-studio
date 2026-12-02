@echo off
setlocal
title OncoLab Studio v0.1.0 - Local Launcher
cd /d "%~dp0\.."

echo ============================================================
echo   OncoLab Studio v0.1.0 — Pharmacology Foundation
echo   Localhost Only (127.0.0.1) · Research Use Only
echo ============================================================
echo.

if not exist "frontend\dist\index.html" (
    echo [INFO] Frontend production bundle not found. Running installer first...
    call scripts\install_windows.bat
    if %errorlevel% neq 0 exit /b %errorlevel%
)

where uv >nul 2>&1
if %errorlevel%==0 (
    uv run python scripts\launch_local.py
) else if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe scripts\launch_local.py
) else (
    echo [ERROR] Python environment not initialized. Run scripts\install_windows.bat first.
    pause
    exit /b 1
)

if %errorlevel% neq 0 pause
exit /b %errorlevel%
