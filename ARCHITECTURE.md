# OncoLab Studio — System Architecture (`v0.1.0 — Pharmacology Foundation`)

> **Designation**: Research Use Only (RUO). Not validated for GxP, GLP, GMP, FDA 21 CFR Part 11, or clinical diagnostic use.

## 1. Workspace Audit & Reusable Component Decisions

Prior to implementation, existing repositories in the workspace were audited for scientifically reusable components:

1. **`Collaborative-apps-depot/hci-single-cell-profiler/src/hci_profiler/core/units.py`**
   - **Reusable concepts**: Molar concentration conversion (`M` through `fM`), inline value+unit parsing (e.g., `"10 uM"`), `pIC50/pEC50 = -log10(Molar)`, and control-type label normalization.
   - **Gaps addressed in OncoLab Studio**: Extended plate coordinates from 384-well maximum to full 6/12/24/48/96/384/1536-well plates (`AA01`–`AF48`) and added non-molar unit handling (`mg/mL`, `ug/mL`, `ng/mL`, `%`) so non-molar assays never fabricate molar `pIC50` values.
2. **`Collaborative-apps-depot/hci-single-cell-profiler/src/hci_profiler/core/pharmacology.py`**
   - **Reusable concepts**: Overflow-safe log10-space Trust Region Reflective 4PL fitting, explicit distinction between relative midpoint potency and absolute response crossing, separation of zero-dose vehicle controls from log-concentration fits, biological-unit-aware bootstrapping, and strict gating of `GI50`/`GR50` on valid `T0` and vehicle growth.
   - **Scientific gaps & bugs fixed in OncoLab Studio**:
     - Added 3PL (fixed Hill = 1) and 5PL (asymmetric Richards with exact midpoint solving) plus AICc/BIC model comparison.
     - Added multi-start optimization, configurable weighting (`none`, `1/y`, `1/y^2`, `1/sd^2`), and robust regression loss (`linear`, `soft_l1`, `huber`, `cauchy`).
     - Added blank/background subtraction, 12 explicit normalization modes (never silently clipping `< 0%` or `> 100%`), and plate-specific normalization with explicit fallback warnings.
     - Added `IC20`, `IC90`, `Gmax` (observed growth inhibition at highest tested concentration), `Emax` (observed vs asymptotic clearly distinguished), `GRmax`, `GRinf`, `GEC50`, `TGI`, `LC50`, residual diagnostics, and strict out-of-range reporting (`< min_tested`, `> max_tested`, `not_reached`) for every threshold metric.
     - Removed `cell_count`-only restriction on `GI50`/`GR50` so CellTiter-Glo luminescence, fluorescence, and confluence assays with valid background-subtracted `T0` and positive control growth are supported.
     - Added full plate/experiment QC (`Z'`, robust `Z'`, `SSMD`, `%CV`, `S/B`, control separation, edge-effect testing, row/column drift detection, replicate disagreement, and candidate outlier recommendations requiring explicit user approval).
3. **`bioimage-studio` security & launcher conventions**
   - Adopted strict `127.0.0.1` localhost binding, non-localhost `Origin` rejection (`HTTP 403`), symlink-resolving `validate_safe_path`, optional local session token (`ONCOLAB_AUTH_TOKEN`), and zero-admin Windows `.bat` scripts.

---

## 2. High-Level System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript + Vite\nTailwind CSS · Plotly.js · TanStack Table"]
    API["FastAPI Local Server\n127.0.0.1:8765 · Origin/CORS Guard"]
    PROJ["Unified Project & Metadata\nSQLite (WAL) + Audit Trail"]
    IMPORT["Universal Data Import Engine\nPolars Lazy + DuckDB + Parquet"]
    JOBS["Async Job Manager\nThreadPool · Progress · Cancel · Cache"]
    REG["Module Registry\nPharmacology (Active) · Phases 2–8 (Planned)"]
    PHARM["Module 1: Universal Pharmacology\nNorm · 3PL/4PL/5PL · Metrics · QC · Export"]
    AI["Optional AI Layer\nDisabled by Default · Provider-Independent"]
    STORE["Local / Enterprise Storage\nSQLite Metadata + Parquet + Immutable Raw"]

    UI <--> API
    API --> PROJ
    API --> IMPORT
    API --> JOBS
    API --> REG
    API --> AI
    JOBS --> PHARM
    PROJ --> STORE
    IMPORT --> STORE
    PHARM --> STORE
```

---

## 3. Local-First Storage Strategy

Large tabular or imaging datasets are **never** stored inside SQLite.

```
<ONCOLAB_DATA_DIR>/
├── settings.json                      # Local workstation settings (no hard-coded secrets)
├── oncolab.sqlite3                    # Metadata, hierarchy, templates, run manifests, audit trail
├── logs/
│   └── oncolab.log                    # Rotating application logs
└── projects/
    └── <project_id>/
        ├── raw/                       # Immutable original imported files (SHA-256 verified)
        ├── datasets/                  # Columnar Parquet files for lazy/chunked queries (>1 GB ready)
        ├── runs/
        │   └── <analysis_run_id>/
        │       ├── results.json       # Complete versioned analysis payload
        │       └── exports/           # Generated Excel, CSV, Parquet, SVG, PDF, PNG, TIFF
        └── archives/                  # Self-contained project export ZIP bundles
