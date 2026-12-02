"""Universal Data Import Engine for OncoLab Studio.

Supports:
- CSV, TSV, delimited text (auto delimiter & header detection)
- Excel (.xlsx / .xls) with sheet selection
- Parquet (lazy Polars scan)
- Raw 96/384-well microplate matrices (auto-detected & unpivoted to canonical well rows)
- Long-format and wide-format tables
- Separate experimental plate maps & verified merging (never silently discarding unmatched or malformed rows)
- Extensible instrument adapter registry
- DuckDB/Polars paginated table browsing for datasets > 1 GB without loading full files into browser memory
"""

from __future__ import annotations

import csv
import io
import math
import re
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import polars as pl

from backend.core.security import compute_sha256_bytes
from backend.core.units import (
    canonicalize_unit,
    infer_plate_format,
    normalize_control_type,
    normalize_well,
    parse_concentration_value,
    to_base_concentration,
)
from backend.projects.database import ProjectRepository, new_id

INSTRUMENT_ADAPTERS: list[dict[str, Any]] = [
    {
        "adapter_id": "generic_tabular",
        "name": "Generic Tabular (CSV / TSV / Excel / Parquet)",
        "status": "implemented",
        "extensions": [".csv", ".tsv", ".txt", ".xlsx", ".xls", ".parquet"],
        "description": "Auto-detects delimiter, headers, column roles, well coordinates, and concentration units.",
    },
    {
        "adapter_id": "microplate_matrix",
        "name": "Raw Microplate Matrix (8×12 / 16×24 Grid)",
        "status": "implemented",
        "extensions": [".csv", ".tsv", ".txt", ".xlsx"],
        "description": "Detects plate row labels (A–P) × column numbers (1–24) and unpivots into well-level records.",
    },
    {
        "adapter_id": "softmax_pro",
        "name": "Molecular Devices SoftMax Pro",
        "status": "planned",
        "extensions": [".txt", ".xml", ".xlsx"],
        "description": "Planned instrument adapter for SoftMax Pro multi-plate kinetic & endpoint exports.",
    },
    {
        "adapter_id": "in_carta",
        "name": "Molecular Devices IN Carta",
        "status": "planned",
        "extensions": [".csv", ".parquet"],
        "description": "Planned adapter for IN Carta well-level and single-cell exports.",
    },
    {
        "adapter_id": "imagexpress",
        "name": "Molecular Devices ImageXpress",
        "status": "planned",
        "extensions": [".csv", ".txt"],
        "description": "Planned adapter for MetaXpress / ImageXpress high-content screening tables.",
    },
    {
        "adapter_id": "harmony",
        "name": "Revvity Harmony / Operetta CLS / Opera Phenix",
        "status": "planned",
        "extensions": [".txt", ".csv"],
        "description": "Planned adapter for Harmony population & single-cell evaluation exports.",
    },
    {
        "adapter_id": "incucyte",
        "name": "Sartorius Incucyte",
        "status": "planned",
        "extensions": [".txt", ".csv", ".xlsx"],
        "description": "Planned adapter for Incucyte kinetic confluence & fluorescence time-course exports.",
    },
    {
        "adapter_id": "cellprofiler",
        "name": "CellProfiler",
        "status": "planned",
        "extensions": [".csv", ".parquet"],
        "description": "Planned adapter for CellProfiler Image/Nuclei/Cells tabular outputs.",
    },
    {
        "adapter_id": "graphpad_prism",
        "name": "GraphPad Prism Exported Tables",
        "status": "planned",
        "extensions": [".csv", ".txt", ".xlsx"],
        "description": "Planned adapter for Prism XY replicate concentration-response exports.",
    },
    {
        "adapter_id": "fcs",
        "name": "Flow Cytometry FCS Files",
        "status": "planned",
        "extensions": [".fcs"],
        "description": "Planned adapter for FCS 3.0/3.1 flow cytometry files (Phase 6).",
    },
    {
        "adapter_id": "ome_metadata",
        "name": "OME Microscopy Metadata",
        "status": "planned",
        "extensions": [".ome.tif", ".ome.tiff", ".zarr"],
        "description": "Planned adapter for OME-XML / OME-Zarr calibrated microscopy metadata (Phase 6).",
    },
]

