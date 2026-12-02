# OncoLab Studio v1.0.0 — User Guide

> **Research Use Only (RUO)**: OncoLab Studio `v1.0.0 — Enterprise In Vitro Oncology Research Suite (Phases 0–9)` is an evaluation research release. It is not validated for GxP, GLP, GMP, FDA 21 CFR Part 11, or clinical diagnostic use.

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

---

## 3. Phase 2 — Smart Plate Designer & Laboratory Calculator

- **Smart Plate Designer**:
  - Choose `6`, `12`, `24`, `48`, `96`, `384`, or `1536` well format.
  - Place standard controls (`Blank`, `Day-0 T0`, `DMSO Vehicle`, `Positive Staurosporine`), build horizontal/vertical serial dilutions, place 6×6 drug combination checkerboards, or deterministically randomize treatments (`seed=42`) while locking controls.
  - Inspect live **DMSO Solvent Safety Alerts** (flags any well exceeding `max_dmso_pct`, default `0.5%`), cell seeding master mix volumes with overage %, and export **Plate Map CSV**, **Echo Acoustic Picklist CSV** (2.5 nL quantization + DMSO backfill), or **Tecan / Biomek Worklist CSV**.
  - Click **Save Plate Map to Project** to immediately hand off your designed layout into Universal Pharmacology Analyzer or Drug Synergy Analyzer.
- **Laboratory Calculator**:
  - 7 bench calculators with explicit formulas: Molarity & Mass (`m = C · V · MW`), Serial Dilutions (`C1V1 = C2V2`), Cell Seeding, Cell Doubling Time (2-point exact & multi-point log-linear OLS regression with live Plotly growth plot), Master Mix scaling, Multiplex Antibody Dilution, and Compound/DMSO Backfill.

## 4. Phase 3 — Drug Combination Synergy & Cross-Plate Longitudinal Assay QC

- **Drug Combination & Synergy Analyzer**:
  - Click **Load Synthetic Synergy Study** (or select any combination dataset) to model **Bliss Independence**, **Loewe Additivity** (Brent root-finding + generalized partial-efficacy boundary handling), **HSA**, and **ZIP** (Yadav et al., 2015) side by side.
  - Inspect Mean `δ` (95% CI, p-value), Most Synergistic Area (`MSA`), Combination Sensitivity Score (`CSS`), inter-replicate Pearson `r`, Observed Inhibition Heatmap, and diverging Synergy Landscape Heatmaps.
- **Assay Quality Control (Longitudinal)**:
  - Select any multi-plate dataset to render Shewhart `Z'` / robust `Z'` control charts, Spearman vehicle drift detection, Kruskal-Wallis batch variability, and the **Composite Spatial Artifact Heatmap** (mean plate Z-score across all plates).

## 5. Phase 4 — Single-Cell Phenotyping Studio

- Supports **Revvity Harmony**, **Molecular Devices IN Carta**, **CellProfiler**, and generic single-cell CSV/Parquet tables.
- Click **Load Synthetic HCI Study (5,280 Cells)** to inspect **PCA** or **Markov Diffusion Manifold (PHATE-operator)** embeddings, K-Means/GMM clustering (Silhouette + Shannon entropy), **vehicle-calibrated 2N/4N cell-cycle classification** (`Sub-G1`, `G1`, `S`, `G2/M`, `Polyploid`), stacked dose-shift bars, and **biological-replicate-aware subpopulation pharmacology** (strictly aggregating to well/replicate level before 4PL fitting).

## 6. Phase 5 — Organoid Intelligence

- Click **Run Synthetic PDO-CRC Study** or upload a calibrated 2D/3D `.tif`/`.png` organoid image.
- Quantifies watershed-segmented organoid count, calibrated equivalent diameter (µm), spherical/voxel volume (µm³), lumen-positive percentage, live/dead viability, rim-vs-core biomarker penetration ratio, fragmentation index, 4PL organoid pharmacology, and paired **CellTiter-Glo 3D** Pearson/Spearman correlation with calibrated `100 µm` scale-bar overlays.

## 7. Phase 6 — Microscopy Image Analysis & ELISpot Analyzer