```

---

## 4. Database Schema (SQLite Metadata Store)

| Table | Purpose | Key Columns |
|---|---|---|
| `projects` | Top-level research projects | `id`, `code`, `name`, `description`, `lead_scientist`, `metadata_json`, `created_at`, `updated_at` |
| `studies` | Study groupings under a project | `id`, `project_id`, `code`, `name`, `description`, `created_at` |
| `experiments` | Standardized experimental metadata | `id`, `project_id`, `study_id`, `code`, `name`, `experiment_date`, `scientist`, `cell_line`, `tissue_origin`, `genotype`, `passage_number`, `assay_type`, `endpoint`, `instrument`, `reagent_lot`, `notes`, `custom_metadata_json` |
| `datasets` | Imported raw & merged Parquet references | `id`, `project_id`, `experiment_id`, `name`, `dataset_type`, `original_filename`, `raw_file_path`, `parquet_path`, `sha256_checksum`, `row_count`, `col_count`, `columns_json`, `mapping_json`, `validation_report_json` |
| `import_templates` | Reusable column-mapping & adapter templates | `id`, `name`, `adapter_id`, `column_mapping_json`, `options_json` |
| `analysis_runs` | Versioned, reproducible analysis records | `id`, `project_id`, `experiment_id`, `module_id`, `module_version`, `name`, `status`, `software_version`, `input_dataset_id`, `input_checksums_json`, `parameters_json`, `normalization_method`, `excluded_observations_json`, `warnings_json`, `summary_metrics_json`, `results_path`, `output_files_json` |
| `jobs` | Async background execution state | `id`, `job_type`, `status`, `progress`, `stage`, `payload_json`, `result_json`, `error`, `created_at`, `updated_at` |
| `audit_events` | Immutable scientific & QC audit trail | `id`, `project_id`, `experiment_id`, `analysis_run_id`, `actor`, `action`, `details_json`, `created_at` |

Formal JSON Schemas for the unified biological/experimental metadata hierarchy and module registry contract live in:
- `shared/schemas/metadata_schema.json`
- `shared/schemas/module_interface.json`

---

## 5. Consistent 9-Step Scientific Analysis Workflow

Every quantitative module in OncoLab Studio follows the same deterministic workflow:

1. **Import Data** — Load raw assay data (CSV, TSV, Excel, Parquet, microplate matrix) and optional plate map; preserve immutable originals with SHA-256 checksums.
2. **Define Experiment** — Attach standardized project/study/experiment metadata and review/correct interactive column mappings.
3. **Validate Data** — Inspect duplicates, missing values, well coordinate normalization, unit conversions, plate map matches, and control presence via a virtualized data table.
4. **Normalize** — Apply transparent blank subtraction and normalization without silently clipping negative or `>100%` values.
5. **Analyze** — Execute statistical/pharmacological fitting in background worker threads with progress reporting, cancellation, and result caching.
6. **Review Quality** — Evaluate `Z'`, `SSMD`, `%CV`, `S/B`, spatial/edge artifacts, and candidate outliers (requiring explicit user approval for any exclusion).
7. **Visualize** — Inspect interactive Plotly visualizations with customizable aesthetics and publication formatting.
8. **Interpret** — Review ranked metrics, biological-replicate summaries, mathematical definitions, and clear separation of observed evidence vs derived values.
9. **Export** — Generate multi-sheet Excel workbooks, CSV/Parquet tables, SVG/PDF/high-DPI PNG/TIFF figures, JSON reproducibility manifests, and self-contained project archives.

---

## 6. Module Registry & Extensibility

Modules register declarative metadata in `backend/modules/registry.py` conforming to `shared/schemas/module_interface.json`. Each entry declares:
- `module_id`, `display_name`, `category`, `version`, `status` (`implemented` | `planned`)
- `input_schema`, `output_schema`, `default_config`
- `api_prefix`, `frontend_route`, `computational_dependencies`, `validation_status`

Adding future phases (Plate Designer, Drug Synergy, Single-Cell, Organoid, Microscopy, ELISpot, etc.) requires registering a new module package and frontend route without rewriting the core shell, project store, import engine, or job queue.

---

## 7. Security & Enterprise Readiness Boundaries

- **Localhost Default**: Server binds strictly to `127.0.0.1`.
- **Origin & CORS Enforcement**: Non-localhost `Origin` headers return `HTTP 403`.
- **Path Containment**: `validate_safe_path` resolves symlinks and restricts filesystem access to configured roots.
- **Zero External Runtime Dependencies**: All frontend fonts, CSS, icons, and Plotly bundles are served locally; no external CDN calls at runtime.
- **Zero Telemetry & AI Off by Default**: No analytics, no automatic cloud uploads, and AI assistant disabled until explicitly configured by an authorized user.
- **Immutable Originals & Audit Trail**: Raw uploaded files are never mutated; every outlier exclusion and parameter change creates a new versioned run and audit record.
