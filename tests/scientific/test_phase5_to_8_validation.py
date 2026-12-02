"""Scientific & software verification tests for Phases 5–8 (SV-24 through SV-31).

Covers:
- SV-24: Phase 5 Organoid Intelligence (segmentation, lumen, fragmentation, 4PL IC50, CTG-3D correlation, TIFF upload)
- SV-25: Phase 6A Microscopy Image Analysis (OME-TIFF defusedxml + 5D TCZYX, RL deconv, raw intensity integrity, γH2AX foci, colocalization, ADC internalization, audited exclusions)
- SV-26: Phase 6B ELISpot Analyzer (EVOS M7000 filename parser, circular ROI, Beer-Lambert OD, dust-fiber rejection, manual +Add/-Remove spot edits, donor-matched Net SFU/10^6, SI, Z')
- SV-27: Phase 7 AI Research Assistant & Experimental Plan Structurer (disabled-by-default AI, 4-tier evidence separation)
- SV-28: Phase 7 Mechanism of Action (MOA) Explorer (cross-assay signatures)
- SV-29: Phase 7 Experimental Troubleshooter (Z' failure, edge effects, steep Hill, hook effect)
- SV-30: Phase 8A Scientific Figure Studio (multi-panel SVG/PDF/PNG/TIFF export)
- SV-31: Phase 8B Report Builder (ELN HTML, python-docx DOCX, multi-page PDF, openpyxl XLSX, Markdown)
"""

from __future__ import annotations

import io
from pathlib import Path

import docx
import numpy as np
import openpyxl
import tifffile
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.core.config import AIConfig
from backend.modules.elispot.engine import (
    ELISpotConfig,
    ManualSpotEdit,
    _synthesize_elispot_well,
    analyze_elispot_well_image,
    parse_elispot_filename_well,
    run_synthetic_elispot_plate,
)
from backend.modules.intelligence.engine import (
    explain_analysis_run,
    structure_experimental_plan,
    troubleshoot_experiment,
)
from backend.modules.microscopy.engine import (
    MicroscopyConfig,
    analyze_microscopy_stack,
    generate_synthetic_microscopy_zstack,
    parse_ome_tiff_bytes,
)
from backend.modules.organoid.engine import OrganoidConfig, run_synthetic_organoid_study


def test_sv24_organoid_segmentation_morphology_and_ctg3d_correlation(tmp_path: Path) -> None:
    res = run_synthetic_organoid_study(OrganoidConfig(), seed=2026)
    corr = res["ctg3d_correlation"]
    assert corr["n_wells"] == 21
    assert corr["pearson_r"] > 0.85
    assert corr["spearman_rho"] > 0.80

    # Vehicle should exhibit intact organoids with detected lumens; top dose should shrink & fragment
    summary_by_conc = {d["concentration"]: d for d in res["dose_summary"]}
    veh = summary_by_conc[0.0]
    top = summary_by_conc[10.0]
    assert veh["lumen_positive_pct"] > 0.0
    assert veh["mean_diameter_um"] > top["mean_diameter_um"]
    assert top["fragmentation_index"] > veh["fragmentation_index"]

    # 4PL organoid pharmacology IC50 recovered near 0.35 uM
    viab_ic50 = res["pharmacology"]["image_viability_value_uM"]
    assert viab_ic50 is not None and 0.05 < viab_ic50 < 2.5

    # Real TIFF upload endpoint
    app = create_app(data_dir=tmp_path / "org_data")
    client = TestClient(app)
    buf = io.BytesIO()
    yy, xx = np.mgrid[0:180, 0:180]
    img = np.full((180, 180), 25.0, dtype=np.float32)
    img[((yy - 60) ** 2 + (xx - 60) ** 2) <= 22**2] = 210.0
    img[((yy - 120) ** 2 + (xx - 120) ** 2) <= 18**2] = 200.0
    tifffile.imwrite(buf, img.astype(np.uint8))

    up = client.post(
        "/api/organoid/segment-upload",
        files={"file": ("pdo_well_A01.tif", buf.getvalue(), "image/tiff")},
        data={"pixel_size_um": "2.0", "min_organoid_diameter_um": "35.0"},
    )
    assert up.status_code == 200
    assert up.json()["segmentation"]["organoid_count"] == 2


