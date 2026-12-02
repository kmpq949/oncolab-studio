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

## Phase 2 — Smart Plate Designer and Laboratory Calculator (`v0.2.0` — Implemented)
- Interactive 6–1536 well plate layout designer (`backend/modules/plate_designer/`) with serial dilutions, control placement, drug combination checkerboards, deterministic seeded randomization, DMSO safety checks & backfill equalization, cell seeding master mix, Echo Acoustic & Tecan/Biomek worklists, and 1-click plate-map handoff into Projects
- Scientifically verified 7-mode Laboratory Calculator (`backend/modules/lab_calculator/`): Molarity & mass, C1V1/serial dilutions, cell seeding, 2-point & log-linear cell doubling time, master mix scaling, multiplex antibody dilution, and compound/DMSO backfill dispensing

## Phase 3 — Assay QC and Drug Synergy (`v0.3.0` — Implemented)
- Cross-plate longitudinal Assay Quality Control (`backend/modules/assay_qc/`): Shewhart control charts (`Z'`, robust `Z'`, `SSMD`, vehicle drift), Spearman drift trend tests, Kruskal-Wallis batch variability, and composite spatial artifact heatmaps
- Drug Combination & Synergy Analyzer (`backend/modules/synergy/`): Verified Bliss independence, Loewe additivity (Brent root-finding + generalized partial-efficacy handling), HSA, and ZIP (Yadav et al. 2015) models, Most Synergistic Area (MSA), Combination Sensitivity Score (CSS), replicate consistency, and diverging Plotly synergy heatmaps

## Phase 4 — Single-Cell Phenotyping (`v0.4.0` — Implemented)
- High-dimensional Single-Cell Phenotyping Studio (`backend/modules/single_cell/`): Harmony / IN Carta / CellProfiler schema auto-detection, interactive 2D gating over full datasets, PCA & Markov Diffusion Manifold (PHATE-operator) embeddings, K-Means/GMM clustering with Silhouette & Shannon entropy heterogeneity, vehicle-calibrated 2N/4N cell-cycle classification, and biological-replicate-aware subpopulation pharmacology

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
