"""Unit tests for well coordinate standardization (6–1536 well), concentration units, and Universal Import Engine."""

from __future__ import annotations

import io
import math
from pathlib import Path

import pandas as pd

from backend.core.units import (
    canonicalize_unit,
    from_molar,
    infer_plate_format,
    molar_to_p_metric,
    normalize_control_type,
    normalize_well,
    parse_concentration_value,
    to_base_concentration,
    to_molar,
)
from backend.data_import.engine import (
    commit_dataset,
    merge_assay_and_plate_map,
    preview_upload,
    query_dataset_page,
)
from backend.projects.database import ProjectRepository


def test_well_normalization_6_to_1536() -> None:
    assert normalize_well("a1") == "A01"
    assert normalize_well("A-01") == "A01"
    assert normalize_well("R02C12") == "B12"
    assert normalize_well("P24") == "P24"
    assert normalize_well("AA01") == "AA01"
    assert normalize_well("AF48") == "AF48"
    assert normalize_well("ZZ99") is None
    assert normalize_well("") is None
    assert infer_plate_format(["A01", "B03"]) == 6
    assert infer_plate_format(["A01", "H12"]) == 96
    assert infer_plate_format(["A01", "P24"]) == 384
    assert infer_plate_format(["A01", "AF48"]) == 1536


def test_concentration_units_and_p_metric_precision() -> None:
    # SV-01: < 1e-12 relative error
    m, err = to_molar(10.0, "µM")
    assert err is None and m is not None
    assert math.isclose(m, 1e-5, rel_tol=1e-12)
    assert math.isclose(from_molar(m, "nM"), 10000.0, rel_tol=1e-12)
    assert math.isclose(molar_to_p_metric(1e-7) or 0.0, 7.0, rel_tol=1e-12)

    val, unit, perr = parse_concentration_value("2.5 nM")
    assert perr is None and val == 2.5 and unit == "nM"

    # Negative concentrations rejected, never silently dropped
    _, _, neg_err = parse_concentration_value(-5.0)
    assert neg_err is not None

    # Non-molar mass units handled in 'mass' dimension cleanly
    base_mass, dim, merr = to_base_concentration(100.0, "µg/mL")
    assert merr is None and dim == "mass" and math.isclose(base_mass or 0.0, 0.1, rel_tol=1e-12)
    assert canonicalize_unit("nmol/L") == "nM"
    assert normalize_control_type("DMSO") == "vehicle"
    assert normalize_control_type("Day0") == "time_zero"


def test_universal_import_csv_excel_matrix_and_platemap_merge(tmp_path: Path) -> None:
    repo = ProjectRepository(tmp_path / "meta.sqlite3", tmp_path / "projects")
    proj = repo.create_project(name="Import Test", code="IMP-1")

    # 1. Raw 8x12 microplate matrix auto-detection & unpivoting
    rows = []
    for ri, rl in enumerate("ABCDEFGH"):
        row = {"Row": rl}
        for c in range(1, 13):
            row[str(c)] = float(10000 - ri * 500 - c * 100)
        rows.append(row)
    mat_csv = pd.DataFrame(rows).to_csv(index=False).encode("utf-8")
    prev = preview_upload(mat_csv, "raw_plate_matrix.csv")
    assert prev["format_meta"]["matrix_unpivoted"] is True
    assert prev["row_count"] == 96

    assay_ds = commit_dataset(
        repo,
        project_id=proj["id"],
        experiment_id=None,
        raw_bytes=mat_csv,
        filename="raw_plate_matrix.csv",
        dataset_name="Matrix Plate",
    )

    # 2. Excel (.xlsx) plate map upload + merge
    pm_rows = [
        {
            "well": f"{rl}{c:02d}",
            "compound": "DMSO" if c == 1 else "Drug_X",
            "concentration": 0.0 if c == 1 else 10.0 / (2 ** (c - 2)),
            "concentration_unit": "uM",
            "control_type": "vehicle" if c == 1 else "treatment",
        }
        for rl in "ABCDEFGH"
        for c in range(1, 13)
    ]
    buf = io.BytesIO()
    pd.DataFrame(pm_rows).to_excel(buf, index=False, engine="openpyxl")
    pm_ds = commit_dataset(
        repo,
        project_id=proj["id"],
        experiment_id=None,
        raw_bytes=buf.getvalue(),
        filename="plate_map.xlsx",
        dataset_name="Plate Map Excel",
        dataset_type="plate_map",
    )
    assert pm_ds["row_count"] == 96

    merged = merge_assay_and_plate_map(
        repo,
        assay_dataset_id=assay_ds["id"],
        plate_map_dataset_id=pm_ds["id"],
    )
    assert merged["row_count"] == 96
    assert merged["validation_report"]["merge_report"]["matched_rows"] == 96
    assert merged["validation_report"]["merge_report"]["unmatched_assay_rows"] == 0

    # 3. Server-side DuckDB pagination & search on Parquet
    page = query_dataset_page(merged["parquet_path"], offset=0, limit=10, search="DMSO")
    assert page["filtered_rows"] == 8
    assert len(page["rows"]) == 8


def test_import_never_silently_discards_malformed_rows() -> None:
    bad_csv = (
        b"plate_id,well,compound,concentration,concentration_unit,response\n"
        b"P1,A01,DrugA,10,uM,50.0\n"
        b"P1,A01,DrugA,10,uM,52.0\n"
        b"P1,BADWELL,DrugA,-5,uM,not_a_number\n"
    )
    prev = preview_upload(bad_csv, "dirty.csv")
    rep = prev["validation_report"]
    assert rep["row_count"] == 3
    assert rep["status"] == "errors_detected"
    assert rep["duplicate_plate_well_count"] == 1
    assert rep["invalid_well_count"] == 1
    codes = {i["code"] for i in rep["issues"]}
    assert {"invalid_wells", "duplicate_plate_wells", "malformed_concentrations", "non_numeric_responses"} <= codes
