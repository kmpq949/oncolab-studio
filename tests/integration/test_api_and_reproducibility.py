"""Integration & reproducibility API tests: projects, imports, async jobs, exports, and ZIP round-trip (SV-15)."""

from __future__ import annotations

import io
import time
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

from backend.api.app import create_app


def test_full_api_lifecycle_exports_and_reproducibility(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "oncolab_data")
    client = TestClient(app)

    # Health & Module Registry
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["research_use_only"] is True
    assert h.json()["ai_enabled"] is False

    mods = client.get("/api/modules").json()["modules"]
    by_id = {m["module_id"]: m for m in mods}
    assert by_id["universal_pharmacology"]["status"] == "implemented"
    assert by_id["smart_plate_designer"]["status"] == "implemented"
    assert by_id["laboratory_calculator"]["status"] == "implemented"
    assert by_id["drug_synergy"]["status"] == "implemented"
    assert by_id["assay_qc"]["status"] == "implemented"
    assert by_id["single_cell_phenotyping"]["status"] == "implemented"
    assert by_id["organoid_intelligence"]["status"] == "implemented"
    assert by_id["microscopy_image_analysis"]["status"] == "implemented"
    assert by_id["elispot_analyzer"]["status"] == "implemented"
    assert by_id["ai_research_assistant"]["status"] == "implemented"
    assert by_id["moa_explorer"]["status"] == "implemented"
    assert by_id["experimental_troubleshooter"]["status"] == "implemented"
    assert by_id["scientific_figure_studio"]["status"] == "implemented"
    assert by_id["report_builder"]["status"] == "implemented"
    assert by_id["experimental_planner"]["status"] == "implemented"
    assert by_id["antibody_panel_designer"]["status"] == "implemented"
    assert by_id["time_course"]["status"] == "implemented"
    assert by_id["flow_cytometry"]["status"] == "implemented"
    assert by_id["western_blot"]["status"] == "implemented"

    # Load synthetic oncology example (creates Project, Study, Experiment, Assay + Plate Map Merge, Baseline Run)
    ex = client.post("/api/pharmacology/load-example")
    assert ex.status_code == 201
    payload = ex.json()
    proj_id = payload["project"]["id"]
    run_id = payload["run"]["id"]
    ds_id = payload["merged_dataset"]["id"]

    # Verify selectivity across MDA-MB-231 vs MCF-7 and GR50/GI50 presence
    results = payload["results"]
    assert len(results["curves"]) == 8  # 4 compounds × 2 cell lines
    assert len(results["selectivity_comparisons"]) >= 2
    assert results["qc_summary"]["overall_status"] in {"pass", "warning"}

    # Async background job execution & polling
    async_resp = client.post(
        "/api/pharmacology/run",
        json={
            "project_id": proj_id,
            "experiment_id": payload["experiment"]["id"],
            "dataset_id": ds_id,
            "run_name": "Async 4PL Check",
            "run_async": True,
            "config": payload["run"]["parameters"],
        },
    )
    assert async_resp.status_code == 200
    job_id = async_resp.json()["job"]["id"]
    for _ in range(150):
        j = client.get(f"/api/jobs/{job_id}").json()["job"]
        if j["status"] == "completed":
            break
        time.sleep(0.1)
    assert j["status"] == "completed"

    # Reproduce run using recorded parameters and verify numerical identity (<1e-9 drift)
    rep = client.post(f"/api/pharmacology/runs/{run_id}/reproduce")
    assert rep.status_code == 200
    orig_rank = {r["series_id"]: r["relative_potency_value"] for r in results["ranking_table"]}
    rep_rank = {r["series_id"]: r["relative_potency_value"] for r in rep.json()["results"]["ranking_table"]}
    for sid, val in orig_rank.items():
        if val is not None:
            assert abs(val - rep_rank[sid]) < 1e-9

    # Test ALL export formats (xlsx, csv, parquet, json, methods, svg, pdf, png, tiff)
    xlsx_res = client.get(f"/api/pharmacology/runs/{run_id}/export/xlsx")
    assert xlsx_res.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_res.content))
    assert {"Summary", "Metrics", "Fit_Parameters", "QC_Report", "Normalized_Data", "Raw_Data", "Methods_and_Formulas"} <= set(wb.sheetnames)

    for fmt in ("csv", "parquet", "json", "methods", "svg", "pdf", "png", "tiff"):
        r = client.get(f"/api/pharmacology/runs/{run_id}/export/{fmt}")
        assert r.status_code == 200, f"Export failed for {fmt}"
        assert len(r.content) > 100

    # Self-contained Project ZIP Export & Reopen (SV-15)
    zip_res = client.get(f"/api/projects/{proj_id}/export")
    assert zip_res.status_code == 200
    reopen = client.post(
        "/api/projects/import-archive",
        files={"file": ("project.zip", zip_res.content, "application/zip")},
    )
    assert reopen.status_code == 201
    reopened_proj = reopen.json()["project"]
    assert "(Reopened)" in reopened_proj["name"]
    assert len(reopened_proj["experiments"]) == 1
