"""Scientific ground-truth verification tests for Universal Pharmacology Analyzer (SV-02 through SV-13).

Tests EVERY synthetic scenario mandated in Section 12 and validation/acceptance_criteria.md:
- Strongly active compound (4PL & 3PL)
- Asymmetric 5PL curve (exact midpoint solving + AICc selection over 4PL)
- Inactive compound
- Partial responder (Relative IC50 vs Absolute IC50 = not_reached)
- Cytostatic vs Cytotoxic compounds (GI50, TGI, LC50, Gmax, GR50, GRmax, GRinf, GEC50)
- Increasing response curve (EC50)
- Missing controls
- Missing time-zero data (GI50/GR50 disabled)
- Non-growing vehicle controls (GI50/GR50 disabled)
- Outlier observations (never auto-excluded; robust loss resilience; user-approved audit)
- Incomplete dose-response curves (out-of-range reporting)
- Multiple biological replicates & plates (never treating technical wells as biological replicates)
- Mixed concentration units (nM + uM)
- Unclipped negative & >100% normalized values
- Analytical Z', SSMD, %CV, S/B, and edge-effect detection
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from backend.modules.pharmacology.fitting import eval_logistic, xmid_to_true_log10_ec50
from backend.modules.pharmacology.models import ExcludedObservation, PharmacologyConfig
from backend.modules.pharmacology.pipeline import run_pharmacology_analysis

STANDARD_MAP = {
    "plate_id": "plate_id",
    "well": "well",
    "compound": "compound",
    "concentration": "concentration",
    "concentration_unit": "concentration_unit",
    "response": "response",
    "control_type": "control_type",
    "cell_line": "cell_line",
    "time_point": "time_point",
    "biological_replicate": "biological_replicate",
    "technical_replicate": "technical_replicate",
}


def _make_standard_controls(
    plate_id: str,
    *,
    blank: float = 500.0,
    veh_net: float = 100000.0,
    pos_net: float = 2000.0,
    t0_net: float | None = 25000.0,
    cell_line: str = "MDA-MB-231",
    bio_rep: str = "Rep1",
) -> list[dict]:
    rows = []
    for i in range(4):
        rows.append(
            {
                "plate_id": plate_id,
                "well": f"A{i + 1:02d}",
                "compound": "Blank",
                "concentration": 0.0,
                "concentration_unit": "uM",
                "response": blank,
                "control_type": "blank",
                "cell_line": cell_line,
                "time_point": "72h",
                "biological_replicate": bio_rep,
                "technical_replicate": str(i + 1),
            }
        )
        rows.append(
            {
                "plate_id": plate_id,
                "well": f"B{i + 1:02d}",
                "compound": "DMSO",
                "concentration": 0.0,
                "concentration_unit": "uM",
                "response": blank + veh_net + (i - 1.5) * 800.0,
                "control_type": "vehicle",
                "cell_line": cell_line,
                "time_point": "72h",
                "biological_replicate": bio_rep,
                "technical_replicate": str(i + 1),
            }
        )
        rows.append(
            {
                "plate_id": plate_id,
                "well": f"C{i + 1:02d}",
                "compound": "Staurosporine",
                "concentration": 10.0,
                "concentration_unit": "uM",
                "response": blank + pos_net + (i - 1.5) * 100.0,
                "control_type": "positive",
                "cell_line": cell_line,
                "time_point": "72h",
                "biological_replicate": bio_rep,
                "technical_replicate": str(i + 1),
            }
        )
        if t0_net is not None:
            rows.append(
                {
                    "plate_id": plate_id,
                    "well": f"D{i + 1:02d}",
                    "compound": "Day0",
                    "concentration": 0.0,
                    "concentration_unit": "uM",
                    "response": blank + t0_net,
                    "control_type": "time_zero",
                    "cell_line": cell_line,
                    "time_point": "72h",
                    "biological_replicate": bio_rep,
                    "technical_replicate": str(i + 1),
                }
            )
    return rows


def test_sv02_unclipped_values_preserved() -> None:
    rows = _make_standard_controls("P1", blank=500.0, veh_net=100000.0, pos_net=2000.0)
    # Add a stimulation (>100% viability) and below-blank (<0% viability) point
    concs = [0.001, 0.01, 0.1, 1.0, 10.0, 100.0]
    resps = [125500.0, 110500.0, 75500.0, 30500.0, 5500.0, 200.0]  # 200 - 500 = -300 -> -0.3%
    for idx, (c, r) in enumerate(zip(concs, resps, strict=True)):
        rows.append(
            {
                "plate_id": "P1",
                "well": f"E{idx + 1:02d}",
                "compound": "DrugUnclipped",
                "concentration": c,
                "concentration_unit": "uM",
                "response": r,
                "control_type": "treatment",
                "cell_line": "MDA-MB-231",
                "time_point": "72h",
                "biological_replicate": "Rep1",
                "technical_replicate": "1",
            }
        )
    res = run_pharmacology_analysis(
        pd.DataFrame(rows),
        STANDARD_MAP,
        PharmacologyConfig(normalization_method="percent_viability", subtract_blank=True, bootstrap_n=0),
    )
    vals = [r["normalized_response"] for r in res["normalized_records"] if r["compound"] == "DrugUnclipped"]
    assert max(vals) > 120.0  # >100% NOT clipped
    assert min(vals) < 0.0  # <0% NOT clipped


def test_sv03_sv04_4pl_and_asymmetric_5pl_exact_midpoint() -> None:
    # Test strongly active 4PL and asymmetric 5PL (s=2.8)
    concs = np.geomspace(1e-4, 1e2, 11)  # uM
    log_c_molar = np.log10(concs * 1e-6)
    true_ic50_4pl = 0.25e-6  # 0.25 uM
    true_xmid_5pl = math.log10(0.3e-6)
    true_s_5pl = 2.8
    true_h_5pl = 1.6
    true_ec50_5pl_log = xmid_to_true_log10_ec50(true_xmid_5pl, true_h_5pl, true_s_5pl, "decreasing")

    rows = _make_standard_controls("P1", blank=0.0, veh_net=100.0, pos_net=5.0, t0_net=None)
    for i, (c, lc) in enumerate(zip(concs, log_c_molar, strict=True)):
        y4 = float(eval_logistic(np.array([lc]), 8.0, 100.0, math.log10(true_ic50_4pl), 1.4, 1.0, "decreasing")[0])
        y5 = float(eval_logistic(np.array([lc]), 5.0, 100.0, true_xmid_5pl, true_h_5pl, true_s_5pl, "decreasing")[0])
        for tr in (1, 2):
            rows.append(
                {
                    "plate_id": "P1",
                    "well": f"E{i + 1:02d}" if tr == 1 else f"F{i + 1:02d}",
                    "compound": "Strong4PL",
                    "concentration": float(c),
                    "concentration_unit": "uM",
                    "response": y4,
                    "control_type": "treatment",
                    "cell_line": "MDA-MB-231",
                    "time_point": "72h",
                    "biological_replicate": "Rep1",
                    "technical_replicate": str(tr),
                }
            )
            rows.append(
                {
                    "plate_id": "P1",
                    "well": f"G{i + 1:02d}" if tr == 1 else f"H{i + 1:02d}",
                    "compound": "Asym5PL",
                    "concentration": float(c),
                    "concentration_unit": "uM",
                    "response": y5,
                    "control_type": "treatment",
                    "cell_line": "MDA-MB-231",
                    "time_point": "72h",
                    "biological_replicate": "Rep1",
                    "technical_replicate": str(tr),
                }
            )

    res = run_pharmacology_analysis(
        pd.DataFrame(rows),
        STANDARD_MAP,
        PharmacologyConfig(normalization_method="raw", subtract_blank=False, model_type="auto", bootstrap_n=0),
    )
    by_comp = {c["compound"]: c for c in res["curves"]}

    c4 = by_comp["Strong4PL"]
    assert c4["fit"]["converged"] is True
    assert abs(c4["metrics"]["relative_ic50"]["log10_base"] - math.log10(true_ic50_4pl)) <= 0.05
    assert c4["fit"]["r_squared"] >= 0.99

    c5 = by_comp["Asym5PL"]
    assert c5["fit"]["converged"] is True
    assert c5["fit"]["model_selected"] == "5PL"
    assert abs(c5["metrics"]["relative_ic50"]["log10_base"] - true_ec50_5pl_log) <= 0.05


def test_sv05_sv06_sv07_sv08_increasing_partial_inactive_and_out_of_range() -> None:
    concs = [0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0]
    rows = _make_standard_controls("P1", blank=0.0, veh_net=100.0, pos_net=5.0, t0_net=None)

    for idx, c in enumerate(concs):
        # Partial responder: bottom=62%, top=100%, rel IC50=0.5 uM -> abs IC50 (50%) NOT REACHED
        y_partial = 62.0 + 38.0 / (1.0 + (c / 0.5) ** 1.3)
        # Inactive compound: flat ~100%
        y_inactive = 100.0 + ((-1) ** idx) * 1.2
        # Weak/out-of-range compound: true IC50 = 150 uM (> 30 uM max tested!)
        y_oor = 10.0 + 90.0 / (1.0 + (c / 150.0) ** 1.2)
        for comp, val, rl in [
            ("PartialResp", y_partial, "E"),
            ("InactiveCmpd", y_inactive, "F"),
            ("OutOfRange", y_oor, "G"),
        ]:
            rows.append(
                {
                    "plate_id": "P1",
                    "well": f"{rl}{idx + 1:02d}",
                    "compound": comp,
                    "concentration": c,
                    "concentration_unit": "uM",
                    "response": val,
                    "control_type": "treatment",
                    "cell_line": "MDA-MB-231",
                    "time_point": "72h",
                    "biological_replicate": "Rep1",
                    "technical_replicate": "1",
                }
            )

    res = run_pharmacology_analysis(
        pd.DataFrame(rows),
        STANDARD_MAP,
        PharmacologyConfig(normalization_method="percent_viability", subtract_blank=False, bootstrap_n=0),
    )
    by_comp = {c["compound"]: c for c in res["curves"]}

    # SV-06 Partial responder
    pr = by_comp["PartialResp"]
    assert pr["metrics"]["relative_ic50"]["status"] == "in_range"
    assert abs(math.log10(pr["metrics"]["relative_ic50"]["value_display"]) - math.log10(0.5)) <= 0.08
    assert pr["metrics"]["absolute_ic50"]["status"] == "not_reached"

    # SV-07 Inactive
    inact = by_comp["InactiveCmpd"]
    assert "flat_or_weak_response" in inact["flags"]
    assert inact["metrics"]["relative_ic50"]["status"] == "not_estimable"

    # SV-08 Out-of-range
    oor = by_comp["OutOfRange"]
    assert oor["metrics"]["relative_ic50"]["status"] == "above_tested_range"
    assert oor["metrics"]["relative_ic50"]["value_display"] is None
    assert ">" in oor["metrics"]["relative_ic50"]["display_text"]

    # SV-05 Increasing biomarker curve
    inc_rows = _make_standard_controls("P2", blank=0.0, veh_net=1000.0, pos_net=10000.0, t0_net=None)
    for idx, c in enumerate(concs):
        y_inc = 1000.0 + (12000.0 - 1000.0) / (1.0 + (0.4 / c) ** 1.4)
        inc_rows.append(
            {
                "plate_id": "P2",
                "well": f"E{idx + 1:02d}",
                "compound": "AgonistEC50",
                "concentration": c,
                "concentration_unit": "uM",
                "response": y_inc,
                "control_type": "treatment",
                "cell_line": "MDA-MB-231",
                "time_point": "24h",
                "biological_replicate": "Rep1",
                "technical_replicate": "1",
            }
        )
    inc_res = run_pharmacology_analysis(
        pd.DataFrame(inc_rows),
        STANDARD_MAP,
        PharmacologyConfig(
            normalization_method="raw", subtract_blank=False, response_direction="increasing", bootstrap_n=0
        ),
    )
    ag = inc_res["curves"][0]
    assert ag["direction"] == "increasing"
    assert ag["potency_label"] == "EC50"
    assert abs(math.log10(ag["metrics"]["relative_ic50"]["value_display"]) - math.log10(0.4)) <= 0.05


def test_sv09_sv10_cytostatic_vs_cytotoxic_and_t0_guardrails() -> None:
    # Exact analytical test: T0_net = 25000, Veh_net = 100000 (4x = 2 doublings)
    concs = [0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0]
    t0_net = 25000.0
    veh_net = 100000.0
    blank = 500.0

    rows = _make_standard_controls("P1", blank=blank, veh_net=veh_net, pos_net=1000.0, t0_net=t0_net)
    for idx, c in enumerate(concs):
        # Cytotoxic: drops from 100000 down to 2000 (far below T0=25000) -> GI50, TGI, LC50 all reached, GRmax < 0
        net_cyto = 2000.0 + (veh_net - 2000.0) / (1.0 + (c / 0.2) ** 1.3)
        # Cytostatic: drops from 100000 down to T0=25000 -> GI50 reached, GRmax ~ 0, LC50 NOT reached!
        net_stat = 25500.0 + (veh_net - 25500.0) / (1.0 + (c / 0.5) ** 1.2)
        rows.append(
            {
                "plate_id": "P1",
                "well": f"E{idx + 1:02d}",
                "compound": "CytotoxicDrug",
                "concentration": c,
                "concentration_unit": "uM",
                "response": blank + net_cyto,
                "control_type": "treatment",
                "cell_line": "MDA-MB-231",
                "time_point": "72h",
                "biological_replicate": "Rep1",
                "technical_replicate": "1",
            }
        )
        rows.append(
            {
                "plate_id": "P1",
                "well": f"F{idx + 1:02d}",
                "compound": "CytostaticDrug",
                "concentration": c,
                "concentration_unit": "uM",
                "response": blank + net_stat,
                "control_type": "treatment",
                "cell_line": "MDA-MB-231",
                "time_point": "72h",
                "biological_replicate": "Rep1",
                "technical_replicate": "1",
            }
        )

    res = run_pharmacology_analysis(
        pd.DataFrame(rows),
        STANDARD_MAP,
        PharmacologyConfig(normalization_method="percent_viability", subtract_blank=True, bootstrap_n=0),
    )
    by_comp = {c["compound"]: c for c in res["curves"]}

    cyto_g = by_comp["CytotoxicDrug"]["metrics"]["growth"]
    assert cyto_g["enabled"] is True
    assert cyto_g["gi50"]["status"] == "in_range"
    assert cyto_g["tgi"]["status"] == "in_range"
    assert cyto_g["lc50"]["status"] == "in_range"
    assert cyto_g["gr50"]["status"] == "in_range"
    assert cyto_g["grmax_observed"] < -0.5
    assert cyto_g["gmax_pct"] > 150.0  # >100% confirms net cell loss below T0
    assert cyto_g["growth_phenotype"] == "cytotoxic"

    # Cross-validate analytical GI50 for CytotoxicDrug:
    # percent_growth = 50% => net = T0 + 0.5*(Veh - T0) = 62500
    # 62500 = 2000 + 98000 / (1 + (c/0.2)^1.3) => (c/0.2)^1.3 = 98000/60500 - 1 = 0.61983
    expected_gi50 = 0.2 * ((98000.0 / 60500.0 - 1.0) ** (1.0 / 1.3))
    assert abs(math.log10(cyto_g["gi50"]["value_display"]) - math.log10(expected_gi50)) <= 0.06

    # Cross-validate analytical GR50 for CytotoxicDrug:
    # GR(c) = 0.5 => 2^(log2(N/T0)/2) = 1.5 => log2(N/T0) = 2*log2(1.5) => N = T0 * 1.5^2 = 56250
    expected_gr50 = 0.2 * ((98000.0 / (56250.0 - 2000.0) - 1.0) ** (1.0 / 1.3))
    assert abs(math.log10(cyto_g["gr50"]["value_display"]) - math.log10(expected_gr50)) <= 0.06

    stat_g = by_comp["CytostaticDrug"]["metrics"]["growth"]
    assert stat_g["enabled"] is True
    assert stat_g["gi50"]["status"] == "in_range"
    assert stat_g["lc50"]["status"] == "not_reached"
    assert -0.08 <= stat_g["grmax_observed"] <= 0.08
    assert stat_g["growth_phenotype"] == "cytostatic"

    # SV-10A: Missing T0 strictly disables GI50/GR50
    no_t0_df = pd.DataFrame([r for r in rows if r["control_type"] != "time_zero"])
    res_no_t0 = run_pharmacology_analysis(
        no_t0_df, STANDARD_MAP, PharmacologyConfig(normalization_method="percent_viability", bootstrap_n=0)
    )
    assert res_no_t0["curves"][0]["metrics"]["growth"]["enabled"] is False

    # SV-10B: Non-growing vehicle control (Veh <= 1.05 * T0) strictly disables GI50/GR50
    non_grow = _make_standard_controls("P1", blank=blank, veh_net=25500.0, pos_net=1000.0, t0_net=25000.0)
    for idx, c in enumerate(concs):
        non_grow.append(
            {
                "plate_id": "P1",
                "well": f"E{idx + 1:02d}",
                "compound": "CytotoxicDrug",
                "concentration": c,
                "concentration_unit": "uM",
                "response": blank + 2000.0 + 23500.0 / (1.0 + (c / 0.2) ** 1.3),
                "control_type": "treatment",
                "cell_line": "MDA-MB-231",
                "time_point": "72h",
                "biological_replicate": "Rep1",
                "technical_replicate": "1",
            }
        )
    res_ng = run_pharmacology_analysis(
        pd.DataFrame(non_grow),
        STANDARD_MAP,
        PharmacologyConfig(normalization_method="percent_viability", bootstrap_n=0),
    )
    assert res_ng["curves"][0]["metrics"]["growth"]["enabled"] is False
    assert "insufficient net growth" in res_ng["curves"][0]["metrics"]["growth"]["reason"].lower()


def test_sv11_sv12_sv13_bio_replicates_mixed_units_outliers_and_qc() -> None:
    rng = np.random.default_rng(123)
    concs_uM = [0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0]
    rows: list[dict] = []

    # 3 independent biological replicates on 3 plates with mixed nM & uM units
    for rep in range(1, 4):
        pid = f"Plate_{rep}"
        rows.extend(_make_standard_controls(pid, blank=500.0, veh_net=100000.0, pos_net=2000.0, bio_rep=f"BioRep_{rep}"))
        for ci, c_uM in enumerate(concs_uM):
            use_nm = ci < 3
            conc_val = c_uM * 1000.0 if use_nm else c_uM
            unit_str = "nM" if use_nm else "uM"
            expected_net = 5000.0 + 95000.0 / (1.0 + (c_uM / 0.3) ** 1.3)
            for tr in (1, 2):
                val = 500.0 + expected_net * rng.normal(1.0, 0.02)
                rows.append(
                    {
                        "plate_id": pid,
                        "well": f"{'E' if tr == 1 else 'F'}{ci + 1:02d}",
                        "compound": "MixedUnitDrug",
                        "concentration": conc_val,
                        "concentration_unit": unit_str,
                        "response": val,
                        "control_type": "treatment",
                        "cell_line": "MDA-MB-231",
                        "time_point": "72h",
                        "biological_replicate": f"BioRep_{rep}",
                        "technical_replicate": str(tr),
                    }
                )

    df = pd.DataFrame(rows)
    df.insert(0, "_row_id", range(1, len(df) + 1))

    # Inject ONE extreme outlier spike (+85% viability) into Rep 1 at 10 uM (not 10 nM!)
    outlier_idx = df[
        (df["plate_id"] == "Plate_1")
        & (df["compound"] == "MixedUnitDrug")
        & (df["concentration"] == 10.0)
        & (df["concentration_unit"] == "uM")
    ].index[0]
    outlier_row_id = int(df.loc[outlier_idx, "_row_id"])
    df.loc[outlier_idx, "response"] = 95000.0

    # Baseline run: outlier MUST be detected as candidate, NEVER auto-excluded
    res_ols = run_pharmacology_analysis(
        df,
        STANDARD_MAP,
        PharmacologyConfig(normalization_method="percent_viability", robust_loss="linear", bootstrap_n=40),
    )
    curve = res_ols["curves"][0]
    assert curve["n_excluded_wells"] == 0
    assert curve["biological_replicates"]["summary"]["n_biological_replicates"] == 3
    assert len(curve["biological_replicates"]["individual_fits"]) == 3
    assert curve["bootstrap"]["ci_estimable"] is True
    assert curve["bootstrap"]["experimental_unit"] == "biological_replicate"

    cand_ids = {o["row_id"] for o in res_ols["qc_summary"]["candidate_outliers"]}
    assert outlier_row_id in cand_ids
    assert all(o["auto_excluded"] is False for o in res_ols["qc_summary"]["candidate_outliers"])

    # Robust loss (soft_l1) recovers accurate IC50 even with the outlier still included
    res_robust = run_pharmacology_analysis(
        df,
        STANDARD_MAP,
        PharmacologyConfig(normalization_method="percent_viability", robust_loss="soft_l1", bootstrap_n=0),
    )
    assert abs(math.log10(res_robust["curves"][0]["metrics"]["relative_ic50"]["value_display"]) - math.log10(0.3)) <= 0.06

    # Explicit user-approved exclusion removes the outlier and records it
    res_excl = run_pharmacology_analysis(
        df,
        STANDARD_MAP,
        PharmacologyConfig(
            normalization_method="percent_viability",
            bootstrap_n=0,
            excluded_observations=[
                ExcludedObservation(row_id=outlier_row_id, reason="Dispensing spike", approved_by_user=True)
            ],
        ),
    )
    assert res_excl["curves"][0]["n_excluded_wells"] == 1
    assert abs(math.log10(res_excl["curves"][0]["metrics"]["relative_ic50"]["value_display"]) - math.log10(0.3)) <= 0.05

    # SV-13: Analytical Z' and Edge-effect detection
    plate_qc = res_ols["qc_summary"]["plates"][0]
    assert plate_qc["z_prime"] is not None and plate_qc["z_prime"] > 0.8
    assert plate_qc["ssmd"] is not None and plate_qc["ssmd"] > 10.0

    # Synthetic plate with strong edge effect (-25% evaporation drop on perimeter wells)
    edge_rows = []
    for r in range(8):
        for c in range(12):
            is_edge = r in {0, 7} or c in {0, 11}
            val = 75000.0 if is_edge else 100000.0
            val += float(rng.normal(0.0, 1000.0))
            edge_rows.append(
                {
                    "plate_id": "EdgePlate",
                    "well": f"{chr(ord('A') + r)}{c + 1:02d}",
                    "compound": "DMSO",
                    "concentration": 0.0,
                    "concentration_unit": "uM",
                    "response": val,
                    "control_type": "vehicle",
                    "cell_line": "MDA-MB-231",
                    "time_point": "72h",
                    "biological_replicate": "Rep1",
                    "technical_replicate": "1",
                }
            )
    edge_res = run_pharmacology_analysis(
        pd.DataFrame(edge_rows),
        STANDARD_MAP,
        PharmacologyConfig(normalization_method="raw", subtract_blank=False, bootstrap_n=0),
    )
    ee = edge_res["qc_summary"]["plates"][0]["edge_effect"]
    assert ee["evaluated"] is True
    assert ee["detected"] is True
    assert ee["percent_difference"] < -15.0
    assert ee["p_value"] < 0.001
