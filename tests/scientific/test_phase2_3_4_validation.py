"""Scientific ground-truth & API verification tests for Phase 2 (Plate Designer, Lab Calculator),
Phase 3 (Drug Synergy, Longitudinal Assay QC), and Phase 4 (Single-Cell Phenotyping Studio)."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.modules.assay_qc.engine import analyze_cross_plate_qc
from backend.modules.lab_calculator.engine import (
    calc_antibody_dilution,
    calc_cell_seeding,
    calc_compound_dispensing,
    calc_doubling_time,
    calc_master_mix,
    calc_molarity,
    calc_serial_dilution,
)
from backend.modules.plate_designer.engine import (
    apply_combination_matrix,
    apply_control_block,
    apply_serial_dilution,
    create_blank_plate,
    export_liquid_handler_worklist,
    randomize_plate_treatments,
    validate_plate_design,
)
from backend.modules.plate_designer.models import (
    CombinationMatrixSpec,
    ControlBlockSpec,
    RandomizeSpec,
    SerialDilutionSpec,
)
from backend.modules.single_cell.engine import (
    Gate2D,
    SingleCellConfig,
    analyze_single_cell_dataset,
    detect_single_cell_source_format,
    generate_synthetic_single_cell_dataset,
)
from backend.modules.synergy.engine import analyze_drug_combination, generate_synthetic_synergy_dataset
from backend.modules.synergy.models import SynergyConfig


def test_phase2_smart_plate_designer_formats_dmso_randomization_and_worklists() -> None:
    # 1536-well format check
    p1536 = create_blank_plate(plate_format=1536, plate_id="HTS_1536")
    assert len(p1536.wells) == 1536
    assert p1536.wells[-1].well == "AF48"

    # 96-well design with serial dilution, controls, randomization, and DMSO limit detection
    plate = create_blank_plate(plate_format=96, plate_id="ONC_P1", well_volume_uL=100.0, target_dmso_pct=0.5)
    plate = apply_control_block(plate, ControlBlockSpec(control_type="vehicle", cols=[0]))
    plate = apply_control_block(plate, ControlBlockSpec(control_type="positive", cols=[11]))
    # 100 uM from 10 mM stock => 1.0% DMSO, MUST trigger DMSO alert (> 0.5%)!
    plate = apply_serial_dilution(
        plate,
        SerialDilutionSpec(
            compound="ONC-101",
            start_row=0,
            start_col=2,
            top_concentration=100.0,
            fold_dilution=3.0,
            n_points=8,
            n_replicates=2,
            stock_conc_mM=10.0,
        ),
    )
    val = validate_plate_design(plate, cells_per_well=2500, overage_pct=15.0, max_dmso_pct=0.5)
    assert val["dmso_check"]["passed"] is False
    assert val["dmso_check"]["max_observed_pct"] == 1.0
    assert len(val["dmso_check"]["exceeding_wells"]) == 2  # 2 reps at 100 uM

    # Deterministic randomization preserves controls in Col 1 and Col 12
    before_ctrl = [(w.well, w.control_type) for w in plate.wells if w.control_type in {"vehicle", "positive"}]
    rand_plate = randomize_plate_treatments(plate, RandomizeSpec(seed=42, preserve_controls=True))
    after_ctrl = [(w.well, w.control_type) for w in rand_plate.wells if w.control_type in {"vehicle", "positive"}]
    assert before_ctrl == after_ctrl

    # Echo acoustic picklist export (2.5 nL increments)
    echo_csv = export_liquid_handler_worklist(rand_plate, adapter="echo_acoustic").decode("utf-8")
    assert "Source Plate Name" in echo_csv
    assert "DMSO_Backfill" in echo_csv

    # Combination matrix placement
    p_combo = create_blank_plate(plate_format=96, plate_id="SYN_P1")
    p_combo = apply_combination_matrix(p_combo, CombinationMatrixSpec(drug_a="Olaparib", drug_b="ATRi"))
    assert any(w.compound == "Olaparib" and w.compound_b == "ATRi" for w in p_combo.wells)


def test_phase2_laboratory_calculator_analytical_accuracy() -> None:
    # Molarity: 10 mM in 1 mL of MW 434.46 g/mol = 4.3446 mg
    m = calc_molarity(molecular_weight_g_mol=434.46, volume_value=1.0, volume_unit="mL", concentration_value=10.0, concentration_unit="mM")
    assert math.isclose(m["mass_value"], 4.3446, rel_tol=1e-6)
    # Solve back for volume
    v = calc_molarity(molecular_weight_g_mol=434.46, mass_value=4.3446, mass_unit="mg", concentration_value=10.0, concentration_unit="mM")
    assert math.isclose(v["volume_value"], 1.0, rel_tol=1e-6)

    # Serial dilution: 10 mM -> 30 uM (0.3% DMSO <= 0.5%)
    sd = calc_serial_dilution(stock_conc=10.0, stock_unit="mM", top_conc=30.0, top_unit="uM", fold_factor=3.0, n_points=8)
    assert sd["dmso_within_limit"] is True
    assert math.isclose(sd["top_dmso_pct"], 0.3, rel_tol=1e-6)
    assert len(sd["steps"]) == 8

    # Cell seeding: 100 wells * 100 uL * 1.15 = 11.5 mL total
    cs = calc_cell_seeding(current_density_per_mL=500000, target_cells_per_well=2500, n_wells=100, volume_per_well_uL=100, overage_pct=15)
    assert cs["feasible"] is True
    assert math.isclose(cs["total_suspension_mL"], 11.5, rel_tol=1e-6)

    # Doubling time: exact 24.0 h doubling across 0, 24, 48, 72 h
    dt = calc_doubling_time(times_hours=[0, 24, 48, 72], cell_counts=[10000, 20000, 40000, 80000])
    assert dt["growth_detected"] is True
    assert math.isclose(dt["doubling_time_hours"], 24.0, rel_tol=1e-4)
    assert dt["r_squared"] > 0.9999

    # Non-growing cells guardrail
    dt_ng = calc_doubling_time(times_hours=[0, 48], cell_counts=[50000, 45000])
    assert dt_ng["growth_detected"] is False
    assert dt_ng["doubling_time_hours"] is None

    # Master mix, antibody, compound dispensing
    mm = calc_master_mix(n_reactions=100, overage_pct=10, components=[{"name": "Buffer", "volume_per_rxn_uL": 10.0}])
    assert math.isclose(mm["total_master_mix_uL"], 1100.0, rel_tol=1e-6)

    ab = calc_antibody_dilution(total_volume_uL=1000.0, antibodies=[{"name": "Ab1", "mode": "ratio", "dilution_factor": 500}])
    assert math.isclose(ab["antibody_volume_uL"] if "antibody_volume_uL" in ab else ab["antibodies"][0]["antibody_volume_uL"], 2.0, rel_tol=1e-6)
    assert math.isclose(ab["blocking_buffer_volume_uL"], 998.0, rel_tol=1e-6)

    cd = calc_compound_dispensing(stock_conc_mM=10.0, target_concs_uM=[30.0, 10.0, 0.0], well_volume_uL=100.0, target_dmso_pct=0.5)
    assert math.isclose(cd["schedule"][0]["drug_dispense_nL"], 300.0, rel_tol=1e-6)
    assert math.isclose(cd["schedule"][0]["dmso_backfill_nL"], 200.0, rel_tol=1e-6)
    assert math.isclose(cd["schedule"][2]["dmso_backfill_nL"], 500.0, rel_tol=1e-6)


def test_phase3_synergy_bliss_loewe_hsa_zip_ground_truth() -> None:
    df = generate_synthetic_synergy_dataset(seed=2026)
    res = analyze_drug_combination(df, SynergyConfig(response_mode="viability_pct"))
    by_pair = {p["drug_a"] + "+" + p["drug_b"]: p for p in res["pairs"]}

    # 1. Strongly synergistic pair: Olaparib + ATRi_ONC101
    syn = by_pair["Olaparib+ATRi_ONC101"]
    assert syn["models"]["bliss"]["summary"]["classification"] == "synergistic"
    assert syn["models"]["bliss"]["summary"]["mean_score"] > 10.0
    assert syn["models"]["hsa"]["summary"]["mean_score"] > 10.0
    assert syn["models"]["loewe"]["summary"]["mean_score"] > 10.0
    assert syn["models"]["zip"]["summary"]["mean_score"] > 10.0
    assert syn["replicate_consistency"]["mean_inter_replicate_pearson_r"] > 0.95

    # 2. Sham self-combination control MUST satisfy Loewe additivity (~0)
    sham = by_pair["Olaparib+Olaparib_Sham"]
    assert sham["models"]["loewe"]["summary"]["classification"] == "additive"
    assert abs(sham["models"]["loewe"]["summary"]["mean_score"]) < 4.0

    # 3. Antagonistic pair: CDK46i + Paclitaxel
    ant = by_pair["CDK46i_ONC204+Paclitaxel"]
    assert ant["models"]["bliss"]["summary"]["classification"] == "antagonistic"
    assert ant["models"]["bliss"]["summary"]["mean_score"] < -10.0
    assert ant["models"]["zip"]["summary"]["mean_score"] < -10.0


def test_phase3_cross_plate_longitudinal_qc_drift_and_batch_detection() -> None:
    rng = np.random.default_rng(77)
    rows = []
    # 6 plates with monotonic downward vehicle signal drift across plates + batch jump on Batch_2
    for p_idx in range(6):
        pid = f"Plate_{p_idx + 1:02d}"
        batch = "Batch_1" if p_idx < 3 else "Batch_2"
        veh_base = 100000.0 - p_idx * 9000.0 - (12000.0 if batch == "Batch_2" else 0.0)
        for r in range(8):
            rows.append(
                {
                    "plate_id": pid,
                    "well": f"{chr(65 + r)}01",
                    "compound": "DMSO",
                    "concentration": 0.0,
                    "concentration_unit": "uM",
                    "control_type": "vehicle",
                    "batch": batch,
                    "response": float(rng.normal(veh_base, 1200.0)),
                }
            )
            rows.append(
                {
                    "plate_id": pid,
                    "well": f"{chr(65 + r)}12",
                    "compound": "Staurosporine",
                    "concentration": 10.0,
                    "concentration_unit": "uM",
                    "control_type": "positive",
                    "batch": batch,
                    "response": float(rng.normal(2500.0, 200.0)),
                }
            )
    mapping = {
        "plate_id": "plate_id",
        "well": "well",
        "compound": "compound",
        "concentration": "concentration",
        "concentration_unit": "concentration_unit",
        "control_type": "control_type",
        "batch": "batch",
        "response": "response",
    }
    qc = analyze_cross_plate_qc(pd.DataFrame(rows), mapping, subtract_blank=False)
    assert qc["historical_summary"]["total_plates"] == 6
    assert qc["control_charts"]["vehicle_drift"]["drift_detected"] is True
    assert qc["control_charts"]["vehicle_drift"]["spearman_rho"] < -0.9
    assert qc["batch_variability"]["significant_batch_shift"] is True


def test_phase4_single_cell_phenotyping_gating_cell_cycle_and_bio_replicate_pharmacology() -> None:
    assert detect_single_cell_source_format(["Metadata_Well", "Intensity_IntegratedIntensity_DNA", "AreaShape_Area"]) == "cellprofiler"
    assert detect_single_cell_source_format(["Row", "Column", "Nuclei Selected - Intensity Nucleus DAPI Mean"]) == "harmony"
    assert detect_single_cell_source_format(["Well Name", "Nuclei - Intensity Mean"]) == "in_carta"

    sc_df = generate_synthetic_single_cell_dataset(n_cells_per_well=180, seed=2026).to_pandas()
    cfg = SingleCellConfig(
        embedding_method="diffusion_manifold",
        clustering_method="kmeans",
        n_clusters=4,
        max_embedding_cells=1000,
        gates=[Gate2D(name="High_gH2AX", x_feature="dna_integrated_intensity", y_feature="gamma_h2ax_intensity", y_min=500.0)],
        pharmacology_target="pct_sub_g1",
    )
    res = analyze_single_cell_dataset(sc_df, cfg)
    assert res["total_cells"] == len(sc_df)
    assert res["clustering"]["silhouette_score"] is not None and res["clustering"]["silhouette_score"] > 0.15
    assert len(res["gates"]) == 1 and res["gates"][0]["n_gated_cells"] > 0

    # Vehicle-calibrated 2N peak near 1000
    assert 850.0 <= res["cell_cycle"]["thresholds"]["g1_2n_peak"] <= 1150.0

    # Population pharmacology must recover Sub-G1 induction EC50 near 0.8 uM using biological replicates (not individual cells!)
    rank = res["population_pharmacology"]["ranking_table"][0]
    assert rank["n_bio_replicates"] == 3
    assert rank["relative_potency_status"] == "in_range"
    assert abs(math.log10(rank["relative_potency_value"]) - math.log10(0.8)) <= 0.25


def test_phase2_3_4_api_endpoints_integration(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "p234_data")
    client = TestClient(app)

    # Plate Designer -> Save to Project handoff
    proj = client.post("/api/projects", json={"name": "P234 Integration"}).json()["project"]
    lay = client.post("/api/plate-designer/create", json={"plate_format": 96, "plate_id": "P_HANDOFF"}).json()["layout"]
    lay = client.post("/api/plate-designer/controls", json={"layout": lay, "spec": {"control_type": "vehicle", "cols": [0]}}).json()["layout"]
    saved = client.post(
        "/api/plate-designer/save-to-project",
        json={"project_id": proj["id"], "layout": lay},
    )
    assert saved.status_code == 201
    assert saved.json()["dataset"]["dataset_type"] == "plate_map"

    # Synergy load-example API
    syn = client.post("/api/synergy/load-example")
    assert syn.status_code == 201
    assert len(syn.json()["results"]["pairs"]) == 3

    # Single-Cell load-example API
    sc = client.post("/api/single-cell/load-example")
    assert sc.status_code == 201
    assert sc.json()["results"]["total_cells"] > 4000