STANDARD_ROLES: list[str] = [
    "plate_id",
    "well",
    "compound",
    "concentration",
    "concentration_unit",
    "response",
    "control_type",
    "cell_line",
    "time_point",
    "treatment_duration",
    "biological_replicate",
    "technical_replicate",
    "batch",
    "endpoint",
    "passage_number",
    "genotype",
    "reagent_lot",
]

_ROLE_PATTERNS: dict[str, list[str]] = {
    "plate_id": [r"^plate(_?id|_?name)?$", r"^barcode$", r"^plate$"],
    "well": [r"^well(_?id|_?pos(ition)?|_?name)?$", r"^coord(inate)?$"],
    "compound": [r"^compound(_?id|_?name)?$", r"^drug(_?name)?$", r"^treatment$", r"^sample(_?name)?$", r"^agent$"],
    "concentration": [r"^conc(entration)?(_?value)?$", r"^dose$", r"^conc_.*$"],
    "concentration_unit": [r"^(conc(entration)?_?)?unit(s)?$", r"^dose_?unit$"],
    "response": [
        r"^(raw_?)?(response|value|signal|readout|measurement|luminescence|rlu|rfu|od|absorbance|fluorescence|viability|cell_?count|intensity)$",
        r"^ctg.*$",
    ],
    "control_type": [r"^control(_?type)?$", r"^role$", r"^well_?type$", r"^sample_?type$"],
    "cell_line": [r"^cell_?line$", r"^cell_?model$", r"^model$", r"^organoid(_?line)?$"],
    "time_point": [r"^time_?point$", r"^time$", r"^day$", r"^hour(s)?$"],
    "treatment_duration": [r"^(treatment_?)?duration(_?h(r|ours)?)?$", r"^incubation.*$"],
    "biological_replicate": [r"^bio(logical)?_?rep(licate)?$", r"^exp(eriment)?_?rep$", r"^replicate$", r"^rep$"],
    "technical_replicate": [r"^tech(nical)?_?rep(licate)?$"],
    "batch": [r"^(experimental_?)?batch$", r"^run_?batch$"],
    "endpoint": [r"^endpoint$", r"^readout_?name$", r"^assay_?endpoint$"],
    "passage_number": [r"^passage(_?num(ber)?)?$"],
    "genotype": [r"^genotype$", r"^mutation(_?status)?$"],
    "reagent_lot": [r"^reagent_?lot$", r"^lot(_?num(ber)?)?$"],
}


def detect_delimiter(sample_text: str) -> str:
    """Auto-detect delimiter among comma, tab, semicolon, and pipe."""
    lines = [ln for ln in sample_text.splitlines()[:25] if ln.strip()]
    if not lines:
        return ","
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines), delimiters=",\t;|")
        return dialect.delimiter
    except Exception:
        counts = {d: sum(ln.count(d) for ln in lines) for d in ("\t", ",", ";", "|")}
        best = max(counts, key=lambda k: counts[k])
        return best if counts[best] > 0 else ","


def _looks_like_plate_matrix(df: pd.DataFrame) -> bool:
    """Detect whether a table is a raw microplate matrix (rows A–P, columns 1–24)."""
    if df.shape[0] < 4 or df.shape[1] < 5:
        return False
    cols = [str(c).strip() for c in df.columns]
    # Check if columns 1..N are sequential integers (1..12 or 1..24)
    numeric_cols = 0
    for c in cols[1:]:
        clean_c = re.sub(r"^col(umn)?\s*", "", c, flags=re.IGNORECASE)
        if clean_c.isdigit() and 1 <= int(clean_c) <= 48:
            numeric_cols += 1
    if numeric_cols < max(4, len(cols) - 2):
        return False
    first_col = [str(v).strip().upper() for v in df.iloc[:, 0].dropna().tolist()]
    row_letters = sum(1 for v in first_col if re.match(r"^[A-P]$|^A[A-F]$", v))
    return row_letters >= max(4, int(0.75 * len(first_col)))


