# OncoLab Studio — Development Roadmap

OncoLab Studio is developed sequentially to guarantee scientific accuracy, reproducibility, and enterprise readiness at every release. Unimplemented future modules are explicitly labeled **Planned** throughout the application UI and module registry.

## Phase 0 — Platform Foundation (`v0.1.0` — Implemented)
- Repository architecture, documentation (`ARCHITECTURE.md`, `ROADMAP.md`, `SECURITY.md`), and formal JSON schemas (`shared/schemas/`)
- Clean scientific desktop-style web application shell (Light/Dark modes, multi-tab workspace, Research Use Only designation)
- Unified SQLite metadata store + Parquet columnar storage + immutable raw file vault
- Standardized experimental metadata hierarchy (Project → Study → Experiment → Model/Batch/Plate/Well → Analysis Run)
- Universal Data Import Engine (CSV, TSV, Excel, Parquet, raw microplate matrices, plate map merging, interactive column mapping, validation reports, reusable templates, Polars/DuckDB lazy pagination)
- Asynchronous background job manager with progress tracking, cancellation, caching, and interrupted-job recovery
- Declarative Module Registry (`implemented` vs `planned`)
- Local-first security middleware, settings, logging, and automated platform tests

## Phase 1 — Universal Pharmacology Analyzer (`v0.1.0` — Implemented)
- Background subtraction and 12 explicit normalization modes (raw & normalized retained; no silent clipping)
- Multi-start 3PL, 4PL, and 5PL (asymmetric Richards) nonlinear regression with AICc/BIC model comparison, weighting, and robust loss options
- Complete pharmacological metric suite: Relative & Absolute `IC50`/`EC50`, `IC20`, `IC90`, `pIC50`/`pEC50`, `GI50`, `TGI`, `LC50`, `Gmax`, `Emax` (observed vs asymptotic), `GR50`, `GRmax`, `GRinf`, `GEC50`, `AUC`, Normalized `AUC`, `Hill slope`, `Top`, `Bottom`, with strict out-of-range reporting and biological-replicate-aware statistics
- Assay QC suite: `Z'`, robust `Z'`, `SSMD`, `%CV`, `S/B`, control separation, edge-effect detection, row/column spatial drift, replicate disagreement, and user-approved outlier audit trails
- Interactive Plotly visualization suite (dose-response curves, overlays, confidence bands, residuals, waterfall, heatmaps, scatterplots, selectivity plots, plate heatmaps) with publication figure customization
- Multi-sheet Excel, CSV, Parquet, JSON manifest, SVG, PDF, high-DPI PNG/TIFF, Methods summary, and self-contained project ZIP exports
- Synthetic ground-truth validation suite, benchmarks, Windows install/launch scripts, and E2E browser workflow tests

## Phase 2 — Smart Plate Designer & Laboratory Calculator (`Planned`)
- Interactive 6–1536-well plate layout designer with serial dilutions, randomization, control placement, and combination matrices
- Solvent/DMSO checks, master mix & cell seeding calculators, liquid-handling export adapters (Echo, Biomek, Mantis, Tecan)
- Direct handoff of designed plate maps into Universal Pharmacology Analyzer imports

## Phase 3 — Assay Quality Control & Drug Combination / Synergy (`Planned`)
- Cross-plate longitudinal QC dashboards, batch drift tracking, and historical assay benchmarking
- Validated Bliss independence, Loewe additivity, HSA, and ZIP combination synergy engines with replicate consistency diagnostics

## Phase 4 — Single-Cell Phenotyping Studio (`Planned`)
- High-content single-cell ingestion (Harmony, IN Carta, CellProfiler) engineered for >1 GB datasets and millions of cells
- Interactive gating, PCA, UMAP, PHATE, clustering, cell-cycle classification, and biological-replicate-aware subpopulation pharmacology

## Phase 5 — Organoid Intelligence (`Planned`)
- 2D/3D organoid segmentation, diameter/volume/lumen morphology, live/dead and fragmentation tracking, and CTG 3D correlation

## Phase 6 — Microscopy Image Analysis & ELISpot Integration (`Planned`)
- Napari-inspired chunked/tiled Zarr microscopy viewer & analysis pipeline (deconvolution, segmentation, puncta, DNA damage foci, ADC internalization, optional GPU)
- Integration adapter for validated ELISpot analyzer workflows

## Phase 7 — Scientific Intelligence (`Planned`)
- Authorized enterprise AI provider integration (Azure OpenAI, approved internal endpoints, local LLMs) — disabled by default
- Structured interpretation grounded strictly in computed outputs, experimental troubleshooting, MOA explorer, and draft method/result narratives

## Phase 8 — Scientific Figure Studio & Report Builder (`Planned`)
- Multi-panel publication figure composer with calibrated microscopy scale bars and editable SVG export
- ELN-compatible Word, PDF, HTML, and Excel scientific report builder

## Phase 9 — Enterprise Release & Formal Validation (`Planned`)
- Standalone Windows x64 signed installer (`PyInstaller` / `Briefcase` / `MSIX`), Domino Data Lab & container deployment templates
- Formal cross-validation against GraphPad Prism and real bench oncology datasets, SBOM automation, penetration testing, and institutional IQ/OQ/PQ documentation
