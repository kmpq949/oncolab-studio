# Security Policy — OncoLab Studio

## Enterprise Local-First Security Architecture

OncoLab Studio is designed for pharmaceutical and biotechnology research workstations where proprietary assay data must remain local unless explicitly exported by the scientist:

1. **Localhost-Only Default Binding**: The FastAPI/Uvicorn backend binds strictly to `127.0.0.1` (default port `8765`). Do not bind to `0.0.0.0` without an institutionally approved reverse proxy and authentication gateway.
2. **Strict Origin & CORS Guard**: Requests carrying a non-localhost `Origin` header are rejected with `HTTP 403`. CORS allows only explicit `localhost`, `127.0.0.1`, and `[::1]` origins.
3. **Optional Local Session Token**: Setting `ONCOLAB_AUTH_TOKEN` enforces the `X-OncoLab-Token` header on all state-mutating (`POST`, `PUT`, `PATCH`, `DELETE`) API endpoints.
4. **Filesystem Path Containment**: All user-provided file paths pass through `validate_safe_path` (`backend/core/security.py`), which resolves symlinks and rejects traversal outside configured allowed roots with `HTTP 403`.
5. **No External Runtime Network Calls**: All JavaScript, CSS, fonts, icons, and plotting engines are bundled locally. No CDN calls, no telemetry, no analytics, and no automatic cloud uploads occur.
6. **AI Disabled by Default**: The optional AI integration layer is disabled by default (`ai_enabled: false`). No hard-coded API keys exist in the codebase, and no experimental data is transmitted externally unless an authorized administrator explicitly configures an enterprise-approved endpoint.
7. **Immutable Raw Data & Audit Trail**: Original imported files are stored read-only with SHA-256 checksums. Outlier exclusions require explicit user approval and are recorded in the analysis audit log.
8. **Dependency Hygiene & Licensing**:
   - Python dependencies are pinned via `pyproject.toml` and `uv.lock`; frontend dependencies are pinned via `frontend/package-lock.json`.
   - No public open-source license has been automatically assigned; software licensing and enterprise distribution remain under institutional control.

## Research Use Only Disclaimer

OncoLab Studio `v0.1.0 — Pharmacology Foundation` is designated **Research Use Only (RUO)**. It has **not** undergone GxP, GLP, GMP, FDA 21 CFR Part 11, or clinical diagnostic validation.

## Data Hygiene for Contributors

- Never commit proprietary assay data, compound identifiers/structures, API keys, credentials, or local SQLite/Parquet files to Git.
- All automated tests and examples must use deterministic synthetic datasets.