def unpivot_plate_matrix(df: pd.DataFrame, plate_id: str = "Plate_1", value_name: str = "response") -> pd.DataFrame:
    """Convert an 8×12 or 16×24 microplate grid into canonical well-level rows."""
    records: list[dict[str, Any]] = []
    cols = list(df.columns)
    for _, row in df.iterrows():
        row_label = str(row.iloc[0]).strip().upper()
        if not re.match(r"^[A-Za-z]{1,2}$", row_label):
            continue
        for c in cols[1:]:
            col_clean = re.sub(r"^col(umn)?\s*", "", str(c).strip(), flags=re.IGNORECASE)
            if not col_clean.isdigit():
                continue
            well = normalize_well(f"{row_label}{int(col_clean)}")
            if not well:
                continue
            val = row[c]
            try:
                num = float(val) if pd.notna(val) and str(val).strip() != "" else None
            except ValueError:
                num = None
            records.append(
                {
                    "plate_id": plate_id,
                    "well": well,
                    value_name: num,
                }
            )
    return pd.DataFrame(records)


def infer_column_mapping(columns: list[str], sample_rows: list[dict[str, Any]]) -> dict[str, str | None]:
    """Automatically infer standard scientific roles from column names and sample data."""
    mapping: dict[str, str | None] = {role: None for role in STANDARD_ROLES}
    used_cols: set[str] = set()

    for role in STANDARD_ROLES:
        patterns = _ROLE_PATTERNS.get(role, [])
        for col in columns:
            if col in used_cols:
                continue
            norm_col = col.strip().lower().replace(" ", "_").replace("-", "_")
            if any(re.match(pat, norm_col) for pat in patterns):
                mapping[role] = col
                used_cols.add(col)
                break

    # Fallback: detect well column from values if name didn't match
    if mapping["well"] is None and sample_rows:
        for col in columns:
            if col in used_cols:
                continue
            vals = [r.get(col) for r in sample_rows[:25] if r.get(col) not in (None, "")]
            if vals and sum(1 for v in vals if normalize_well(v) is not None) >= 0.8 * len(vals):
                mapping["well"] = col
                used_cols.add(col)
                break

    # Fallback: detect numeric response column if not found
    if mapping["response"] is None and sample_rows:
        for col in columns:
            if col in used_cols:
                continue
            vals = [r.get(col) for r in sample_rows[:25] if r.get(col) not in (None, "")]
            num_ok = 0
            for v in vals:
                try:
                    f = float(v)
                    if math.isfinite(f):
                        num_ok += 1
                except Exception:
                    pass
            if vals and num_ok >= 0.8 * len(vals):
                mapping["response"] = col
                used_cols.add(col)
                break

    return mapping


