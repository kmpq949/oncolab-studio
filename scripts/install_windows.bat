@echo off
setlocal
title OncoLab Studio - Windows Installer (No Admin Required)
cd /d "%~dp0\.."

echo ============================================================
echo   OncoLab Studio v0.1.0 - Windows x64 Installation Script
echo   Local-First · Research Use Only · No Admin Required
echo ============================================================
echo.

where uv >nul 2>&1
if %errorlevel% neq 0 (
    where python >nul 2>&1
    if %errorlevel% neq 0 (
        echo [ERROR] Neither "uv" nor Python 3.11+ was found on PATH.
        echo Please install Python 3.12 (user-space, no admin needed) or uv:
        echo   https://docs.astral.sh/uv/getting-started/installation/
        pause
        exit /b 1
    )
    echo [INFO] Creating local Python virtual environment (.venv)...
    python -m venv .venv
    call .venv\Scripts\activate.bat
    python -m pip install --upgrade pip
    pip install -e .
) else (
    echo [INFO] Syncing locked Python dependencies with uv (uv.lock)...
    uv sync --frozen --python 3.12
    if %errorlevel% neq 0 (
        echo [WARN] Frozen sync failed; retrying standard uv sync...
        uv sync
    )
)

where npm >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Node.js / npm was not found on PATH.
    echo Please install Node.js 20+ LTS to build the local frontend bundle.
    pause
    exit /b 1
)

echo [INFO] Installing locked frontend dependencies (package-lock.json)...
call npm --prefix frontend ci
if %errorlevel% neq 0 (
    call npm --prefix frontend install
)

echo [INFO] Building production frontend bundle (zero runtime CDN)...
call npm --prefix frontend run build
if %errorlevel% neq 0 (
    echo [ERROR] Frontend build failed.
    pause
    exit /b 1
)

echo [INFO] Generating deterministic synthetic oncology example files...
if exist ".venv\Scripts\python.exe" (
    set PYTHONPATH=%CD%
    .venv\Scripts\python.exe examples\generate_example_dataset.py
)

echo.
echo [SUCCESS] OncoLab Studio v0.1.0 installation complete!
echo Run Start-OncoLabStudio.bat (or scripts\launch_windows.bat) to start locally.
pause
exit /b 0
