$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path (Join-Path $PSScriptRoot ".."))

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  OncoLab Studio v0.1.0 — Windows PowerShell Installer" -ForegroundColor Cyan
Write-Host "  Local-First · Research Use Only · No Admin Required" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

if (Get-Command uv -ErrorAction SilentlyContinue) {
    Write-Host "[INFO] Syncing locked Python environment via uv.lock..."
    uv sync --frozen --python 3.12
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    Write-Host "[INFO] Creating .venv and installing dependencies..."
    python -m venv .venv
    & ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
    & ".\.venv\Scripts\pip.exe" install -e .
} else {
    throw "Neither uv nor Python 3.11+ found on PATH."
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw "Node.js / npm not found on PATH. Install Node.js 20+ LTS first."
}

Write-Host "[INFO] Installing frontend dependencies and building local bundle..."
npm --prefix frontend ci
npm --prefix frontend run build

$env:PYTHONPATH = (Get-Location).Path
& ".\.venv\Scripts\python.exe" examples\generate_example_dataset.py

Write-Host "`n[SUCCESS] OncoLab Studio installed. Run .\Start-OncoLabStudio.bat to launch." -ForegroundColor Green