- **Microscopy Image Analysis**:
  - Click **Run Synthetic 5D Z-Stack** or upload a TIFF / OME-TIFF file (`defusedxml` parses `PhysicalSizeX/Z` and `LensNA` safely).
  - Toggle white top-hat background correction, Z-projection (`max`, `mean`, `middle`), and physics-calibrated **Richardson-Lucy deconvolution**. Fluorescence intensities and Pearson/Manders colocalization are strictly extracted from unmodified raw pixel arrays.
  - Review per-cell γH2AX DNA damage foci and cytoplasmic-vs-membrane ADC internalization ratios, and click **Exclude Cell** to create an audited manual exclusion record.
- **ELISpot Analyzer (SpotSight EVOS M7000 Compatible)**:
  - Click **Run 24-Well PBMC IFN-γ Plate** or upload individual well images (auto-parses EVOS M7000 filenames such as `Plate01_A01f00d0.TIF` and `r02c08`).
  - Select chromogenic stain preset (`BCIP/NBT`, `AEC`, `TMB`, `Grayscale`), inspect circular membrane ROI overlays, fiber rejection counts, donor-matched `Net SFU / 10^6 cells`, Stimulation Index (SI), and plate `Z'`.

## 8. Phase 7 — Scientific Intelligence (AI Assistant, MOA Explorer & Troubleshooter)

- **AI Research Assistant & Experimental Plan Structurer**: External AI is strictly **disabled by default** (zero data leaves your workstation). Generate 4-tier grounded run summaries clearly separating (1) Observed Experimental Evidence, (2) Computationally Derived Results, (3) AI-Generated Interpretations, and (4) Hypotheses Requiring Experimental Confirmation, or structure new in vitro assay objectives into reproducible plate/replicate/QC plans.
- **MOA Explorer**: Aggregates saved Pharmacology, Synergy, Single-Cell, Organoid, and Microscopy runs into a cross-assay phenotypic signature table and Z-score heatmap.
- **Experimental Troubleshooter**: Runs deterministic rules to surface plate `Z'` failures, high vehicle `%CV`, edge effects, longitudinal drift, missing `T0` controls, steep Hill slopes (`> 3.5`), high-concentration hook rebound, and ELISpot TNTC confluence.

## 9. Phase 8 — Scientific Figure Studio & ELN Report Builder

- **Scientific Figure Studio**: Compose `1×1`, `1×2`, `2×2`, or `2×3` multi-panel figures with bold **A/B/C/D** labels and colorblind-safe palettes (`OncoLab Teal`, `Okabe-Ito`, `Nature Muted`) directly from saved workspace runs, and export editable **SVG**, **PDF**, **PNG**, or **TIFF** (150–600 DPI).
- **Report Builder**: Combine project metadata, scientist-reviewed biological narrative, quantitative summary tables, embedded composite figures, methods, RUO disclaimers, and SHA-256 audit trails into downloadable **`.docx`**, **`.pdf`**, **`.html`**, **`.xlsx`**, or **`.md`** ELN packages.

## 10. Phase 9 — Experimental Planner, Antibody Panel, Time-Course, Flow Cytometry & Western Blot

- **Experimental Planner**: Compute exact required independent biological replicates (`n` per group) for Two-Sample t-test, Paired t-test, One-Way ANOVA, or Two-Proportion designs, inspect the interactive power curve, and generate QC-gated bench protocol timelines.
- **Antibody Panel Designer**: Configure multiplex IF or flow cytometry markers, inspect simulated emission curves and pairwise spectral spillover heatmaps, and resolve channel collisions, missing laser lines, brightness-pairing mismatches, and indirect secondary host-species conflicts before ordering reagents.
- **Time-Course Analyzer**: Run the 96-hour Incucyte kinetic study or import a kinetic CSV to extract vehicle doubling time (`Td`), Verhulst logistic growth parameters, kinetic AUC, and time-resolved `GR(t)` separating cytotoxic vs cytostatic drugs.
- **Flow Cytometry Analyzer**: Upload standard binary **`.fcs`** (FCS 2.0/3.0/3.1) files or run the 6-dose Annexin V / PI apoptosis study with `$SPILLOVER` matrix compensation, biexponential `arcsinh` scatter gating, MFI statistics, and 4PL apoptosis `EC50`.
- **Western Blot Analyzer**: Upload a chemiluminescent blot `.tif`/`.png` or run the PROTAC degradation study to quantify lane/band IOD with flanking local background subtraction, saturation auditing, β-Actin normalization, and 4PL **`DC50`** / **`Dmax`**.



