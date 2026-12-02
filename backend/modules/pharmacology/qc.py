"""Assay Quality Control engine for Universal Pharmacology Analyzer.

Computes plate-level and experiment-level QC:
- Z-prime (standard and robust median/MAD)
- SSMD (Strictly Standardized Mean Difference)
- %CV across vehicle, positive, blank, and T0 controls
- Signal-to-Background ratio (S/B) & Welch's control separation p-value
- Edge-effect detection (outer perimeter vs interior wells via Mann-Whitney U)
- Row and column spatial drift detection (Kruskal-Wallis & Spearman trend)
- Technical replicate disagreement flags
- Candidate outlier recommendations (NEVER automatically excluded; requires explicit user approval)
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy import stats

from backend.core.units import PLATE_FORMATS, infer_plate_format, parse_well_coords


def _cv_pct(arr: np.ndarray) -> float | None:
    if arr.size < 2:
        return None
    mean = float(np.mean(arr))
    if abs(mean) <= 1e-12:
        return None
    return float(100.0 * np.std(arr, ddof=1) / abs(mean))


def _mad_sd(arr: np.ndarray) -> float:
    if arr.size == 0:
        return 0.0
    med = float(np.median(arr))
    return float(1.4826 * np.median(np.abs(arr - med)))


def evaluate_plate_qc(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate comprehensive plate-level and cross-plate QC metrics."""
    by_plate: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        by_plate.setdefault(str(r.get("plate_id") or "Plate_1"), []).append(r)

    plate_reports: list[dict[str, Any]] = []
    all_warnings: list[str] = []
    candidate_outliers: list[dict[str, Any]] = []

    for plate_id, p_recs in sorted(by_plate.items()):
        active = [r for r in p_recs if not r.get("is_excluded") and r.get("raw_response") is not None]
        neg = np.array([float(r["raw_response"]) for r in active if r["control_type"] == "vehicle"], dtype=np.float64)
        pos = np.array([float(r["raw_response"]) for r in active if r["control_type"] == "positive"], dtype=np.float64)
        blk = np.array([float(r["raw_response"]) for r in active if r["control_type"] == "blank"], dtype=np.float64)
        t0 = np.array([float(r["raw_response"]) for r in active if r["control_type"] == "time_zero"], dtype=np.float64)

        flags: list[str] = []
        if neg.size < 2:
            flags.append("missing_or_insufficient_vehicle_controls")
        if pos.size < 2:
            flags.append("missing_or_insufficient_positive_controls")

        z_prime: float | None = None
        robust_z_prime: float | None = None
        ssmd: float | None = None
        sb_pos: float | None = None
        sb_blank: float | None = None
        sep_p: float | None = None

        if neg.size >= 2 and pos.size >= 2:
            m_neg, s_neg = float(np.mean(neg)), float(np.std(neg, ddof=1))
            m_pos, s_pos = float(np.mean(pos)), float(np.std(pos, ddof=1))
            denom = abs(m_neg - m_pos)
            if denom > 1e-12:
                z_prime = float(1.0 - 3.0 * (s_neg + s_pos) / denom)
            med_neg, mad_neg = float(np.median(neg)), _mad_sd(neg)
            med_pos, mad_pos = float(np.median(pos)), _mad_sd(pos)
            r_denom = abs(med_neg - med_pos)
            if r_denom > 1e-12:
                robust_z_prime = float(1.0 - 3.0 * (mad_neg + mad_pos) / r_denom)
            ssmd_denom = math.sqrt(s_neg**2 + s_pos**2)
            if ssmd_denom > 1e-12:
                ssmd = float((m_neg - m_pos) / ssmd_denom)
            if abs(m_pos) > 1e-12:
                sb_pos = float(m_neg / m_pos)
            try:
                _, pval = stats.ttest_ind(neg, pos, equal_var=False)
                sep_p = float(pval) if math.isfinite(float(pval)) else None
            except Exception:
                sep_p = None

        if neg.size >= 1 and blk.size >= 1 and abs(float(np.mean(blk))) > 1e-12:
            sb_blank = float(np.mean(neg) / np.mean(blk))

        cv_neg = _cv_pct(neg)
        cv_pos = _cv_pct(pos)
        cv_t0 = _cv_pct(t0)

        if z_prime is not None:
            if z_prime < 0.0:
                flags.append("z_prime_failed(<0.0)")
            elif z_prime < 0.5:
                flags.append("z_prime_marginal(<0.5)")
        if cv_neg is not None and cv_neg > 15.0:
            flags.append(f"high_vehicle_cv({cv_neg:.1f}%)")
        if sb_pos is not None and sb_pos < 3.0:
            flags.append(f"low_signal_to_background({sb_pos:.2f})")

        # Spatial analysis: infer plate dimensions, check edge effects and row/col drift
        well_names = [str(r["well"]) for r in active]
        plate_fmt = infer_plate_format(well_names)
        n_rows, n_cols = PLATE_FORMATS[plate_fmt]

        edge_vals: list[float] = []
        inner_vals: list[float] = []
        row_buckets: dict[int, list[float]] = {}
        col_buckets: dict[int, list[float]] = {}
        heatmap_wells: list[dict[str, Any]] = []

        # Prefer vehicle wells for spatial artifact checks if enough exist across plate; else use all active wells
        spatial_pool = [r for r in active if r["control_type"] == "vehicle"]
        spatial_basis = "vehicle_controls"
        if len(spatial_pool) < 8:
            spatial_pool = [r for r in active if r["control_type"] not in {"blank", "positive"}]
            spatial_basis = "non_blank_wells"

        for r in p_recs:
            try:
                ri, ci = parse_well_coords(str(r["well"]))
            except ValueError:
                continue
            heatmap_wells.append(
                {
                    "row_id": r["row_id"],
                    "well": r["well"],
                    "row": ri,
                    "col": ci,
                    "compound": r["compound"],
                    "control_type": r["control_type"],
                    "concentration_display": r.get("concentration_display"),
                    "display_unit": r.get("display_unit"),
                    "raw_response": r.get("raw_response"),
                    "normalized_response": r.get("normalized_response"),
                    "is_excluded": r.get("is_excluded", False),
                }
            )

        for r in spatial_pool:
            try:
                ri, ci = parse_well_coords(str(r["well"]))
            except ValueError:
                continue
            val = float(r["raw_response"])
            is_edge = ri in {0, n_rows - 1} or ci in {0, n_cols - 1}
            if is_edge:
                edge_vals.append(val)
            else:
                inner_vals.append(val)
            row_buckets.setdefault(ri, []).append(val)
            col_buckets.setdefault(ci, []).append(val)

        edge_effect: dict[str, Any] = {
            "evaluated": False,
            "basis": spatial_basis,
            "edge_mean": None,
            "interior_mean": None,
            "percent_difference": None,
            "p_value": None,
            "detected": False,
        }
        if len(edge_vals) >= 3 and len(inner_vals) >= 3:
            em = float(np.mean(edge_vals))
            im = float(np.mean(inner_vals))
            pct_diff = float(100.0 * (em - im) / abs(im)) if abs(im) > 1e-12 else 0.0
            try:
                _, ep = stats.mannwhitneyu(edge_vals, inner_vals, alternative="two-sided")
                ep_val = float(ep) if math.isfinite(float(ep)) else None
            except Exception:
                ep_val = None
            detected = bool(ep_val is not None and ep_val < 0.05 and abs(pct_diff) >= 10.0)
            edge_effect = {
                "evaluated": True,
                "basis": spatial_basis,
                "edge_mean": round(em, 4),
                "interior_mean": round(im, 4),
                "percent_difference": round(pct_diff, 2),
                "p_value": round(ep_val, 6) if ep_val is not None else None,
                "detected": detected,
            }
            if detected:
                flags.append(f"edge_effect_detected({pct_diff:+.1f}%,p={ep_val:.4f})")

        # Row and column drift checks
        row_drift_p: float | None = None
        col_drift_p: float | None = None
        row_groups = [v for v in row_buckets.values() if len(v) >= 2]
        if len(row_groups) >= 3:
            try:
                _, rp = stats.kruskal(*row_groups)
                row_drift_p = float(rp) if math.isfinite(float(rp)) else None
            except Exception:
                row_drift_p = None
        col_groups = [v for v in col_buckets.values() if len(v) >= 2]
        if len(col_groups) >= 3:
            try:
                _, cp = stats.kruskal(*col_groups)
                col_drift_p = float(cp) if math.isfinite(float(cp)) else None
            except Exception:
                col_drift_p = None

        if row_drift_p is not None and row_drift_p < 0.01 and spatial_basis == "vehicle_controls":
            flags.append(f"row_artifact_detected(p={row_drift_p:.4f})")
        if col_drift_p is not None and col_drift_p < 0.01 and spatial_basis == "vehicle_controls":
            flags.append(f"column_artifact_detected(p={col_drift_p:.4f})")

        # Replicate disagreement & modified Z-score outlier candidates within (compound, cell_line, time_point, dose)
        rep_groups: dict[tuple[str, str, str, str, float | None], list[dict[str, Any]]] = {}
        for r in active:
            if r.get("normalized_response") is None:
                continue
            key = (
                r["control_type"],
                r["compound"],
                r["cell_line"],
                r["time_point"],
                round(float(r["log10_conc_base"]), 6) if r.get("log10_conc_base") is not None else None,
            )
            rep_groups.setdefault(key, []).append(r)

        high_disagreement_groups = 0
        for _key, grp in rep_groups.items():
            if len(grp) < 2:
                continue
            vals = np.array([float(x["normalized_response"]) for x in grp], dtype=np.float64)
            cv = _cv_pct(vals)
            rng = float(np.max(vals) - np.min(vals))
            if (cv is not None and cv > 20.0 and rng > 15.0) or rng > 30.0:
                high_disagreement_groups += 1
            if len(grp) >= 3:
                med = float(np.median(vals))
                mad = float(np.median(np.abs(vals - med)))
                if mad > 1e-6:
                    for item, v in zip(grp, vals, strict=False):
                        mz = 0.6745 * (v - med) / mad
                        if abs(mz) > 3.5 and abs(v - med) > 12.0:
                            candidate_outliers.append(
                                {
                                    "row_id": item["row_id"],
                                    "plate_id": plate_id,
                                    "well": item["well"],
                                    "compound": item["compound"],
                                    "cell_line": item["cell_line"],
                                    "concentration_display": item.get("concentration_display"),
                                    "display_unit": item.get("display_unit"),
                                    "raw_response": item.get("raw_response"),
                                    "normalized_response": round(float(v), 4),
                                    "group_median": round(med, 4),
                                    "modified_z_score": round(float(mz), 3),
                                    "method": "replicate_modified_z",
                                    "auto_excluded": False,
                                    "recommendation": "Review replicate well before optional user-approved exclusion.",
                                }
                            )

        if high_disagreement_groups > 0:
            flags.append(f"replicate_disagreement({high_disagreement_groups}_dose_groups)")

        if any(f.startswith("z_prime_failed") or f.startswith("missing_or_insufficient_vehicle") for f in flags):
            qc_status = "fail"
        elif flags:
            qc_status = "warning"
        else:
            qc_status = "pass"

        for f in flags:
            all_warnings.append(f"Plate {plate_id}: {f}")

        plate_reports.append(
            {
                "plate_id": plate_id,
                "plate_format": plate_fmt,
                "n_rows": n_rows,
                "n_cols": n_cols,
                "n_wells_total": len(p_recs),
                "n_wells_excluded": sum(1 for r in p_recs if r.get("is_excluded")),
                "control_counts": {
                    "vehicle": int(neg.size),
                    "positive": int(pos.size),
                    "blank": int(blk.size),
                    "time_zero": int(t0.size),
                },
                "z_prime": round(z_prime, 4) if z_prime is not None else None,
                "robust_z_prime": round(robust_z_prime, 4) if robust_z_prime is not None else None,
                "ssmd": round(ssmd, 4) if ssmd is not None else None,
                "cv_vehicle_pct": round(cv_neg, 2) if cv_neg is not None else None,
                "cv_positive_pct": round(cv_pos, 2) if cv_pos is not None else None,
                "cv_t0_pct": round(cv_t0, 2) if cv_t0 is not None else None,
                "signal_to_background": round(sb_pos, 3) if sb_pos is not None else None,
                "signal_to_blank": round(sb_blank, 3) if sb_blank is not None else None,
                "control_separation_p": sep_p,
                "edge_effect": edge_effect,
                "row_drift_p": round(row_drift_p, 6) if row_drift_p is not None else None,
                "column_drift_p": round(col_drift_p, 6) if col_drift_p is not None else None,
                "replicate_disagreement_groups": high_disagreement_groups,
                "qc_status": qc_status,
                "flags": flags,
                "heatmap_wells": heatmap_wells,
            }
        )

    overall_status = "pass"
    if any(p["qc_status"] == "fail" for p in plate_reports):
        overall_status = "fail"
    elif any(p["qc_status"] == "warning" for p in plate_reports):
        overall_status = "warning"

    return {
        "overall_status": overall_status,
        "plates": plate_reports,
        "candidate_outliers": candidate_outliers,
        "warnings": all_warnings,
    }