def _read_raw_bytes_to_dataframe(
    raw_bytes: bytes,
    filename: str,
    *,
    sheet_name: str | None = None,
    delimiter: str | None = None,
    adapter_id: str = "generic_tabular",
    plate_id_override: str = "Plate_1",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load CSV, TSV, Excel, Parquet, or raw plate matrix into a DataFrame with format diagnostics."""
    ext = Path(filename).suffix.lower()
    meta: dict[str, Any] = {
        "detected_format": ext.lstrip("."),
        "delimiter": None,
        "sheet_names": [],
        "selected_sheet": None,
        "matrix_unpivoted": False,
    }

    if ext == ".parquet":
        df = pl.read_parquet(io.BytesIO(raw_bytes)).to_pandas()
    elif ext in {".xlsx", ".xls"}:
        xl = pd.ExcelFile(io.BytesIO(raw_bytes))
        meta["sheet_names"] = list(xl.sheet_names)
        chosen = sheet_name if (sheet_name and sheet_name in xl.sheet_names) else xl.sheet_names[0]
        meta["selected_sheet"] = chosen
        df = xl.parse(chosen)
    else:
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        delim = delimiter or detect_delimiter(text)
        meta["delimiter"] = delim
        df = pd.read_csv(io.StringIO(text), sep=delim, keep_default_na=True)

    # Strip whitespace from column names
    df.columns = [str(c).strip() for c in df.columns]

    if adapter_id == "microplate_matrix" or _looks_like_plate_matrix(df):
        df = unpivot_plate_matrix(df, plate_id=plate_id_override)
        meta["matrix_unpivoted"] = True
        meta["detected_format"] = "microplate_matrix"

    return df, meta


def validate_mapped_dataframe(
    df: pd.DataFrame,
    mapping: dict[str, str | None],
    *,
    default_unit: str = "uM",
) -> dict[str, Any]:
    """Audit dataset integrity without silently discarding malformed records or ambiguous metadata."""
    issues: list[dict[str, Any]] = []
    warnings: list[str] = []
    n_rows = int(len(df))

    well_col = mapping.get("well")
    plate_col = mapping.get("plate_id")
    conc_col = mapping.get("concentration")
    unit_col = mapping.get("concentration_unit")
    resp_col = mapping.get("response")
    ctrl_col = mapping.get("control_type")
    comp_col = mapping.get("compound")

    missing_summary: dict[str, int] = {}
    for col in df.columns:
        n_miss = int(df[col].isna().sum() + (df[col].astype(str).str.strip() == "").sum())
        if n_miss > 0:
            missing_summary[col] = n_miss

    invalid_wells: list[dict[str, Any]] = []
    normalized_wells: list[str] = []
    duplicate_keys: list[str] = []
    seen_plate_wells: set[tuple[str, str]] = set()

    if well_col and well_col in df.columns:
        for idx, raw_w in enumerate(df[well_col].tolist()):
            nw = normalize_well(raw_w)
            plate_val = str(df[plate_col].iloc[idx]).strip() if (plate_col and plate_col in df.columns and pd.notna(df[plate_col].iloc[idx])) else "Plate_1"
            if nw is None:
                invalid_wells.append({"row": idx + 1, "value": None if pd.isna(raw_w) else str(raw_w)})
            else:
                normalized_wells.append(nw)
                key = (plate_val, nw)
                if key in seen_plate_wells:
                    duplicate_keys.append(f"{plate_val}:{nw}")
                else:
                    seen_plate_wells.add(key)

    if invalid_wells:
        warnings.append(f"{len(invalid_wells)} row(s) have invalid or missing well coordinates.")
        issues.append(
            {
                "severity": "error",
                "code": "invalid_wells",
                "count": len(invalid_wells),
                "message": "Invalid or missing well coordinates detected. Records are preserved for user review.",
                "examples": invalid_wells[:10],
            }
        )
    if duplicate_keys:
        warnings.append(f"{len(duplicate_keys)} duplicate (plate_id, well) entries detected.")
        issues.append(
            {
                "severity": "warning",
                "code": "duplicate_plate_wells",
                "count": len(duplicate_keys),
                "message": "Duplicate plate+well coordinates detected; verify whether multi-endpoint or duplicate records.",
                "examples": duplicate_keys[:10],
            }
        )

    conc_errors: list[dict[str, Any]] = []
    units_detected: set[str] = set()
    dimensions_detected: set[str] = set()
    if conc_col and conc_col in df.columns:
        for idx, raw_c in enumerate(df[conc_col].tolist()):
            val, inline_u, err = parse_concentration_value(None if pd.isna(raw_c) else raw_c)
            if err:
                conc_errors.append({"row": idx + 1, "value": str(raw_c), "error": err})
                continue
            row_u = inline_u
            if row_u is None and unit_col and unit_col in df.columns:
                raw_u = df[unit_col].iloc[idx]
                row_u = canonicalize_unit(None if pd.isna(raw_u) else raw_u)
            if row_u is None:
                row_u = canonicalize_unit(default_unit)
            if val is not None and val > 0:
                _, dim, conv_err = to_base_concentration(val, row_u)
                if conv_err:
                    conc_errors.append({"row": idx + 1, "value": str(raw_c), "error": conv_err})
                else:
                    if row_u:
                        units_detected.add(row_u)
                    dimensions_detected.add(dim)

    if conc_errors:
        warnings.append(f"{len(conc_errors)} row(s) have malformed concentrations or unsupported units.")
        issues.append(
            {
                "severity": "error",
                "code": "malformed_concentrations",
                "count": len(conc_errors),
                "message": "Malformed or negative concentrations detected; none were silently discarded.",
                "examples": conc_errors[:10],
            }
        )
    if len(dimensions_detected) > 1:
        warnings.append(f"Mixed concentration dimensions detected: {sorted(dimensions_detected)}.")
        issues.append(
            {
                "severity": "error",
                "code": "mixed_unit_dimensions",
                "count": len(dimensions_detected),
                "message": "Cannot automatically mix molar and mass concentration units on the same axis without molecular weight.",
                "examples": sorted(dimensions_detected),
            }
        )

    non_numeric_resp = 0
    missing_resp = 0
    if resp_col and resp_col in df.columns:
        for raw_r in df[resp_col].tolist():
            if pd.isna(raw_r) or str(raw_r).strip() == "":
                missing_resp += 1
                continue
            try:
                f = float(raw_r)
                if not math.isfinite(f):
                    non_numeric_resp += 1
            except Exception:
                non_numeric_resp += 1
    if missing_resp > 0:
        warnings.append(f"{missing_resp} missing response value(s) detected.")
        issues.append(
            {
                "severity": "warning",
                "code": "missing_responses",
                "count": missing_resp,
                "message": "Missing response measurements detected.",
                "examples": [],
            }
        )
    if non_numeric_resp > 0:
        warnings.append(f"{non_numeric_resp} non-numeric response value(s) detected.")
        issues.append(
            {
                "severity": "error",
                "code": "non_numeric_responses",
                "count": non_numeric_resp,
                "message": "Non-numeric values found in mapped response column.",
                "examples": [],
            }
        )

    control_counts: dict[str, int] = {}
    if ctrl_col and ctrl_col in df.columns:
        for raw_ct in df[ctrl_col].tolist():
            norm_ct = normalize_control_type(None if pd.isna(raw_ct) else raw_ct)
            control_counts[norm_ct] = control_counts.get(norm_ct, 0) + 1
    elif comp_col and comp_col in df.columns:
        # Infer control summary from compound names only as diagnostic info
        for raw_cp in df[comp_col].tolist():
            low = str(raw_cp or "").strip().lower()
            if low in {"dmso", "vehicle", "untreated"}:
                control_counts["vehicle"] = control_counts.get("vehicle", 0) + 1
            elif low in {"blank", "media", "empty"}:
                control_counts["blank"] = control_counts.get("blank", 0) + 1
            elif low in {"t0", "time_zero", "day0"}:
                control_counts["time_zero"] = control_counts.get("time_zero", 0) + 1
            else:
                control_counts["treatment"] = control_counts.get("treatment", 0) + 1

    plates = (
        sorted({str(v).strip() for v in df[plate_col].dropna().tolist() if str(v).strip()})
        if (plate_col and plate_col in df.columns)
        else ["Plate_1"]
    )
    compounds = (
        sorted({str(v).strip() for v in df[comp_col].dropna().tolist() if str(v).strip()})
        if (comp_col and comp_col in df.columns)
        else []
    )

    plate_format = infer_plate_format(normalized_wells) if normalized_wells else 96
    status = "valid"
    if any(i["severity"] == "error" for i in issues):
        status = "errors_detected"
    elif issues or warnings:
        status = "warnings_detected"

    return {
        "status": status,
        "row_count": n_rows,
        "col_count": int(df.shape[1]),
        "plate_format_inferred": plate_format,
        "plates_detected": plates,
        "compounds_detected": compounds,
        "units_detected": sorted(units_detected),
        "unit_dimensions": sorted(dimensions_detected),
        "control_counts": control_counts,
        "missing_by_column": missing_summary,
        "duplicate_plate_well_count": len(duplicate_keys),
        "invalid_well_count": len(invalid_wells),
        "warnings": warnings,
        "issues": issues,
    }


def preview_upload(
    raw_bytes: bytes,
    filename: str,
    *,
    sheet_name: str | None = None,
    delimiter: str | None = None,
    adapter_id: str = "generic_tabular",
    default_unit: str = "uM",
) -> dict[str, Any]:
    """Parse uploaded file and return schema, inferred column mapping, validation report, and preview rows."""
    df, meta = _read_raw_bytes_to_dataframe(
        raw_bytes,
        filename,
        sheet_name=sheet_name,
        delimiter=delimiter,
        adapter_id=adapter_id,
    )
    preview_df = df.head(50).where(pd.notna(df.head(50)), None)
    sample_rows = preview_df.to_dict(orient="records")
    inferred_mapping = infer_column_mapping(list(df.columns), sample_rows)
    validation = validate_mapped_dataframe(df, inferred_mapping, default_unit=default_unit)
    col_profiles = [
        {
            "name": col,
            "dtype": str(df[col].dtype),
            "non_null": int(df[col].notna().sum()),
            "unique_count": int(df[col].nunique(dropna=True)),
        }
        for col in df.columns
    ]
    return {
        "filename": filename,
        "sha256": compute_sha256_bytes(raw_bytes),
        "format_meta": meta,
        "row_count": int(len(df)),
        "col_count": int(df.shape[1]),
        "columns": col_profiles,
        "inferred_mapping": inferred_mapping,
        "validation_report": validation,
        "preview_rows": sample_rows,
    }


def commit_dataset(
    repo: ProjectRepository,
    *,
    project_id: str,
    experiment_id: str | None,
    raw_bytes: bytes,
    filename: str,
    dataset_name: str,
    dataset_type: str = "assay_data",
    adapter_id: str = "generic_tabular",
    sheet_name: str | None = None,
    delimiter: str | None = None,
    mapping_override: dict[str, str | None] | None = None,
    default_unit: str = "uM",
) -> dict[str, Any]:
    """Persist immutable raw original file, write Parquet cache, and record metadata in SQLite."""
    p_root = repo.project_root(project_id)
    ds_id = new_id("ds")
    sha256 = compute_sha256_bytes(raw_bytes)

    raw_path = p_root / "raw" / f"{ds_id}_{Path(filename).name}"
    raw_path.write_bytes(raw_bytes)

    df, meta = _read_raw_bytes_to_dataframe(
        raw_bytes,
        filename,
        sheet_name=sheet_name,
        delimiter=delimiter,
        adapter_id=adapter_id,
    )
    sample_rows = df.head(50).where(pd.notna(df.head(50)), None).to_dict(orient="records")
    mapping = infer_column_mapping(list(df.columns), sample_rows)
    if mapping_override:
        for role, col in mapping_override.items():
            if role in STANDARD_ROLES:
                mapping[role] = col or None

    # Add stable row index column (_row_id) without modifying original data columns
    df_out = df.copy()
    if "_row_id" not in df_out.columns:
        df_out.insert(0, "_row_id", range(1, len(df_out) + 1))

    # Standardize well column copy into _norm_well if mapped (never mutating raw column)
    if mapping.get("well") and mapping["well"] in df_out.columns:
        df_out["_norm_well"] = [normalize_well(v) for v in df_out[mapping["well"]].tolist()]

    parquet_path = p_root / "datasets" / f"{ds_id}.parquet"
    pl_df = pl.from_pandas(df_out)
    pl_df.write_parquet(parquet_path, compression="zstd")

    validation = validate_mapped_dataframe(df, mapping, default_unit=default_unit)
    validation["format_meta"] = meta
    col_profiles = [
        {
            "name": col,
            "dtype": str(df[col].dtype),
            "non_null": int(df[col].notna().sum()),
            "unique_count": int(df[col].nunique(dropna=True)),
        }
        for col in df.columns
    ]

    return repo.create_dataset(
        dataset_id=ds_id,
        project_id=project_id,
        experiment_id=experiment_id,
        name=dataset_name.strip() or Path(filename).stem,
        dataset_type=dataset_type,
        adapter_id=adapter_id,
        original_filename=filename,
        raw_file_path=raw_path,
        parquet_path=parquet_path,
        sha256_checksum=sha256,
        row_count=int(len(df)),
        col_count=int(df.shape[1]),
        columns=col_profiles,
        mapping=mapping,
        validation_report=validation,
    )


def merge_assay_and_plate_map(
    repo: ProjectRepository,
    *,
    assay_dataset_id: str,
    plate_map_dataset_id: str,
    merged_name: str = "",
    default_unit: str = "uM",
) -> dict[str, Any]:
    """Merge an assay dataset with an experimental plate map on (plate_id, well) or well, reporting all unmatched wells."""
    assay_ds = repo.get_dataset(assay_dataset_id)
    pm_ds = repo.get_dataset(plate_map_dataset_id)
    if not assay_ds or not pm_ds:
        raise ValueError("Both assay_dataset_id and plate_map_dataset_id must exist.")

    assay_df = pl.read_parquet(assay_ds["parquet_path"]).to_pandas()
    pm_df = pl.read_parquet(pm_ds["parquet_path"]).to_pandas()

    a_map = assay_ds.get("mapping", {})
    p_map = pm_ds.get("mapping", {})
    a_well = a_map.get("well")
    p_well = p_map.get("well")
    if not a_well or not p_well:
        raise ValueError("Both assay dataset and plate map must have a mapped 'well' column.")

    assay_df["_merge_well"] = [normalize_well(v) for v in assay_df[a_well].tolist()]
    pm_df["_merge_well"] = [normalize_well(v) for v in pm_df[p_well].tolist()]

    a_plate = a_map.get("plate_id")
    p_plate = p_map.get("plate_id")
    use_plate_key = bool(
        a_plate and p_plate and a_plate in assay_df.columns and p_plate in pm_df.columns
    )

    if use_plate_key:
        assay_df["_merge_plate"] = assay_df[a_plate].astype(str).str.strip()
        pm_df["_merge_plate"] = pm_df[p_plate].astype(str).str.strip()
        # Check if plate IDs actually overlap; if plate map is a single template plate, fall back to well-only with explicit note
        overlap = set(assay_df["_merge_plate"]).intersection(set(pm_df["_merge_plate"]))
        if not overlap and pm_df["_merge_plate"].nunique() == 1:
            use_plate_key = False
            merge_note = "Plate map contained a single template plate ID; matched to all assay plates by canonical well coordinate."
        else:
            merge_note = "Matched on (plate_id, well)."
    else:
        merge_note = "Matched on canonical well coordinate."

    pm_clean_cols = [c for c in pm_df.columns if c not in {"_row_id", "_norm_well"}]
    # Deduplicate plate map keys carefully while recording duplicates
    join_keys = ["_merge_plate", "_merge_well"] if use_plate_key else ["_merge_well"]
    pm_dup_count = int(pm_df.duplicated(subset=join_keys).sum())
    pm_dedup = pm_df[pm_clean_cols].drop_duplicates(subset=join_keys, keep="first")

    merged = assay_df.merge(
        pm_dedup,
        on=join_keys,
        how="left",
        suffixes=("", "_platemap"),
        indicator="_merge_status",
    )

    unmatched_assay = int((merged["_merge_status"] == "left_only").sum())
    matched_count = int((merged["_merge_status"] == "both").sum())

    # Identify plate map wells unused in assay
    assay_key_set = set(zip(*[assay_df[k].tolist() for k in join_keys], strict=False))
    pm_key_set = set(zip(*[pm_dedup[k].tolist() for k in join_keys], strict=False))
    unused_pm_wells = len(pm_key_set - assay_key_set)

    # Clean internal merge columns while retaining _row_id and _norm_well
    merged = merged.drop(columns=[c for c in ("_merge_plate", "_merge_well", "_merge_status") if c in merged.columns])
    merged["_row_id"] = range(1, len(merged) + 1)

    # Combine mappings (prefer assay for response/plate/well, plate_map for treatment metadata)
    combined_mapping = dict(a_map)
    for role, col in p_map.items():
        if not col:
            continue
        actual_col = col if col in merged.columns else f"{col}_platemap"
        if actual_col not in merged.columns:
            continue
        if role not in {"response", "plate_id", "well"} or not combined_mapping.get(role):
            combined_mapping[role] = actual_col

    p_root = repo.project_root(assay_ds["project_id"])
    new_ds_id = new_id("ds")
    pq_path = p_root / "datasets" / f"{new_ds_id}.parquet"
    pl.from_pandas(merged).write_parquet(pq_path, compression="zstd")

    validation = validate_mapped_dataframe(
        merged.drop(columns=[c for c in ("_row_id", "_norm_well") if c in merged.columns]),
        combined_mapping,
        default_unit=default_unit,
    )
    validation["merge_report"] = {
        "assay_dataset_id": assay_dataset_id,
        "plate_map_dataset_id": plate_map_dataset_id,
        "merge_strategy": merge_note,
        "matched_rows": matched_count,
        "unmatched_assay_rows": unmatched_assay,
        "unused_plate_map_wells": unused_pm_wells,
        "plate_map_duplicate_keys": pm_dup_count,
    }
    if unmatched_assay > 0:
        validation["warnings"].append(f"{unmatched_assay} assay row(s) did not match any plate map entry.")

    col_profiles = [
        {
            "name": col,
            "dtype": str(merged[col].dtype),
            "non_null": int(merged[col].notna().sum()),
            "unique_count": int(merged[col].nunique(dropna=True)),
        }
        for col in merged.columns
        if col not in {"_row_id", "_norm_well"}
    ]

    return repo.create_dataset(
        dataset_id=new_ds_id,
        project_id=assay_ds["project_id"],
        experiment_id=assay_ds["experiment_id"],
        name=merged_name.strip() or f"{assay_ds['name']} + {pm_ds['name']}",
        dataset_type="merged",
        adapter_id="plate_map_merge",
        original_filename=f"{assay_ds['original_filename']}+{pm_ds['original_filename']}",
        raw_file_path=Path(assay_ds["raw_file_path"]),
        parquet_path=pq_path,
        sha256_checksum=compute_sha256_bytes(pq_path.read_bytes()),
        row_count=int(len(merged)),
        col_count=len(col_profiles),
        columns=col_profiles,
        mapping=combined_mapping,
        validation_report=validation,
    )


def query_dataset_page(
    parquet_path: str | Path,
    *,
    offset: int = 0,
    limit: int = 100,
    search: str = "",
    sort_by: str | None = None,
    sort_dir: str = "asc",
) -> dict[str, Any]:
    """Query paginated, searchable slices directly from Parquet via DuckDB without loading entire >1 GB files into browser memory."""
    pq_str = str(Path(parquet_path).resolve())
    con = duckdb.connect()
    try:
        cols_info = con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [pq_str]).fetchall()
        all_cols = [c[0] for c in cols_info if c[0] != "_norm_well"]
        safe_select = ", ".join(f'"{c}"' for c in all_cols)

        where_sql = ""
        params: list[Any] = [pq_str]
        if search.strip():
            like_clauses = [f'CAST("{c}" AS VARCHAR) ILIKE ?' for c in all_cols]
            where_sql = " WHERE " + " OR ".join(like_clauses)
            params.extend([f"%{search.strip()}%"] * len(all_cols))

        total_filtered = int(
            con.execute(f"SELECT COUNT(*) FROM read_parquet(?){where_sql}", params).fetchone()[0]
        )
        total_rows = int(con.execute("SELECT COUNT(*) FROM read_parquet(?)", [pq_str]).fetchone()[0])

        order_sql = ""
        if sort_by and sort_by in all_cols:
            direction = "DESC" if sort_dir.lower() == "desc" else "ASC"
            order_sql = f' ORDER BY "{sort_by}" {direction}'

        lim = max(1, min(1000, int(limit)))
        off = max(0, int(offset))
        rows_df = con.execute(
            f"SELECT {safe_select} FROM read_parquet(?){where_sql}{order_sql} LIMIT ? OFFSET ?",
            [*params, lim, off],
        ).df()
        rows_clean = rows_df.where(pd.notna(rows_df), None).to_dict(orient="records")
        return {
            "total_rows": total_rows,
            "filtered_rows": total_filtered,
            "offset": off,
            "limit": lim,
            "columns": all_cols,
            "rows": rows_clean,
        }
    finally:
        con.close()