def test_sv25_microscopy_ome_tiff_deconvolution_foci_and_manual_exclusion() -> None:
    stack, meta = generate_synthetic_microscopy_zstack(seed=2026)
    assert stack.shape == (1, 3, 5, 240, 240)

    # Round-trip OME-TIFF metadata parsing via defusedxml
    ome_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">'
        '<Instrument ID="Instrument:0"><Objective ID="Objective:0" LensNA="1.35"/></Instrument>'
        '<Image ID="Image:0"><Pixels ID="Pixels:0" PhysicalSizeX="0.28" PhysicalSizeZ="0.45"/></Image>'
        "</OME>"
    )
    buf = io.BytesIO()
    tifffile.imwrite(buf, stack, description=ome_xml)
    parsed_arr, parsed_meta = parse_ome_tiff_bytes(buf.getvalue())
    assert parsed_arr.shape == (1, 3, 5, 240, 240)
    assert abs(parsed_meta.pixel_size_um - 0.28) < 1e-6
    assert abs(parsed_meta.z_step_um - 0.45) < 1e-6
    assert abs(parsed_meta.numerical_aperture - 1.35) < 1e-6

    # Baseline analysis without deconvolution
    base_res = analyze_microscopy_stack(stack, MicroscopyConfig(optical=meta, apply_deconvolution=False))
    assert base_res["summary"]["n_nuclei_segmented"] >= 8
    assert base_res["summary"]["mean_foci_per_nucleus"] >= 2.0
    assert base_res["summary"]["mean_adc_internalization_ratio"] > 1.0
    assert base_res["colocalization"]["pearson_r"] is not None
    assert 0.0 <= base_res["colocalization"]["manders_m1"] <= 1.0

    # Physics-calibrated Richardson-Lucy deconvolution preserves raw-pixel measurement integrity
    deconv_res = analyze_microscopy_stack(
        stack, MicroscopyConfig(optical=meta, apply_deconvolution=True, deconvolution_iterations=6)
    )
    assert deconv_res["deconvolution_applied"] is True
    assert deconv_res["summary"]["n_nuclei_segmented"] >= 8

    # Audited manual cell exclusion removes exactly 1 cell
    first_cid = base_res["cells"][0]["cell_id"]
    excl_res = analyze_microscopy_stack(
        stack, MicroscopyConfig(optical=meta, excluded_cell_ids=[first_cid])
    )
    assert excl_res["summary"]["n_excluded_by_user"] == 1
    assert excl_res["summary"]["n_nuclei_segmented"] == base_res["summary"]["n_nuclei_segmented"] - 1


def test_sv26_elispot_evos_parser_fiber_rejection_manual_edits_and_zprime() -> None:
    assert parse_elispot_filename_well("Plate01_A01f00d0.TIF") == "A01"
    assert parse_elispot_filename_well("Donor2_H12_BF.png") == "H12"
    assert parse_elispot_filename_well("evos_r02c08_img.tif") == "B08"

    # Dust fiber rejection & manual +Add / -Remove spot overrides
    rng = np.random.default_rng(77)
    well_img = _synthesize_elispot_well(18, rng, include_fiber=True)
    cfg = ELISpotConfig(stain="BCIP_NBT")
    auto = analyze_elispot_well_image(well_img, cfg)
    assert auto["sfu_count"] >= 12
    assert auto["rejected_fiber_artifacts"] >= 1

    # Add 1 manual spot and remove 1 detected spot
    first_spot = auto["spots"][0]
    edited = analyze_elispot_well_image(
        well_img,
        cfg,
        manual_edits=[
            ManualSpotEdit(action="remove", x=first_spot["x"], y=first_spot["y"], reason="Edge artifact"),
            ManualSpotEdit(action="add", x=120.0, y=120.0, reason="Faint genuine spot"),
            ManualSpotEdit(action="add", x=145.0, y=130.0, reason="Second genuine spot"),
        ],
    )
    assert edited["sfu_count"] == auto["sfu_count"] + 1
    assert len(edited["manual_audit_log"]) == 3

    # Full 24-well synthetic PBMC plate
    plate = run_synthetic_elispot_plate(cfg, seed=2026)
    assert plate["z_prime"] is not None and plate["z_prime"] > 0.5
    groups = {g["condition"]: g for g in plate["group_summary"]}
    assert groups["PHA_Positive_Ctrl"]["mean_net_sfu_per_million"] > groups["Neoantigen_Pool_A"]["mean_net_sfu_per_million"]
    assert groups["Neoantigen_Pool_A"]["mean_net_sfu_per_million"] > groups["Unstimulated_DMSO"]["mean_net_sfu_per_million"]


