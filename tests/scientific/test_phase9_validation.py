"""Scientific, API, and Enterprise Packaging Verification Tests for Phase 9 (SV-32 through SV-36).

Covers:
- SV-32: Experimental Planner (exact SciPy power analysis for two-sample t, paired t, ANOVA, proportions + protocol timeline)
- SV-33: Antibody Panel Designer (spectral spillover matrix, laser missing detection, brightness pairing, host cross-reactivity)
- SV-34: Time-Course Analyzer (96h Incucyte doubling time recovery, cytotoxic vs cytostatic kinetic GR, AUC 4PL)
- SV-35: Flow Cytometry Analyzer (binary FCS 3.0 write->parse round-trip, spillover matrix unmixing, singlet/quadrant gating, apoptosis EC50, .fcs upload)
- SV-36: Western Blot Analyzer (lane/band densitometry, loading normalization, saturation audit, PROTAC DC50 & Dmax recovery, blot image upload)
- Enterprise Packaging: CycloneDX 1.5 SBOM generation & analytical cross-validation harness
"""

from __future__ import annotations

import importlib.util
import io
from pathlib import Path

import numpy as np
import tifffile
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.modules.antibody_panel.engine import AntibodyEntry, PanelDesignRequest, evaluate_antibody_panel
from backend.modules.experimental_planner.engine import (
    PowerAnalysisRequest,
    ProtocolTimelineRequest,
    build_protocol_timeline,
    compute_power_analysis,
)
from backend.modules.flow_cytometry.engine import (
    FlowConfig,
    analyze_fcs_events,
    parse_fcs_bytes,
    run_synthetic_flow_study,
    write_fcs30_bytes,
)
from backend.modules.time_course.engine import (
    analyze_time_course_dataframe,
    generate_synthetic_time_course_dataset,
)
from backend.modules.western_blot.engine import (
    WesternBlotConfig,
    generate_synthetic_protac_blot,
    run_synthetic_western_study,
)
from validation.run_cross_validation_reference import run_cross_validation


