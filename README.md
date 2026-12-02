# OncoLab Studio — AI-Assisted In Vitro Research Suite

> **Release**: `OncoLab Studio v0.4.0 — Pharmacology, Plate Design, Synergy, QC & Single-Cell Suite` (Research Evaluation Release)  
> **Designation**: **Research Use Only (RUO)**. Not validated for GxP, GLP, GMP, FDA 21 CFR Part 11, or clinical diagnostic use.  
> **Licensing**: No public open-source license has been automatically assigned; licensing and enterprise distribution remain under institutional control.

OncoLab Studio is a modular, local-first scientific research platform engineered for pharmaceutical and biotechnology bench scientists performing in vitro oncology research, drug discovery, assay development, high-content phenotyping, and quantitative pharmacology.

---

## Implemented in v0.4.0 (Phases 0 – 4)

### Phase 0 — Platform Foundation
- **Desktop-Style Scientific Web Shell**: React 18 + TypeScript + Vite + Tailwind CSS with Light & Dark modes, multi-tab analysis workspace, context-sensitive help, and visible Research Use Only designation.
- **Unified Scientific Project System**: SQLite WAL metadata store + compressed Parquet datasets + immutable read-only raw originals (SHA-256 checksummed) + audit trail + self-contained `.zip` project archive export & reopen.
- **Universal Data Import Engine**: CSV, TSV, Excel (`.xlsx`), Parquet, raw 8×12 / 16×24 microplate matrices, separate experimental plate map merging, interactive column mapping, validation reports without silent discarding, reusable templates, and server-side DuckDB/Polars paginated virtualized tables (designed for >1 GB datasets).
- **Asynchronous Job & Caching Framework**: Configurable ThreadPool worker execution with live progress reporting, cooperative cancellation, local result caching, and crash recovery.
- **Declarative Module Registry**: Cleanly distinguishes active Phases 1–4 modules from explicitly labeled **Planned** future modules (Phases 5–8).
- **Enterprise Local-First Security**: Binds strictly to `127.0.0.1`, rejects non-localhost `Origin` headers (`HTTP 403`), enforces symlink-safe path containment (`validate_safe_path`), supports optional `ONCOLAB_AUTH_TOKEN`, zero external CDN/telemetry, and AI strictly disabled by default.

### Phase 1 — Universal Pharmacology Analyzer
- **Data Preparation & Normalization**: Optional blank subtraction + 12 explicit normalization modes (`raw`, `percent_viability`, `percent_inhibition`, `pos_neg_control_viability`, `pos_neg_control_inhibition`, `fold_change`, `log2_transform`, `log10_transform`, `user_baseline`, `time_zero_ratio`, `nci60_percent_growth`, `gr_value`). Raw values are preserved; `<0%` and `>100%` values are never silently clipped.
- **Dose-Response Regression**: Multi-start 3PL, 4PL, and 5PL (asymmetric Richards with exact midpoint solving) with AICc/BIC model comparison, optional top/bottom/Hill bounds, weighting (`none`, `1/y`, `1/y²`, `1/sd²`), robust loss (`linear`, `soft_l1`, `huber`, `cauchy`), residual diagnostics (Shapiro-Wilk, Durbin-Watson, MAD-scaled standardized residuals), and biological-replicate-aware bootstrap CIs.
- **Pharmacological Metrics**: Relative & Absolute `IC50`/`EC50`, `IC20`, `IC90`, `pIC50`/`pEC50`, observed vs asymptotic `Emax`, `AUC`, Normalized & Common-Range `AUC`, plus strictly T0-gated NCI-60 (`GI50`, `TGI`, `LC50`, `Gmax`) and Hafner Growth-Rate (`GR50`, `GRmax`, `GRinf`, `GEC50`). Out-of-range thresholds report `< min_tested`, `> max_tested`, or `not_reached`.
- **Assay Quality Control**: Plate `Z'`, robust `Z'`, `SSMD`, `%CV`, `S/B`, control separation p-value, edge-effect detection, row/column spatial drift, replicate disagreement, and candidate outlier recommendations requiring explicit user approval and audit logging.
- **Interactive Plotly Visualization & Publication Export**: Dose-response overlays, GR curves, residuals, waterfall, potency & efficacy heatmaps, potency-vs-efficacy scatter, cell-line selectivity, and plate heatmaps with figure customization — plus multi-sheet Excel (`.xlsx`), CSV, Parquet, JSON manifest, Methods Markdown, SVG, PDF, PNG & TIFF (150–600 DPI).