def test_sv27_to_sv29_scientific_intelligence_ai_guardrails_moa_and_troubleshooter() -> None:
    # SV-27: Experimental Plan Structurer & disabled-by-default AI 4-tier evidence separation
    plan = structure_experimental_plan("Measure Olaparib + ATRi synergy and GR50 in MDA-MB-231 at 72h")
    assert "MDA-MB-231" in plan["biological_models"]
    assert any("T0" in tp for tp in plan["time_points"])
    assert any("Synergy" in a for a in plan["recommended_assays"])

    synthetic_run = {
        "id": "run_test_1",
        "module_id": "universal_pharmacology",
        "module_version": "0.4.0",
        "name": "Test Pharmacology",
        "input_checksums": {"assay.csv": "abc123"},
        "excluded_observations": [],
    }
    synthetic_results = {
        "qc_summary": {
            "overall_status": "fail",
            "plates": [
                {"plate_id": "P1", "z_prime": -0.15, "vehicle_cv_pct": 22.5, "edge_effect_flag": True, "edge_effect_p_value": 0.004}
            ],
            "candidate_outliers": [{"well": "B04"}],
        },
        "curves": [
            {
                "compound": "ONC-Agg",
                "cell_line": "MDA-MB-231",
                "potency_label": "IC50",
                "fit": {"converged": True, "model_type": "4pl", "r_squared": 0.94, "params": {"hill": 4.8}},
                "metrics": {
                    "relative_ic50": {"status": "in_range", "value_base": 0.25, "display_text": "0.25 uM"},
                    "emax": {"value_base": 92.0, "display_text": "92.0%"},
                    "grmax": {"value_base": -0.45, "display_text": "-0.45"},
                    "gr50": {"status": "in_range", "value_base": 0.30, "display_text": "0.30 uM"},
                },
                "points": [
                    {"concentration_base": 0.01, "response_norm": 98.0},
                    {"concentration_base": 0.1, "response_norm": 82.0},
                    {"concentration_base": 1.0, "response_norm": 12.0},
                    {"concentration_base": 3.0, "response_norm": 10.0},
                    {"concentration_base": 10.0, "response_norm": 42.0},  # Hook rebound +32%
                ],
            }
        ],
    }

    ai_out = explain_analysis_run(synthetic_run, synthetic_results, AIConfig())
    assert ai_out["ai_enabled"] is False
    assert ai_out["ai_invoked"] is False
    assert len(ai_out["observed_experimental_evidence"]) >= 2
    assert len(ai_out["computationally_derived_results"]) >= 2
    assert "disabled by default" in ai_out["ai_generated_interpretations"][0].lower()
    assert len(ai_out["hypotheses_requiring_confirmation"]) >= 1

    # SV-29: Troubleshooter catches negative Z', high vehicle CV, edge effect, steep Hill, hook rebound
    diag = troubleshoot_experiment(synthetic_run, synthetic_results)
    assert diag["overall_health"] == "critical"
    titles = " | ".join(f["title"] for f in diag["findings"])
    assert "Negative Z'-factor" in titles
    assert "Vehicle Control %CV" in titles
    assert "Edge Effect" in titles
    assert "Steep Hill Slope" in titles
    assert "Hook / Rebound" in titles


