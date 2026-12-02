# Packaging & Enterprise Deployment Requirements — OncoLab Studio v0.1.0

## Current Release (v0.1.0 — Source-Based Installation)

OncoLab Studio `v0.1.0 — Pharmacology Foundation` ships as a verified source-based local installation with pinned lock files (`uv.lock` and `frontend/package-lock.json`) and zero-admin Windows scripts (`scripts/install_windows.bat`, `scripts/install_windows.ps1`, `Start-OncoLabStudio.bat`).

## Remaining Requirements for Standalone Windows x64 Executable (Phase 9)

Packaging into a single signed Windows executable (`OncoLabStudio-Setup-x64.exe` / MSIX) is deferred to Phase 9 and requires:

1. **Windows x64 Build Runner**: Building `PyInstaller` / `Inno Setup` bundles natively on Windows x64 (cross-compiling native wheels for `scipy`, `polars`, `duckdb`, and `pyarrow` from Linux is unsupported).
2. **Code Signing Certificate**: Institutional EV/OV Authenticode signing certificate so Windows Defender SmartScreen and corporate AppLocker/WDAC allow execution without admin overrides.
3. **SBOM & Vulnerability Gate**: Automated CycloneDX SBOM generation (`cyclonedx-py`, `cyclonedx-npm`) plus `pip-audit` and `npm audit` CI verification on every release tag.
4. **Enterprise Deployment Templates**:
   - **Domino Data Lab**: `app.sh` binding `uvicorn` behind Domino's authenticated reverse proxy (`--port 8888`, respecting `ONCOLAB_DATA_DIR`).
   - **Approved Container**: Multi-stage non-root Dockerfile with pinned base images for internal intranet deployment behind corporate SSO.
