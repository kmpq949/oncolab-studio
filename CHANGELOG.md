# Changelog

## [0.1.0] — Pharmacology Foundation (Research Evaluation Release)

### Added — Phase 0 (Platform Foundation)
- Modular local-first FastAPI backend + React/TypeScript/Vite/Tailwind/Plotly/TanStack Table frontend
- SQLite metadata database + Parquet columnar dataset storage + immutable raw file vault with SHA-256 verification
- Unified project hierarchy (Project → Study → Experiment → Dataset → Analysis Run + Audit Trail)
- Universal Data Import Engine supporting CSV, TSV, Excel, Parquet, raw microplate matrices, plate map merging, auto-detection, interactive column mapping, validation reports, reusable templates, and Polars/DuckDB lazy pagination
- Asynchronous background job execution framework with progress reporting, cancellation, caching, and interrupted-job recovery
- Declarative Module Registry distinguishing `implemented` (`universal_pharmacology`) from `planned` modules
- Enterprise security middleware (`127.0.0.1` default bind, localhost Origin guard, path traversal containment, optional session token, zero runtime CDN/telemetry, AI disabled by default)
- Light & Dark scientific themes, multi-tab workspace, and visible Research Use Only designation

### Added — Phase 1 (Universal Pharmacology Analyzer)
- Background subtraction and 12 explicit normalization methods with raw & normalized preservation and no silent clipping
- Multi-start 3PL, 4PL, and 5PL (asymmetric Richards) nonlinear regression with AICc/BIC model comparison, weighting, robust loss, and residual diagnostics
- Full pharmacological metric suite: Relative/Absolute `IC50`/`EC50`, `IC20`, `IC90`, `pIC50`/`pEC50`, `GI50`, `TGI`, `LC50`, `Gmax`, `Emax` (observed & asymptotic), `GR50`, `GRmax`, `GRinf`, `GEC50`, `AUC`, Normalized `AUC`, Hill slope, Top/Bottom, biological-replicate-aware CIs, and strict out-of-range reporting
- Assay QC diagnostics: `Z'`, robust `Z'`, `SSMD`, `%CV`, `S/B`, control separation, edge-effect testing, row/column spatial drift, replicate disagreement, and explicit user-approved outlier audit trail
- Interactive Plotly visualization suite with publication customization (dose-response curves, overlays, confidence bands, residuals, waterfall, heatmaps, scatterplots, selectivity comparison, plate heatmaps)
- Multi-sheet Excel, CSV, Parquet, JSON manifest, SVG, PDF, configurable-DPI PNG/TIFF, Methods summary, and self-contained project ZIP export/reopen
- Synthetic oncology example dataset, automated test suites, benchmark runner, Windows install/launch scripts, and scientific validation report