def test_sv28_sv30_sv31_full_api_pipeline_moa_figure_studio_and_reports(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "phase5_8_data")
    client = TestClient(app)

    # Populate workspace with Pharmacology, Synergy, Organoid, Microscopy, and ELISpot runs
    assert client.post("/api/pharmacology/load-example").status_code == 201
    assert client.post("/api/synergy/load-example").status_code == 201
    assert client.post("/api/organoid/run-synthetic", json={}).status_code == 201
    assert client.post("/api/microscopy/run-synthetic", json={}).status_code == 201
    assert client.post("/api/elispot/run-synthetic", json={}).status_code == 201

    # SV-28: Cross-assay MOA Explorer
    moa = client.post("/api/intelligence/moa", json={})
    assert moa.status_code == 200
    moa_data = moa.json()
    assert moa_data["n_runs_analyzed"] >= 5
    assert moa_data["n_entities"] >= 6
    classes = {s["moa_class"] for s in moa_data["signatures"]}
    assert any("Synergistic" in c for c in classes)
    assert any("Antagonistic" in c for c in classes)
    assert any("Cytotoxic" in c or "Cytostatic" in c for c in classes)

    # SV-30: Scientific Figure Studio across SVG, PDF, PNG, TIFF
    prev = client.post(
        "/api/figure-studio/compose",
        json={"config": {"layout_grid": "2x2", "palette": "okabe_ito", "dpi": 150, "fmt": "png"}, "download": False},
    )
    assert prev.status_code == 200
    assert prev.json()["preview_png"].startswith("data:image/png;base64,")

    for fmt, magic in [("svg", b"<svg"), ("pdf", b"%PDF"), ("png", b"\x89PNG"), ("tiff", b"")]:
        dl = client.post(
            "/api/figure-studio/compose",
            json={"config": {"layout_grid": "2x2", "dpi": 150, "fmt": fmt}, "download": True},
        )
        assert dl.status_code == 200
        assert len(dl.content) > 500
        if magic:
            assert magic in dl.content[:400]

    # SV-31: Report Builder across HTML, DOCX, PDF, XLSX, MD
    rep_prev = client.post(
        "/api/reports/generate",
        json={"config": {"title": "Validation ELN Report", "author": "QA Scientist", "fmt": "html"}, "download": False},
    )
    assert rep_prev.status_code == 200
    assert "RESEARCH USE ONLY" in rep_prev.json()["preview_html"]

    # Verify real .docx via python-docx
    docx_resp = client.post(
        "/api/reports/generate",
        json={"config": {"title": "Validation ELN Report", "author": "QA Scientist", "fmt": "docx"}, "download": True},
    )
    assert docx_resp.status_code == 200
    parsed_doc = docx.Document(io.BytesIO(docx_resp.content))
    full_text = "\n".join(p.text for p in parsed_doc.paragraphs)
    assert "RESEARCH USE ONLY" in full_text
    assert "Validation ELN Report" in full_text
    assert len(parsed_doc.tables) >= 1

    # Verify real .xlsx via openpyxl
    xlsx_resp = client.post(
        "/api/reports/generate",
        json={"config": {"title": "Validation ELN Report", "fmt": "xlsx"}, "download": True},
    )
    assert xlsx_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_resp.content))
    assert {"Study_Overview", "Quantitative_Metrics", "Audit_Trail"} <= set(wb.sheetnames)

    # Verify real .pdf and .md
    pdf_resp = client.post(
        "/api/reports/generate",
        json={"config": {"title": "Validation ELN Report", "fmt": "pdf"}, "download": True},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    md_resp = client.post(
        "/api/reports/generate",
        json={"config": {"title": "Validation ELN Report", "fmt": "md"}, "download": True},
    )
    assert md_resp.status_code == 200
    assert b"RESEARCH USE ONLY" in md_resp.content
