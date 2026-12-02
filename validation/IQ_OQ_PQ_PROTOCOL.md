# OncoLab Studio v1.0.0 — Institutional IQ / OQ / PQ Qualification Protocol Template

> **Designation**: **Research Use Only (RUO)**. This protocol provides a structured institutional qualification template for biotechnology and pharmaceutical research IT / Quality teams evaluating OncoLab Studio. Executing this protocol does not constitute FDA 21 CFR Part 11 or clinical diagnostic certification without institutional QA sign-off and real-data performance qualification.

---

## 1. Installation Qualification (IQ)

| ID | Verification Step | Command / Evidence | Acceptance Criterion |
|---|---|---|---|
| `IQ-01` | Python runtime & locked environment | `uv sync --frozen --python 3.12` | Matches `uv.lock` / `packaging/requirements-locked.txt` with zero drift |
| `IQ-02` | Frontend zero-CDN production bundle | `npm --prefix frontend ci && npm --prefix frontend run build` | `frontend/dist/` builds cleanly with zero external runtime CDN URLs |
| `IQ-03` | CycloneDX 1.5 SBOM inventory | `uv run python packaging/generate_sbom.py` | Valid `packaging/sbom-cyclonedx.json` emitted with all runtime packages |
| `IQ-04` | Local-first network security defaults | `GET http://127.0.0.1:8765/api/health` | Binds `127.0.0.1`, `research_use_only: true`, `ai_enabled: false`, `telemetry_enabled: false` |
| `IQ-05` | Storage isolation & permissions | Inspect `ONCOLAB_DATA_DIR` | SQLite WAL + Parquet + immutable `raw/` vault created under user-writable directory (no Admin required) |

---

## 2. Operational Qualification (OQ)

| ID | Verification Step | Command / Evidence | Acceptance Criterion |
|---|---|---|---|
| `OQ-01` | Static code quality & type safety | `uv run ruff check backend tests examples benchmarks scripts` + `npm --prefix frontend run typecheck && lint` | Zero lint or TypeScript errors |
| `OQ-02` | Enterprise security boundary tests | `uv run pytest -v tests/security/` | Non-localhost `Origin` → `403`, path traversal → `403`, optional `ONCOLAB_AUTH_TOKEN`, AI disabled by default, RUO immutable |
| `OQ-03` | Analytical & synthetic scientific verification (`SV-01`–`SV-36`) | `uv run pytest -v tests/scientific/ tests/unit/` | 100% pass across all 19 scientific modules |
| `OQ-04` | Reference mathematical cross-validation | `PYTHONPATH=. uv run python validation/run_cross_validation_reference.py` | All closed-form reference checks pass within tolerance (`|Δlog10(IC50)| <= 0.02`, exact power/Loewe/Bliss recovery) |
| `OQ-05` | End-to-end reproducibility & archive round-trip | `uv run pytest -v tests/integration/ tests/end_to_end/` | Bit-identical run reproduction (`<1e-9`), ZIP archive reopen, and headless Chromium E2E with 0 console/page errors |

---

## 3. Performance Qualification (PQ — Institutional Real-Data Sign-Off Required)

Institutions adopting OncoLab Studio for internal discovery programs should execute PQ on ≥25 real institutional datasets:
1. **Pharmacology Cross-Validation**: Compare 4PL/5PL `pIC50` and `Hill` against GraphPad Prism v10+ (`|ΔpIC50| <= 0.05` across active curves) and `GR50`/`GRmax` against Hafner `GRmetrics`.
2. **Synergy Cross-Validation**: Compare Bliss, Loewe, HSA, and ZIP mean scores against `SynergyFinder` on real oncology combination matrices.
3. **Imaging & Cytometry PQ**: Validate 3D organoid segmentation, 5D OME-TIFF microscopy foci/ADC assays, EVOS M7000 ELISpot wells, FCS 3.0/3.1 flow cytometry gating, and Western blot `DC50` curves against institutional gold-standard instruments and manual scientist review.
4. **Workstation Scale PQ**: Run `PYTHONPATH=. uv run python benchmarks/benchmark_pharmacology.py` on target Windows x64 workstations to confirm memory RSS and pagination latency meet internal SLA.
