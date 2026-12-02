# Changelog

## [0.8.0] — Full Research Suite (Phases 5–8, Research Evaluation Release)

### Added — Phase 5 (Organoid Intelligence)
- 2D/3D watershed organoid segmentation (`backend/modules/organoid/`, `OrganoidView.tsx`) with calibrated diameter (µm), spherical/voxel volume (µm³), lumen detection, live/dead viability, rim-vs-core penetration ratio, fragmentation index, 4PL pharmacology, CTG-3D Pearson/Spearman correlation, and TIFF/PNG upload

### Added — Phase 6 (Microscopy Image Analysis & ELISpot Analyzer)
- Canonical 5D `(T, C, Z, Y, X)` Microscopy Image Analysis (`backend/modules/microscopy/`, `MicroscopyView.tsx`) with safe `defusedxml` OME-TIFF metadata parsing, white top-hat background correction, physics-calibrated Richardson-Lucy deconvolution, watershed nuclear segmentation, LoG γH2AX DNA damage foci, unmodified raw-pixel Pearson/Manders colocalization, ADC internalization ratio, and audited manual cell exclusions
- SpotSight EVOS M7000-compatible ELISpot Analyzer (`backend/modules/elispot/`, `ELISpotView.tsx`) with filename-to-well parsing, circular membrane ROI detection, Beer-Lambert OD presets (`BCIP_NBT`, `AEC`, `TMB`, `Grayscale`), watershed spot splitting, circularity dust-fiber rejection, audited manual `+Add`/`−Remove` spot overrides, donor-matched `Net SFU/10^6`, Stimulation Index, and plate `Z'`

### Added — Phase 7 (Scientific Intelligence)
- Enterprise-ready AI Research Assistant & Experimental Plan Structurer (`backend/modules/intelligence/`, `IntelligenceView.tsx`) strictly disabled by default with deterministic 4-tier evidence separation (`Observed`, `Derived`, `AI Interpretation`, `Hypotheses`) and optional guarded enterprise LLM gateway support
- Cross-assay Mechanism of Action (MOA) Explorer aggregating saved runs into phenotypic signatures and interactive Z-score heatmaps
- Rule-based Experimental Troubleshooter diagnosing `Z'` failures, high vehicle `%CV`, edge effects, longitudinal drift, missing `T0` baselines, steep Hill slopes, high-dose hook rebound, and ELISpot TNTC confluence

### Added — Phase 8 (Scientific Figure Studio & Report Builder)
- Multi-panel Scientific Figure Studio (`backend/modules/figure_studio/`, `FigureStudioView.tsx`) supporting `1×1`, `1×2`, `2×2`, `2×3` layouts, bold A/B/C/D labels, colorblind-safe palettes, calibrated microscopy overlays, and editable SVG/PDF/PNG/TIFF export (150–600 DPI)
- ELN-Compatible Report Builder (`backend/modules/report_builder/`, `ReportBuilderView.tsx`) exporting self-contained HTML, Microsoft Word (`.docx` via `python-docx`), multi-page PDF, Excel (`.xlsx`), and Markdown (`.md`) with RUO banners, embedded composite figures, methods, and SHA-256 audit trails

## [0.4.0] — Phases 2, 3 & 4 Suite (Research Evaluation Release)

### Added — Phase 2 (Smart Plate Designer & Laboratory Calculator)
- Interactive 6–1536 well Smart Plate Designer (`backend/modules/plate_designer/`, `PlateDesignerView.tsx`) with serial dilution builder, control block placement, 6×6 drug combination matrix generator, deterministic seeded randomization, DMSO limit alerting & backfill calculation, cell seeding volume planner, Echo Acoustic / Tecan / Biomek CSV worklists, and 1-click Save Plate Map to Project
- 7-tool Laboratory Calculator (`backend/modules/lab_calculator/`, `LabCalculatorView.tsx`): Molarity, Serial Dilutions, Cell Seeding, 2-point & log-linear Doubling Time, Master Mix, Multiplex Antibody Dilution, and Compound/DMSO Backfill

### Added — Phase 3 (Drug Combination & Synergy + Cross-Plate Longitudinal Assay QC)
- Drug Combination & Synergy Analyzer (`backend/modules/synergy/`, `SynergyView.tsx`) implementing verified Bliss independence, Loewe additivity (Brent root-finding), HSA, and ZIP (Yadav et al. 2015) models, MSA, CSS, replicate consistency, diverging Plotly synergy heatmaps, and synthetic 3-pair benchmark study
- Cross-Plate Longitudinal Assay QC (`backend/modules/assay_qc/`, `AssayQCView.tsx`) with Shewhart control charts, Spearman drift tests, Kruskal-Wallis batch variability, and composite spatial artifact heatmaps

### Added — Phase 4 (Single-Cell Phenotyping Studio)
- Single-Cell Phenotyping Studio (`backend/modules/single_cell/`, `SingleCellView.tsx`) supporting Harmony/IN Carta/CellProfiler schema detection, full-dataset 2D gating, PCA & Diffusion Manifold (PHATE-operator) embeddings, K-Means/GMM clustering, vehicle-calibrated 2N/4N cell-cycle classification, and biological-replicate-aware subpopulation pharmacology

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