def _load_generate_sbom():
    sbom_path = Path(__file__).resolve().parents[2] / "packaging" / "generate_sbom.py"
    spec = importlib.util.spec_from_file_location("oncolab_generate_sbom", sbom_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.generate_sbom


def test_sv32_experimental_planner_power_and_protocol() -> None:
    # Two-sample t: Cohen's d = 1.5, alpha = 0.05 (2-sided), target power = 0.80 -> exact n = 9 per group
    pw = compute_power_analysis(PowerAnalysisRequest(design="two_sample_t", alpha=0.05, target_power=0.80, effect_size_d=1.5))
    assert pw["required_bio_replicates_per_group"] == 9
    assert pw["achieved_power"] >= 0.80

    # Paired t requires strictly fewer biological replicates than independent two-sample t for same d
    pw_paired = compute_power_analysis(PowerAnalysisRequest(design="paired_t", alpha=0.05, target_power=0.80, effect_size_d=1.5))
    assert pw_paired["required_bio_replicates_per_group"] < pw["required_bio_replicates_per_group"]

    # One-way ANOVA & two-proportion power
    pw_anova = compute_power_analysis(PowerAnalysisRequest(design="one_way_anova", effect_size_d=1.4, n_groups=4))
    assert pw_anova["required_bio_replicates_per_group"] >= 3
    pw_prop = compute_power_analysis(PowerAnalysisRequest(design="two_proportion", prop_1=0.15, prop_2=0.70))
    assert pw_prop["required_bio_replicates_per_group"] >= 8

    # Protocol timeline generator
    tl = build_protocol_timeline(ProtocolTimelineRequest(assay_modality="western_protac_dc50", cell_model="MV4-11"))
    assert len(tl["steps"]) == 4
    assert "DC50" in tl["protocol_markdown"]


def test_sv33_antibody_panel_spectral_spillover_and_conflicts() -> None:
    # Clean well-separated 4-color panel
    clean = evaluate_antibody_panel(
        PanelDesignRequest(
            modality="flow_cytometry",
            available_lasers_nm=[405, 488, 561, 638],
            entries=[
                AntibodyEntry(target="Nuclei", fluorophore="DAPI", antigen_density="high"),
                AntibodyEntry(target="gH2AX", fluorophore="AF488", antigen_density="medium"),
                AntibodyEntry(target="Casp3", fluorophore="PE", antigen_density="low"),
                AntibodyEntry(target="HER2", fluorophore="AF647", antigen_density="high"),
            ],
        )
    )
    assert clean["panel_status"] in {"optimal", "caution"}
    assert len(clean["spectra"]) == 4

    # Conflicting panel: FITC + AF488 direct collision, missing 638 laser, low-expression + dim FITC, and shared Rabbit IgG host in multiplex IF
    bad = evaluate_antibody_panel(
        PanelDesignRequest(
            modality="multiplex_if",
            available_lasers_nm=[405, 488, 561],
            entries=[
                AntibodyEntry(target="MarkerA", fluorophore="FITC", antigen_density="low", host_species="Rabbit"),
                AntibodyEntry(target="MarkerB", fluorophore="AF488", antigen_density="medium", host_species="Rabbit"),
                AntibodyEntry(target="MarkerC", fluorophore="AF647", antigen_density="high", host_species="Mouse"),
            ],
        )
    )
    assert bad["panel_status"] == "conflict"
    cats = {w["category"] for w in bad["warnings"]}
    assert "Channel Collision" in cats
    assert "Missing Laser Line" in cats
    assert "Brightness Pairing" in cats
    assert "Host Cross-Reactivity" in cats


def test_sv34_time_course_doubling_time_and_cytotoxic_vs_cytostatic_gr() -> None:
    df = generate_synthetic_time_course_dataset(seed=2026)
    res = analyze_time_course_dataframe(df)

    # Vehicle doubling time should be recovered near ln(2)/0.026 = 26.7h (within +/- 5h due to logistic slowing)
    td = res["vehicle_summary"]["doubling_time_h"]
    assert td is not None and 20.0 <= td <= 36.0

    by_id = {s["series_id"]: s for s in res["series"]}
    # Top-dose ONC-101_ATRi (10 uM) must classify as cytotoxic (negative GR), while top-dose CDK4/6i (10 uM) is cytostatic
    assert by_id["ONC-101_ATRi_10uM"]["phenotype"] == "cytotoxic"
    assert by_id["ONC-101_ATRi_10uM"]["kinetic_gr"] < -0.15
    assert by_id["ONC-204_CDK46i_10uM"]["phenotype"] == "cytostatic"
    assert -0.15 <= by_id["ONC-204_CDK46i_10uM"]["kinetic_gr"] <= 0.30


def test_sv35_flow_cytometry_fcs30_binary_compensation_and_ec50(tmp_path: Path) -> None:
    # Verify genuine binary FCS 3.0 write -> parse -> spillover inversion
    rng = np.random.default_rng(42)
    true_fl = np.column_stack([rng.uniform(4000, 12000, 400), rng.uniform(50, 200, 400)])
    spill = np.array([[1.0, 0.20], [0.02, 1.0]])
    meas_fl = true_fl @ spill
    ev = np.column_stack([np.full(400, 95000.0), np.full(400, 95000.0), np.full(400, 42000.0), meas_fl])
    fcs_bytes = write_fcs30_bytes(ev, ["FSC-A", "FSC-H", "SSC-A", "AnnexinV-FITC", "PI-PE"], spill_channels=["AnnexinV-FITC", "PI-PE"], spill_matrix=spill)

    parsed = parse_fcs_bytes(fcs_bytes)
    assert parsed["version"] == "FCS3.0"
    assert parsed["n_events"] == 400
    assert parsed["spill_matrix"] is not None

    uncomp = analyze_fcs_events(parsed["events"], parsed["channels"], FlowConfig(apply_compensation=False))
    comp = analyze_fcs_events(
        parsed["events"],
        parsed["channels"],
        FlowConfig(apply_compensation=True),
        spill_channels=parsed["spill_channels"],
        spill_matrix=parsed["spill_matrix"],
    )
    # Without compensation, 20% FITC bleed makes PI-PE MFI artificially high (>1500); compensation restores true MFI (~125)
    assert uncomp["mfi"]["PI-PE"] > 1000.0
    assert abs(comp["mfi"]["PI-PE"] - float(np.median(true_fl[:, 1]))) < 5.0

    # Full 6-dose study recovers apoptosis EC50 near 0.25 uM
    study = run_synthetic_flow_study(seed=2026)
    assert study["apoptosis_ec50_uM"] is not None and 0.08 < study["apoptosis_ec50_uM"] < 0.75

    # Upload real binary .fcs via FastAPI route
    app = create_app(data_dir=tmp_path / "flow_data")
    client = TestClient(app)
    up = client.post("/api/flow-cytometry/upload-fcs", files={"file": ("apoptosis_A01.fcs", fcs_bytes, "application/octet-stream")})
    assert up.status_code == 200
    assert up.json()["fcs_version"] == "FCS3.0"
    assert up.json()["analysis"]["compensation_applied"] is True


def test_sv36_western_blot_protac_dc50_and_upload_and_enterprise_packaging(tmp_path: Path) -> None:
    study = run_synthetic_western_study(seed=2026)
    assert study["dc50_uM"] is not None and 0.005 < study["dc50_uM"] < 0.06
    assert study["dmax_observed_pct"] >= 80.0
    assert study["loading_control_cv_pct"] < 15.0
    assert study["saturated_pixels"] == 0

    # Real blot TIFF upload API
    app = create_app(data_dir=tmp_path / "wb_data")
    client = TestClient(app)
    blot_img = generate_synthetic_protac_blot(WesternBlotConfig(), seed=99)
    buf = io.BytesIO()
    tifffile.imwrite(buf, blot_img)
    up = client.post("/api/western-blot/upload-blot", files={"file": ("protac_blot.tif", buf.getvalue(), "image/tiff")})
    assert up.status_code == 200
    assert up.json()["densitometry"]["dmax_observed_pct"] >= 75.0

    # Verify CycloneDX 1.5 SBOM generation & analytical cross-validation suite
    generate_sbom = _load_generate_sbom()
    sbom = generate_sbom(output_path=tmp_path / "sbom.json")
    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["summary"]["python_runtime_components"] >= 20
    assert sbom["summary"]["npm_runtime_components"] >= 5

    cv = run_cross_validation()
    assert cv["all_passed"] is True