### Phase 2 — Smart Plate Designer & Laboratory Calculator
- **Smart Plate Designer**: Interactive 6–1536 well visual plate layouts, horizontal/vertical serial dilution generator, control blocks, 6×6 drug combination checkerboard matrices, deterministic seeded treatment randomization, DMSO solvent safety checks & backfill equalization, cell seeding master mix calculator, Echo Acoustic / Tecan / Biomek CSV worklists, and 1-click Save Plate Map into any Project.
- **Laboratory Calculator**: 7 unit-aware bench calculators (Molarity & mass, C1V1/serial dilutions, cell seeding, 2-point & log-linear cell doubling time, master mix scaling, multiplex antibody dilution, and compound/DMSO dispensing).

### Phase 3 — Drug Combination & Synergy Analyzer + Longitudinal Assay QC
- **Drug Combination & Synergy Analyzer**: Verified mathematical implementations of **Bliss independence**, **Loewe additivity** (Brent root-finding + generalized partial-efficacy handling), **HSA**, and **ZIP** (Yadav et al., 2015), with 4-model comparison, Most Synergistic Area (MSA), Combination Sensitivity Score (CSS), replicate consistency, and diverging Plotly synergy heatmaps.
- **Cross-Plate Longitudinal Assay QC**: Shewhart control charts (`Z'`, robust `Z'`, `SSMD`, vehicle signal), Spearman drift trend tests, Kruskal-Wallis batch variability, and composite spatial artifact heatmaps across plates.

### Phase 4 — Single-Cell Phenotyping Studio
- **Single-Cell Phenotyping Studio**: Harmony, IN Carta, and CellProfiler schema auto-detection; interactive 2D gating evaluated over full datasets; PCA & Markov Diffusion Manifold (PHATE-operator) 2D embeddings; K-Means & GMM clustering with Silhouette and Shannon entropy heterogeneity; vehicle-calibrated 2N/4N cell-cycle classification (`Sub-G1`, `G1`, `S`, `G2/M`, `Polyploid`); and biological-replicate-aware subpopulation pharmacology.

---

## Quick Installation & Local Launch

### Windows x64 (No Administrator Privileges Required)
```bat
scripts\install_windows.bat
Start-OncoLabStudio.bat
```
Or PowerShell:
```powershell
.\scripts\install_windows.ps1
.\Start-OncoLabStudio.bat
```

### Linux / macOS
```bash
uv sync --frozen --python 3.12
npm --prefix frontend ci && npm --prefix frontend run build
uv run python scripts/launch_local.py
```

The application opens locally at `http://127.0.0.1:8765`. Click **Load Synthetic Oncology Example** on the Dashboard for a 1-click walkthrough of a 2-cell-line, 3-biological-replicate, 6-plate CellTiter-Glo study with `T0` controls.

---

## Verification Commands

```bash
uv run ruff check backend tests examples benchmarks scripts
uv run pytest -v
npm --prefix frontend run typecheck && npm --prefix frontend run lint && npm --prefix frontend run test && npm --prefix frontend run build
PYTHONPATH=. uv run python benchmarks/benchmark_pharmacology.py
```

---

## Documentation
- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture, workspace audit, storage & database schemas
- [ROADMAP.md](ROADMAP.md) — Phased development roadmap (Phases 0–9)
- [SECURITY.md](SECURITY.md) — Local-first enterprise security controls & RUO disclaimer
- [docs/USER_GUIDE.md](docs/USER_GUIDE.md) — Scientist workflow guide & pharmacological guardrails
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — Troubleshooting & FAQ
- [validation/acceptance_criteria.md](validation/acceptance_criteria.md) — Software verification vs real-data scientific validation criteria
- [validation/SCIENTIFIC_VALIDATION_REPORT.md](validation/SCIENTIFIC_VALIDATION_REPORT.md) — Measured verification results & limitations
- [packaging/PACKAGING_NOTES.md](packaging/PACKAGING_NOTES.md) — Source installation & Phase 9 standalone packaging roadmap
