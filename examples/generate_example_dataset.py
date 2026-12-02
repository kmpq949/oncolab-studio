"""Deterministic synthetic oncology assay & plate-map generator for OncoLab Studio v0.1.0.

Generates:
1. examples/oncology_ctg_assay_data.csv  — 6 plates (3 biological replicates × 2 cell lines: MDA-MB-231 BRCA-mut & MCF-7 WT)
2. examples/oncology_plate_map.csv       — Full 96-well plate map (A01–H12) with Blank, T0, Vehicle DMSO, Positive Staurosporine,
                                           and 4 oncology test compounds (Cytotoxic, Cytostatic, Partial Responder, Inactive)
3. examples/biomarker_activation_assay.csv — Increasing concentration-response biomarker dataset (EC50)
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from backend.core.units import row_index_to_label


def generate_example_files(output_dir: Path, seed: int = 2026) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    # 8-point 3-fold serial dilution from 30 uM down to ~0.0137 uM (in cols 3..10)
    concs_uM = [round(30.0 / (3.0**i), 5) for i in range(8)]

    # 96-well layout (8 rows A..H, 12 cols 1..12):
    # Col 1: Media_Blank (blank)
    # Col 2: Day0_Baseline (time_zero)
    # Col 11: DMSO (vehicle)
    # Col 12: Staurosporine (positive)
    # Rows A-B: ONC-101_ATRi (Potent Cytotoxic, BRCA-selective)
    # Rows C-D: ONC-204_CDK46i (Cytostatic, plateaus at T0)
    # Rows E-F: ONC-309_Partial (Partial Responder, ~60% viability plateau)
    # Rows G-H: ONC-412_Inactive (Inactive Analog, ~100% viability)
    compounds_rows = [
        ("ONC-101_ATRi", 0, 1),
        ("ONC-204_CDK46i", 2, 3),
        ("ONC-309_Partial", 4, 5),
        ("ONC-412_Inactive", 6, 7),
    ]

    plate_map_rows: list[dict[str, object]] = []
    for r in range(8):
        rl = row_index_to_label(r)
        for c in range(12):
            well = f"{rl}{c + 1:02d}"
            if c == 0:
                plate_map_rows.append(
                    {
                        "well": well,
                        "compound": "Media_Blank",
                        "concentration": 0.0,
                        "concentration_unit": "uM",
                        "control_type": "blank",
                        "technical_replicate": r + 1,
                    }
                )
            elif c == 1:
                plate_map_rows.append(
                    {
                        "well": well,
                        "compound": "Day0_Baseline",
                        "concentration": 0.0,
                        "concentration_unit": "uM",
                        "control_type": "time_zero",
                        "technical_replicate": r + 1,
                    }
                )
            elif c == 10:
                plate_map_rows.append(
                    {
                        "well": well,
                        "compound": "DMSO",
                        "concentration": 0.0,
                        "concentration_unit": "uM",
                        "control_type": "vehicle",
                        "technical_replicate": r + 1,
                    }
                )
            elif c == 11:
                plate_map_rows.append(
                    {
                        "well": well,
                        "compound": "Staurosporine",
                        "concentration": 10.0,
                        "concentration_unit": "uM",
                        "control_type": "positive",
                        "technical_replicate": r + 1,
                    }
                )
            else:
                comp_name = ""
                tech_rep = 1
                for cname, r0, r1 in compounds_rows:
                    if r in (r0, r1):
                        comp_name = cname
                        tech_rep = 1 if r == r0 else 2
                        break
                conc_idx = c - 2
                plate_map_rows.append(
                    {
                        "well": well,
                        "compound": comp_name,
                        "concentration": concs_uM[conc_idx],
                        "concentration_unit": "uM",
                        "control_type": "treatment",
                        "technical_replicate": tech_rep,
                    }
                )

    plate_map_df = pd.DataFrame(plate_map_rows)
    plate_map_path = output_dir / "oncology_plate_map.csv"
    plate_map_df.to_csv(plate_map_path, index=False)

    # Cell-line specific ground-truth parameters (signal in RLU above blank=500):
    # T0_net = 25000, Vehicle_72h_net = 100000 (4x growth = 2.0 doublings!)
    blank_true = 500.0
    t0_net = 25000.0
    veh_net = 100000.0
    pos_net = 2000.0

    # Ground-truth parameters per (cell_line, compound): (true_ic50_uM, hill, bottom_net_signal)
    # Note: bottom_net_signal < t0_net (25000) is cytotoxic; bottom_net_signal == t0_net (25000) is cytostatic!
    truth: dict[tuple[str, str], tuple[float, float, float]] = {
        ("MDA-MB-231", "ONC-101_ATRi"): (0.12, 1.35, 2500.0),      # Potent cytotoxic (LC50 reached, GRmax < 0)
        ("MDA-MB-231", "ONC-204_CDK46i"): (0.55, 1.15, 25500.0),   # Cytostatic (plateaus at T0, GRmax ~ 0)
        ("MDA-MB-231", "ONC-309_Partial"): (0.40, 1.25, 62000.0),  # Partial responder (~62% viability, abs IC50 not reached)
        ("MDA-MB-231", "ONC-412_Inactive"): (1000.0, 1.0, 99000.0),# Inactive
        ("MCF-7", "ONC-101_ATRi"): (1.45, 1.25, 4500.0),           # ~12-fold less sensitive than MDA-MB-231!
        ("MCF-7", "ONC-204_CDK46i"): (0.32, 1.20, 26000.0),        # More sensitive to CDK4/6i (ER+ luminal)
        ("MCF-7", "ONC-309_Partial"): (0.85, 1.10, 68000.0),       # Partial responder
        ("MCF-7", "ONC-412_Inactive"): (1000.0, 1.0, 99500.0),     # Inactive
    }

    assay_rows: list[dict[str, object]] = []
    for cell_line, genotype, passage in [
        ("MDA-MB-231", "TP53-mut / KRAS-G13D", "P14"),
        ("MCF-7", "PIK3CA-E545K / ER+", "P18"),
    ]:
        for bio_rep in range(1, 4):
            plate_id = f"{cell_line.replace('-', '')}_Rep{bio_rep}"
            rep_scale = float(rng.normal(1.0, 0.03))
            rep_potency_shift = float(10.0 ** rng.normal(0.0, 0.04))
            for pm in plate_map_rows:
                ct = str(pm["control_type"])
                comp = str(pm["compound"])
                conc = float(pm["concentration"])  # type: ignore[arg-type]
                if ct == "blank":
                    rlu = blank_true + rng.normal(0.0, 35.0)
                elif ct == "time_zero":
                    rlu = blank_true + t0_net * rep_scale * rng.normal(1.0, 0.025)
                elif ct == "vehicle":
                    rlu = blank_true + veh_net * rep_scale * rng.normal(1.0, 0.03)
                elif ct == "positive":
                    rlu = blank_true + pos_net * rep_scale * rng.normal(1.0, 0.08)
                else:
                    ic50_true, hill, bot_net = truth[(cell_line, comp)]
                    ic50_rep = ic50_true * rep_potency_shift
                    if comp == "ONC-412_Inactive":
                        net = veh_net * rng.normal(1.0, 0.028)
                    else:
                        net = bot_net + (veh_net - bot_net) / (1.0 + (conc / ic50_rep) ** hill)
                        net = net * rng.normal(1.0, 0.028)
                    rlu = blank_true + max(100.0, net * rep_scale)

                assay_rows.append(
                    {
                        "plate_id": plate_id,
                        "well": pm["well"],
                        "cell_line": cell_line,
                        "genotype": genotype,
                        "passage_number": passage,
                        "time_point": "72h",
                        "biological_replicate": f"BioRep_{bio_rep}",
                        "raw_luminescence_rlu": round(float(rlu), 1),
                    }
                )

    assay_df = pd.DataFrame(assay_rows)
    assay_path = output_dir / "oncology_ctg_assay_data.csv"
    assay_df.to_csv(assay_path, index=False)

    # Also generate an increasing biomarker activation dataset (p-H2AX / Caspase-3/7 activation)
    bio_rows: list[dict[str, object]] = []
    for bio_rep in range(1, 4):
        plate_id = f"Caspase37_Rep{bio_rep}"
        for i in range(4):
            bio_rows.append(
                {
                    "plate_id": plate_id,
                    "well": f"A{i + 1:02d}",
                    "compound": "DMSO",
                    "concentration": 0.0,
                    "concentration_unit": "uM",
                    "control_type": "vehicle",
                    "cell_line": "MDA-MB-231",
                    "time_point": "24h",
                    "biological_replicate": f"BioRep_{bio_rep}",
                    "caspase_rfu": round(float(1000.0 * rng.normal(1.0, 0.04)), 1),
                }
            )
        for ci, conc in enumerate(concs_uM):
            for tr in (1, 2):
                # Increasing 4PL with true EC50 = 0.25 uM, bottom=1000, top=12000
                expected = 1000.0 + (12000.0 - 1000.0) / (1.0 + (0.25 / conc) ** 1.4)
                val = expected * rng.normal(1.0, 0.03)
                bio_rows.append(
                    {
                        "plate_id": plate_id,
                        "well": f"{row_index_to_label(tr)}{ci + 1:02d}",
                        "compound": "ONC-520_ApoptosisInducer",
                        "concentration": conc,
                        "concentration_unit": "uM",
                        "control_type": "treatment",
                        "cell_line": "MDA-MB-231",
                        "time_point": "24h",
                        "biological_replicate": f"BioRep_{bio_rep}",
                        "caspase_rfu": round(float(val), 1),
                    }
                )
    bio_path = output_dir / "biomarker_activation_assay.csv"
    pd.DataFrame(bio_rows).to_csv(bio_path, index=False)

    truth_path = output_dir / "example_ground_truth.json"
    truth_payload = {
        "seed": seed,
        "blank_rlu": blank_true,
        "t0_net_rlu": t0_net,
        "vehicle_72h_net_rlu": veh_net,
        "fold_growth": veh_net / t0_net,
        "doublings": math.log2(veh_net / t0_net),
        "series_truth": {
            f"{cl}|{comp}": {"true_ic50_uM": ic, "hill": h, "bottom_net_rlu": bn}
            for (cl, comp), (ic, h, bn) in truth.items()
        },
    }
    truth_path.write_text(json.dumps(truth_payload, indent=2), encoding="utf-8")
    return {
        "assay_csv": assay_path,
        "plate_map_csv": plate_map_path,
        "biomarker_csv": bio_path,
        "ground_truth_json": truth_path,
    }


if __name__ == "__main__":
    out = generate_example_files(Path(__file__).resolve().parent)
    for k, p in out.items():
        print(f"Generated {k}: {p}")
