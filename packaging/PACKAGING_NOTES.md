# Packaging & Enterprise Deployment Guide — OncoLab Studio v1.0.0

## 1. Local Source Installation (Windows / Linux / macOS — No Admin Required)

OncoLab Studio `v1.0.0` ships with pinned dependency lockfiles (`uv.lock`, `packaging/requirements-locked.txt`, `frontend/package-lock.json`) and zero-admin Windows launchers (`scripts/install_windows.bat`, `scripts/install_windows.ps1`, `Start-OncoLabStudio.bat`).

## 2. Standalone Windows x64 Bundle (`PyInstaller`)

Included in `packaging/`:
- `packaging/oncolab_studio.spec` — PyInstaller specification bundling FastAPI, all 19 scientific modules, `frontend/dist`, `examples/`, and `shared/`.
- `packaging/build_windows_standalone.ps1` — Reproducible PowerShell build pipeline (frontend SPA build → locked env + CycloneDX SBOM → automated tests → PyInstaller bundle → SHA-256 manifest).

> **Note**: Compiling native Windows x64 wheels (`scipy`, `polars`, `duckdb`, `pyarrow`, `scikit-image`) must execute on a Windows x64 build host; corporate Authenticode code signing requires an institutional EV/OV certificate for SmartScreen / AppLocker approval.

## 3. Hardened Enterprise Container & Domino Data Lab Deployment

- **Container (`packaging/Dockerfile` & `packaging/docker-compose.yml`)**: Multi-stage Node 22 + Python 3.12 non-root (`uid 10001`) image with read-only app filesystem, localhost-only port binding (`127.0.0.1:8765`), and persistent `/data` volume.
- **Domino Data Lab (`packaging/domino/app.sh`)**: Launches `uvicorn` behind Domino's authenticated reverse proxy on port `8888`, preserving `ONCOLAB_DATA_DIR`, RUO banners, zero telemetry, and AI-disabled-by-default defaults.

## 4. Software Bill of Materials (CycloneDX 1.5 SBOM)

Run `PYTHONPATH=. uv run python packaging/generate_sbom.py` to regenerate `packaging/sbom-cyclonedx.json` covering all pinned Python and npm runtime components.
