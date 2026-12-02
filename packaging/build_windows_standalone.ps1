<#
.SYNOPSIS
    Reproducible Windows x64 standalone builder for OncoLab Studio v1.0.0 (No Admin Required).
.DESCRIPTION
    1. Builds production frontend SPA (zero runtime CDN).
    2. Exports frozen Python requirements and CycloneDX 1.5 SBOM.
    3. Packages OncoLabStudio-v1.0.0-win64 via PyInstaller.
    4. Emits SHA-256 verification checksums for enterprise IT software review.
#>
$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

Write-Host "[1/5] Building frontend SPA..." -ForegroundColor Cyan
npm --prefix frontend ci
npm --prefix frontend run build

Write-Host "[2/5] Syncing locked Python environment & generating CycloneDX SBOM..." -ForegroundColor Cyan
uv sync --frozen --python 3.12
uv export --frozen --no-hashes --no-dev --format requirements-txt > packaging/requirements-locked.txt
uv run python packaging/generate_sbom.py

Write-Host "[3/5] Running automated scientific & security verification..." -ForegroundColor Cyan
uv run pytest -q tests/unit tests/security tests/scientific

Write-Host "[4/5] Building standalone PyInstaller bundle..." -ForegroundColor Cyan
uv run --with pyinstaller pyinstaller --noconfirm --clean packaging/oncolab_studio.spec --distpath packaging/dist --workpath packaging/build

Write-Host "[5/5] Writing SHA-256 manifest..." -ForegroundColor Cyan
$ExePath = Join-Path $RepoRoot "packaging/dist/OncoLabStudio-v1.0.0-win64/OncoLabStudio.exe"
if (Test-Path $ExePath) {
    $Hash = (Get-FileHash -Algorithm SHA256 $ExePath).Hash
    "$Hash  OncoLabStudio.exe" | Out-File -Encoding ascii (Join-Path $RepoRoot "packaging/dist/SHA256SUMS.txt")
    Write-Host "Build complete! SHA256(OncoLabStudio.exe) = $Hash" -ForegroundColor Green
}
