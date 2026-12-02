# OncoLab Studio v0.1.0 — User Guide

> **Research Use Only (RUO)**: OncoLab Studio `v0.1.0 — Pharmacology Foundation` is an evaluation research release. It is not validated for GxP, GLP, GMP, FDA 21 CFR Part 11, or clinical diagnostic use.

## 1. Quick Start (5 Minutes)

1. **Launch OncoLab Studio**
   - **Windows**: Double-click `Start-OncoLabStudio.bat` (or run `scripts\install_windows.bat` on first setup).
   - **Linux / macOS**: Run `uv run python scripts/launch_local.py`.
   - Your local browser opens `http://127.0.0.1:8765`.
2. **Explore the Synthetic Oncology Study**
   - On the **Dashboard**, click **Load Synthetic Oncology Example**.
   - OncoLab Studio automatically creates a project, study, experiment, imports a 6-plate (3 biological replicates × 2 cell lines: `MDA-MB-231` vs `MCF-7`) CellTiter-Glo dataset and a 96-well experimental plate map, merges them, and executes a baseline 4PL viability + GI50/GR50 analysis.
3. **Run Your Own Experiment (9-Step Workflow)**
   1. **Projects & Experiments**: Create a Research Project and Experiment with standardized metadata (cell line, tissue origin, genotype, passage, assay type, endpoint, instrument, reagent lot).
   2. **Step 1 — Import Data**: Drag-and-drop CSV, TSV, Excel (`.xlsx`), Parquet, or raw 8×12/16×24 microplate matrices. Optionally upload a separate plate map and click **Merge Assay Data + Plate Map**.
   3. **Step 2 — Define Experiment**: Review and correct auto-detected column mappings; save reusable import templates for recurring assay formats.
   4. **Step 3 — Validate Data**: Inspect the validation report (duplicates, missing values, units, control counts, merge matches) and browse/search your dataset via the server-side DuckDB virtualized table.
   5. **Step 4 — Normalize**: Choose optional blank subtraction, one of 12 normalization modes, plate-specific normalization, and response direction. Raw measurements are retained unmodified; `<0%` and `>100%` values are never clipped.
   6. **Step 5 — Analyze**: Choose 3PL, 4PL, 5PL, or Auto (AICc-justified), optional top/bottom/Hill bounds, weighting, and robust loss (`linear`, `soft_l1`, `huber`, `cauchy`). Use Undo/Redo for parameter changes. Optionally run as an async background job with progress bar & cancellation.
   7. **Step 6 — Review Quality**: Inspect plate `Z'`, robust `Z'`, `SSMD`, `%CV`, `S/B`, edge-effect p-values, and row/column drift. Candidate outliers are listed for scientist review — check boxes and enter a reason to approve exclusions in a new versioned run.
   8. **Step 7 — Visualize**: Switch between Dose-Response Curves, GR Curves, Residual Plots, Waterfall Plot, Potency/Efficacy Heatmaps, Potency-vs-Efficacy Scatterplot, Selectivity Comparison, and Plate Heatmap. Customize palettes, error bars (SD/SEM), confidence bands, typography, and axis ranges.
   9. **Step 8 & 9 — Interpret & Export**: Review the Compound Ranking Table, biological-replicate breakdown, mathematical definitions, and export multi-sheet Excel workbooks, CSV, Parquet, JSON manifests, Methods Markdown, SVG/PDF/PNG/TIFF figures (150–600 DPI), or a Self-Contained Project ZIP Archive.

## 2. Scientific Conventions & Guardrails

- **Relative vs Absolute IC50**: Relative IC50 is the concentration at 50% of the fitted curve span `(Top + Bottom) / 2`. Absolute IC50 is the concentration crossing the absolute 50% benchmark (`50%` viability or `50%` inhibition) and is reported as `not_reached` for partial responders that plateau above 50% viability.
- **Out-of-Range Thresholds**: Any threshold outside `[C_min, C_max]` is reported explicitly as `< C_min` or `> C_max` rather than an unjustified extrapolated number.
- **GI50, TGI, LC50, Gmax, and GR50**: Computed **only** when valid background-corrected time-zero (`T0 > 0`) controls and net positive vehicle control growth (`N_veh > 1.05 × N_T0`) are present. Endpoint viability is never substituted.
- **Biological vs Technical Replicates**: Technical wells are never bootstrapped as independent biological replicates. Bootstrap CIs require ≥ 3 independent biological replicates/plates.
