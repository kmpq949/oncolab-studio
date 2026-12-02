"""Cross-plate longitudinal Assay Quality Control engine.

Computes:
- Longitudinal plate Z', robust Z', SSMD, %CV, and S/B trend charts with Shewhart control limits (mean ± 2SD, ± 3SD)
- Control drift linear/rank trend testing (Spearman rho & p-value across plate order)
- Batch variability ANOVA / Kruskal-Wallis across batches / cell lines
- Composite spatial artifact heatmap (well-level mean plate Z-score across all plates) revealing edge effects or dispenser channel clogs
- Dispensing anomaly alerts & historical assay performance summary
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from backend.core.units import PLATE_FORMATS, row_index_to_label
from backend.modules.pharmacology.models import PharmacologyConfig
from backend.modules.pharmacology.normalization import prepare_and_normalize
from backend.modules.pharmacology.qc import evaluate_plate_qc


def _shewhart_limits(values: list[float | None]) -> dict[str, float | None]:
    clean = np.array([v for v in values if v is not None and math.isfinite(v)], dtype=np.float64)
    if clean.size == 0:
        return {"mean": None, "sd": None, "ucl_2sd": None, "lcl_2sd": None, "ucl_3sd": None, "lcl_3sd": None}
    m = float(np.mean(clean))
    s = float(np.std(clean, ddof=1)) if clean.size >= 2 else 0.0
    return {
        "mean": round(m, 4),
        "sd": round(s, 4),
        "ucl_2sd": round(m + 2.0 * s, 4),
        "lcl_2sd": round(m - 2.0 * s, 4),
        "ucl_3sd": round(m + 3.0 * s, 4),
        "lcl_3sd": round(m - 3.0 * s, 4),
    }


def _drift_test(values: list[float | None]) -> dict[str, Any]:
    pts = [(i, v) for i, v in enumerate(values) if v is not None and math.isfinite(v)]
    if len(pts) < 4:
        return {"evaluated": False, "spearman_rho": None, "p_value": None, "drift_detected": False}
    xs = np.array([p[0] for p in pts], dtype=np.float64)
    ys = np.array([p[1] for p in pts], dtype=np.float64)
    if np.std(ys) < 1e-12:
        return {"evaluated": True, "spearman_rho": 0.0, "p_value": 1.0, "drift_detected": False}
    rho, p = stats.spearmanr(xs, ys)
    rho_f = float(rho) if math.isfinite(float(rho)) else 0.0
    p_f = float(p) if math.isfinite(float(p)) else 1.0
    return {
        "evaluated": True,
        "spearman_rho": round(rho_f, 4),
        "p_value": round(p_f, 6),
        "drift_detected": bool(p_f < 0.05 and abs(rho_f) >= 0.65),
    }


def analyze_cross_plate_qc(
    df: pd.DataFrame,
    mapping: dict[str, str | None],
    *,
    subtract_blank: bool = True,
) -> dict[str, Any]:
    """Run longitudinal, batch, and composite spatial QC across all plates in a dataset."""
    norm = prepare_and_normalize(
        df,
        mapping,
        PharmacologyConfig(
            normalization_method="percent_viability",
            subtract_blank=subtract_blank,
            plate_specific_normalization=True,
            bootstrap_n=0,
        ),
    )
    records = norm["records"]
    plate_qc = evaluate_plate_qc(records)
    plates = plate_qc["plates"]

    z_series = [p["z_prime"] for p in plates]
    rz_series = [p["robust_z_prime"] for p in plates]
    ssmd_series = [p["ssmd"] for p in plates]
    cv_series = [p["cv_vehicle_pct"] for p in plates]
    sb_series = [p["signal_to_background"] for p in plates]

    # Vehicle mean per plate to detect longitudinal control drift
    veh_means: list[float | None] = []
    batch_veh: dict[str, list[float]] = {}
    for p in plates:
        pid = p["plate_id"]
        p_vehs = [
            float(r["raw_response"])
            for r in records
            if r["plate_id"] == pid and r["control_type"] == "vehicle" and r.get("raw_response") is not None
        ]
        veh_means.append(round(float(np.mean(p_vehs)), 2) if p_vehs else None)
        p_batches = {r["batch"] or r["biological_replicate"] or "Default" for r in records if r["plate_id"] == pid}
        b_label = sorted(p_batches)[0] if p_batches else "Default"
        if p_vehs:
            batch_veh.setdefault(b_label, []).extend(p_vehs)

    batch_variability: dict[str, Any] = {
        "n_batches": len(batch_veh),
        "batches": [
            {
                "batch": b,
                "n_vehicle_wells": len(vals),
                "mean": round(float(np.mean(vals)), 2),
                "sd": round(float(np.std(vals, ddof=1)), 2) if len(vals) >= 2 else 0.0,
                "cv_pct": round(100.0 * float(np.std(vals, ddof=1)) / abs(float(np.mean(vals))), 2)
                if (len(vals) >= 2 and abs(float(np.mean(vals))) > 1e-9)
                else None,
            }
            for b, vals in sorted(batch_veh.items())
        ],
        "kruskal_p_value": None,
        "significant_batch_shift": False,
    }
    valid_groups = [v for v in batch_veh.values() if len(v) >= 2]
    if len(valid_groups) >= 2:
        try:
            _, kp = stats.kruskal(*valid_groups)
            kp_f = float(kp) if math.isfinite(float(kp)) else None
            batch_variability["kruskal_p_value"] = round(kp_f, 6) if kp_f is not None else None
            batch_variability["significant_batch_shift"] = bool(kp_f is not None and kp_f < 0.01)
        except Exception:
            pass

    # Composite spatial artifact heatmap across all plates (mean well Z-score per coordinate)
    dom_fmt = max((p["plate_format"] for p in plates), default=96)
    n_rows, n_cols = PLATE_FORMATS.get(dom_fmt, (8, 12))
    well_z_buckets: dict[tuple[int, int], list[float]] = {}
    for p in plates:
        hw = [w for w in p.get("heatmap_wells", []) if w.get("normalized_response") is not None]
        if len(hw) < 4:
            continue
        vals = np.array([float(w["normalized_response"]) for w in hw], dtype=np.float64)
        mu, sd = float(np.mean(vals)), float(np.std(vals, ddof=1))
        if sd <= 1e-9:
            continue
        for w in hw:
            r_i, c_i = int(w["row"]), int(w["col"])
            if r_i < n_rows and c_i < n_cols:
                well_z_buckets.setdefault((r_i, c_i), []).append((float(w["normalized_response"]) - mu) / sd)

    composite_z: list[list[float | None]] = []
    persistent_anomalies: list[dict[str, Any]] = []
    for r in range(n_rows):
        row_vals: list[float | None] = []
        for c in range(n_cols):
            zs = well_z_buckets.get((r, c), [])
            if zs:
                mz = float(np.mean(zs))
                row_vals.append(round(mz, 3))
                if len(zs) >= 2 and abs(mz) >= 2.2:
                    persistent_anomalies.append(
                        {
                            "well": f"{row_index_to_label(r)}{c + 1:02d}",
                            "n_plates": len(zs),
                            "mean_z_score": round(mz, 3),
                            "direction": "systematic_high" if mz > 0 else "systematic_low",
                        }
                    )
            else:
                row_vals.append(None)
        composite_z.append(row_vals)

    n_pass = sum(1 for p in plates if p["qc_status"] == "pass")
    n_warn = sum(1 for p in plates if p["qc_status"] == "warning")
    n_fail = sum(1 for p in plates if p["qc_status"] == "fail")

    return {
        "module_id": "assay_qc",
        "module_version": "0.3.0",
        "overall_status": plate_qc["overall_status"],
        "historical_summary": {
            "total_plates": len(plates),
            "pass_count": n_pass,
            "warning_count": n_warn,
            "fail_count": n_fail,
            "pass_rate_pct": round(100.0 * n_pass / max(1, len(plates)), 1),
            "median_z_prime": round(float(np.median([v for v in z_series if v is not None])), 4)
            if any(v is not None for v in z_series)
            else None,
            "median_ssmd": round(float(np.median([v for v in ssmd_series if v is not None])), 4)
            if any(v is not None for v in ssmd_series)
            else None,
            "edge_effect_plate_count": sum(1 for p in plates if p["edge_effect"].get("detected")),
        },
        "control_charts": {
            "plate_ids": [p["plate_id"] for p in plates],
            "z_prime": z_series,
            "robust_z_prime": rz_series,
            "ssmd": ssmd_series,
            "cv_vehicle_pct": cv_series,
            "signal_to_background": sb_series,
            "vehicle_raw_mean": veh_means,
            "z_prime_limits": _shewhart_limits(z_series),
            "vehicle_mean_limits": _shewhart_limits(veh_means),
            "z_prime_drift": _drift_test(z_series),
            "vehicle_drift": _drift_test(veh_means),
        },
        "batch_variability": batch_variability,
        "composite_spatial_heatmap": {
            "plate_format": dom_fmt,
            "row_labels": [row_index_to_label(r) for r in range(n_rows)],
            "col_labels": [str(c + 1) for c in range(n_cols)],
            "mean_z_matrix": composite_z,
            "persistent_anomalies": persistent_anomalies,
        },
        "plates": [{k: v for k, v in p.items() if k != "heatmap_wells"} for p in plates],
        "warnings": plate_qc["warnings"],
    }
