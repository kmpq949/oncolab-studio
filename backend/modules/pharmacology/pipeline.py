"""End-to-end Universal Pharmacology Analyzer pipeline.

Integrates:
- Transparent background subtraction & 12 normalization modes (unclipped)
- Plate & experiment QC
- 3PL / 4PL / 5PL (Richards) regression + AICc/BIC model comparison
- Relative & Absolute IC50/EC50, IC20, IC90, pIC50/pEC50, Emax (observed & asymptotic), AUC, Normalized AUC
- Strictly T0-gated NCI-60 Growth Inhibition (GI50, TGI, LC50, Gmax) and Hafner Growth Rate (GR50, GRmax, GRinf, GEC50)
- Biological replicate preservation: individual biological replicate fits + aggregate summary + unit-aware bootstrap CIs
- Compound ranking, common-range AUC comparison, and cell-line selectivity fold-differences
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from backend.ai.provider import summarize_structured_evidence
from backend.core.units import from_base_concentration, molar_to_p_metric
from backend.modules.pharmacology.fitting import (
    compute_prediction_grid,
    compute_trapezoidal_auc,
    detect_direction,
    eval_logistic,
    fit_curve_with_comparison,
    format_threshold_metric,
    solve_crossing_log10,
    warm_start_bootstrap_fit,
)
from backend.modules.pharmacology.models import METRIC_DEFINITIONS, PharmacologyConfig
from backend.modules.pharmacology.normalization import prepare_and_normalize
from backend.modules.pharmacology.qc import evaluate_plate_qc


def _detect_independent_bio_units(recs: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """Detect highest-level independent biological unit (never treating technical wells as biological replicates)."""
    for col in ("biological_replicate", "batch", "plate_id"):
        vals = sorted({str(r.get(col) or "").strip() for r in recs if str(r.get(col) or "").strip()})
        if len(vals) >= 2:
            return col, vals
    return "single_unit", ["1"]


def _compute_growth_metrics_for_series(
    pos_recs: list[dict[str, Any]],
    *,
    dimension: str,
    display_unit: str,
    d_min: float,
    d_max: float,
    hill_bounds: tuple[float, float],
    robust_loss: str,
) -> dict[str, Any]:
    """Compute NCI-60 (GI50, TGI, LC50, Gmax) and Hafner GR (GR50, GRmax, GRinf, GEC50) strictly when valid T0 & control growth exist."""
    valid = [
        r
        for r in pos_recs
        if r.get("bg_corrected_response") is not None
        and r.get("t0_reference") is not None
        and r.get("vehicle_reference") is not None
    ]
    if len(valid) < 4:
        return {
            "enabled": False,
            "reason": "Requires valid background-corrected time-zero (T0) and vehicle controls across >=4 positive-dose wells.",
            "t0_reference": None,
            "vehicle_reference": None,
            "fold_growth": None,
            "gi50": None,
            "tgi": None,
            "lc50": None,
            "gmax_pct": None,
            "pct_growth_at_max_conc": None,
            "gr50": None,
            "grmax_observed": None,
            "gr_at_max_conc": None,
            "grinf": None,
            "gec50": None,
            "gr_auc_normalized": None,
            "gr_curve_points": [],
        }

    t0_vals = np.array([float(r["t0_reference"]) for r in valid], dtype=np.float64)
    veh_vals = np.array([float(r["vehicle_reference"]) for r in valid], dtype=np.float64)
    med_t0 = float(np.median(t0_vals))
    med_veh = float(np.median(veh_vals))

    if med_t0 <= 0:
        return {
            "enabled": False,
            "reason": f"Invalid time-zero baseline (background-corrected T0 = {med_t0:.4g} <= 0).",
            "t0_reference": med_t0,
            "vehicle_reference": med_veh,
            "fold_growth": None,
            "gi50": None,
            "tgi": None,
            "lc50": None,
            "gmax_pct": None,
            "pct_growth_at_max_conc": None,
            "gr50": None,
            "grmax_observed": None,
            "gr_at_max_conc": None,
            "grinf": None,
            "gec50": None,
            "gr_auc_normalized": None,
            "gr_curve_points": [],
        }

    fold_growth = med_veh / med_t0
    if fold_growth <= 1.05:
        return {
            "enabled": False,
            "reason": (
                f"Vehicle controls exhibited insufficient net growth (fold growth = {fold_growth:.3f} <= 1.05). "
                "GI50 and GR50 are strictly disabled rather than substituting endpoint viability."
            ),
            "t0_reference": round(med_t0, 4),
            "vehicle_reference": round(med_veh, 4),
            "fold_growth": round(fold_growth, 4),
            "gi50": None,
            "tgi": None,
            "lc50": None,
            "gmax_pct": None,
            "pct_growth_at_max_conc": None,
            "gr50": None,
            "grmax_observed": None,
            "gr_at_max_conc": None,
            "grinf": None,
            "gec50": None,
            "gr_auc_normalized": None,
            "gr_curve_points": [],
        }

    log_x = np.array([float(r["log10_conc_base"]) for r in valid], dtype=np.float64)
    x_corr = np.array([float(r["bg_corrected_response"]) for r in valid], dtype=np.float64)

    pct_growth = np.empty_like(x_corr)
    gr_vals = np.empty_like(x_corr)
    non_pos_count = 0
    for i in range(len(valid)):
        t0_i = float(valid[i]["t0_reference"])
        veh_i = float(valid[i]["vehicle_reference"])
        if t0_i <= 0 or veh_i <= t0_i * 1.05:
            t0_i, veh_i = med_t0, med_veh
        val_i = x_corr[i]
        if val_i >= t0_i:
            pct_growth[i] = 100.0 * (val_i - t0_i) / (veh_i - t0_i)
        else:
            pct_growth[i] = 100.0 * (val_i - t0_i) / t0_i
        log2_ctrl = math.log2(veh_i / t0_i)
        if val_i > 0:
            gr_vals[i] = (2.0 ** (math.log2(val_i / t0_i) / log2_ctrl)) - 1.0
        else:
            # Physically, zero live cells after blank subtraction corresponds to GR -> -1.0
            gr_vals[i] = -1.0
            non_pos_count += 1

    uniq_x = np.sort(np.unique(log_x))
    max_mask = np.isclose(log_x, uniq_x[-1], atol=1e-9)
    pct_growth_at_max = float(np.mean(pct_growth[max_mask]))
    gmax_pct = float(100.0 - pct_growth_at_max)  # Explicitly defined as observed growth inhibition at C_max

    gr_dose_means = np.array([float(np.mean(gr_vals[np.isclose(log_x, ux, atol=1e-9)])) for ux in uniq_x])
    grmax_obs = float(np.min(gr_dose_means))
    gr_at_max = float(gr_dose_means[-1])
    gr_auc = compute_trapezoidal_auc(uniq_x, gr_dose_means, baseline_ref=1.0)

    # Fit 4PL to NCI-60 % growth (range roughly [-100, +100])
    gi_fit_wrap = fit_curve_with_comparison(
        log_x,
        pct_growth,
        model_type="4pl",
        direction="decreasing",
        constrain_bottom=(-120.0, 120.0),
        constrain_top=(0.0, 150.0),
        hill_bounds=hill_bounds,
        robust_loss=robust_loss,
    )
    gi_fit = gi_fit_wrap["selected"]
    gi_ok = bool(gi_fit and gi_fit.get("converged"))
    gi_span = float(np.max(pct_growth) - np.min(pct_growth))

    if gi_ok and gi_span >= 15.0 and gi_fit["r_squared"] >= 0.25:
        gi50_log = solve_crossing_log10(
            gi_fit["bottom"], gi_fit["top"], gi_fit["log10_xmid"], gi_fit["hill_slope"], gi_fit["asymmetry"], 50.0, "decreasing"
        )
        tgi_log = solve_crossing_log10(
            gi_fit["bottom"], gi_fit["top"], gi_fit["log10_xmid"], gi_fit["hill_slope"], gi_fit["asymmetry"], 0.0, "decreasing"
        )
        lc50_log = solve_crossing_log10(
            gi_fit["bottom"], gi_fit["top"], gi_fit["log10_xmid"], gi_fit["hill_slope"], gi_fit["asymmetry"], -50.0, "decreasing"
        )
        gi50_m = format_threshold_metric(
            gi50_log, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            not_reached_reason="50% growth inhibition (percent_growth = +50%) not reached.",
        )
        tgi_m = format_threshold_metric(
            tgi_log, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            not_reached_reason="Total growth inhibition (percent_growth = 0%) not reached.",
        )
        lc50_m = format_threshold_metric(
            lc50_log, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            not_reached_reason="50% lethality (percent_growth = -50%) not reached (compound may be cytostatic rather than cytotoxic).",
        )
    else:
        gi50_m = format_threshold_metric(
            None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            curve_valid=False, not_reached_reason="NCI-60 growth curve is flat or did not converge.",
        )
        tgi_m = format_threshold_metric(
            None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            curve_valid=False, not_reached_reason="NCI-60 growth curve is flat or did not converge.",
        )
        lc50_m = format_threshold_metric(
            None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            curve_valid=False, not_reached_reason="NCI-60 growth curve is flat or did not converge.",
        )

    # Fit 4PL to Hafner GR values (bounded in [-1, 1.2])
    gr_fit_wrap = fit_curve_with_comparison(
        log_x,
        gr_vals,
        model_type="4pl",
        direction="decreasing",
        constrain_bottom=(-1.05, 1.1),
        constrain_top=(0.4, 1.3),
        hill_bounds=hill_bounds,
        robust_loss=robust_loss,
    )
    gr_fit = gr_fit_wrap["selected"]
    gr_ok = bool(gr_fit and gr_fit.get("converged"))
    gr_span = float(np.max(gr_vals) - np.min(gr_vals))
    gr_grid: list[dict[str, Any]] = []

    if gr_ok and gr_span >= 0.15 and gr_fit["r_squared"] >= 0.25:
        gr50_log = solve_crossing_log10(
            gr_fit["bottom"], gr_fit["top"], gr_fit["log10_xmid"], gr_fit["hill_slope"], gr_fit["asymmetry"], 0.5, "decreasing"
        )
        gr50_m = format_threshold_metric(
            gr50_log, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            not_reached_reason="GR = 0.5 not reached across tested concentrations.",
        )
        gec50_m = format_threshold_metric(
            gr_fit["log10_ec50"], d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            not_reached_reason="GEC50 outside tested concentration range.",
        )
        grinf_val = round(float(gr_fit["bottom"]), 4)
        gx_arr = np.linspace(d_min, d_max, 50)
        gy_arr = eval_logistic(
            gx_arr, gr_fit["bottom"], gr_fit["top"], gr_fit["log10_xmid"], gr_fit["hill_slope"], gr_fit["asymmetry"], direction="decreasing"
        )
        for gx, gy in zip(gx_arr, gy_arr, strict=False):
            gr_grid.append(
                {
                    "log10_conc_base": float(gx),
                    "concentration_display": from_base_concentration(10.0 ** float(gx), dimension, display_unit),
                    "gr_predicted": round(float(gy), 4),
                }
            )
    else:
        gr50_m = format_threshold_metric(
            None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            curve_valid=False, not_reached_reason="GR curve is flat or did not converge.",
        )
        gec50_m = format_threshold_metric(
            None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            curve_valid=False, not_reached_reason="GR curve is flat or did not converge.",
        )
        grinf_val = None

    # Phenotype classification strictly grounded in observed GRmax / %growth
    if grmax_obs < -0.1:
        growth_phenotype = "cytotoxic"
    elif grmax_obs <= 0.15:
        growth_phenotype = "cytostatic"
    elif grmax_obs < 0.7:
        growth_phenotype = "partial_growth_inhibition"
    else:
        growth_phenotype = "minimal_or_inactive"

    notes = []
    if non_pos_count > 0:
        notes.append(f"{non_pos_count} well(s) had <=0 background-corrected signal and were assigned GR = -1.0 (complete kill floor).")

    return {
        "enabled": True,
        "reason": "Computed from valid background-corrected time-zero (T0) and growing vehicle controls.",
        "t0_reference": round(med_t0, 4),
        "vehicle_reference": round(med_veh, 4),
        "fold_growth": round(fold_growth, 4),
        "doublings": round(math.log2(fold_growth), 3),
        "gi50": gi50_m,
        "tgi": tgi_m,
        "lc50": lc50_m,
        "gmax_pct": round(gmax_pct, 3),
        "pct_growth_at_max_conc": round(pct_growth_at_max, 3),
        "gr50": gr50_m,
        "grmax_observed": round(grmax_obs, 4),
        "gr_at_max_conc": round(gr_at_max, 4),
        "grinf": grinf_val,
        "gec50": gec50_m,
        "gr_auc_normalized": gr_auc.get("auc_normalized"),
        "gr_aoc": gr_auc.get("activity_area"),
        "growth_phenotype": growth_phenotype,
        "notes": notes,
        "gr_observed_points": [
            {
                "log10_conc_base": float(ux),
                "concentration_display": from_base_concentration(10.0 ** float(ux), dimension, display_unit),
                "gr_mean": round(float(gm), 4),
            }
            for ux, gm in zip(uniq_x, gr_dose_means, strict=False)
        ],
        "gr_curve_points": gr_grid,
    }


def _analyze_single_series(
    series_recs: list[dict[str, Any]],
    *,
    compound: str,
    cell_line: str,
    time_point: str,
    config: PharmacologyConfig,
    dimension: str,
    display_unit: str,
    vehicle_records: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Fit and summarize one (compound, cell_line, time_point) dose-response series."""
    active_pos = [
        r
        for r in series_recs
        if not r.get("is_excluded")
        and r.get("log10_conc_base") is not None
        and r.get("normalized_response") is not None
    ]
    excluded_recs = [r for r in series_recs if r.get("is_excluded")]
    zero_recs = [
        r
        for r in series_recs
        if not r.get("is_excluded")
        and r.get("concentration_base") == 0.0
        and r.get("normalized_response") is not None
    ]

    log_x = np.array([float(r["log10_conc_base"]) for r in active_pos], dtype=np.float64)
    y = np.array([float(r["normalized_response"]) for r in active_pos], dtype=np.float64)

    # Group replicates per dose
    dose_map: dict[float, list[dict[str, Any]]] = {}
    for r in active_pos:
        dose_map.setdefault(round(float(r["log10_conc_base"]), 8), []).append(r)

    sorted_log_doses = np.array(sorted(dose_map.keys()), dtype=np.float64)
    replicate_summaries: list[dict[str, Any]] = []
    for ld in sorted_log_doses:
        grp = dose_map[float(ld)]
        vals = np.array([float(g["normalized_response"]) for g in grp], dtype=np.float64)
        base_c = 10.0 ** float(ld)
        sd = float(np.std(vals, ddof=1)) if len(vals) >= 2 else None
        sem = (sd / math.sqrt(len(vals))) if (sd is not None and len(vals) >= 2) else None
        replicate_summaries.append(
            {
                "log10_conc_base": float(ld),
                "concentration_base": base_c,
                "concentration_display": from_base_concentration(base_c, dimension, display_unit),
                "n_wells": int(len(vals)),
                "mean": float(np.mean(vals)),
                "sd": sd,
                "sem": sem,
                "median": float(np.median(vals)),
                "min": float(np.min(vals)),
                "max": float(np.max(vals)),
            }
        )

    dose_means = np.array([s["mean"] for s in replicate_summaries], dtype=np.float64)
    direction = detect_direction(log_x, y, config.response_direction, config.normalization_method) if len(log_x) >= 2 else "decreasing"
    potency_label = "IC50" if direction == "decreasing" else "EC50"
    p_label = "pIC50" if direction == "decreasing" else "pEC50"

    flags: list[str] = []
    n_distinct = len(sorted_log_doses)
    if n_distinct < 4:
        flags.append("insufficient_concentration_coverage(<4_doses)")

    d_min = float(sorted_log_doses[0]) if n_distinct else -9.0
    d_max = float(sorted_log_doses[-1]) if n_distinct else -5.0

    # Vehicle baseline summary
    veh_vals = [float(r["normalized_response"]) for r in vehicle_records if r.get("normalized_response") is not None]
    vehicle_summary = (
        {
            "n_wells": len(veh_vals),
            "mean": float(np.mean(veh_vals)),
            "sd": float(np.std(veh_vals, ddof=1)) if len(veh_vals) >= 2 else None,
            "median": float(np.median(veh_vals)),
        }
        if veh_vals
        else None
    )
    baseline_ref = (
        vehicle_summary["median"]
        if vehicle_summary
        else (float(dose_means[0]) if len(dose_means) > 0 else None)
    )

    auc_info = compute_trapezoidal_auc(sorted_log_doses, dose_means, baseline_ref=baseline_ref)

    # Observed Emax (explicitly distinct from model asymptotic Emax!)
    if len(dose_means) > 0:
        emax_observed = float(np.min(dose_means)) if direction == "decreasing" else float(np.max(dose_means))
        response_at_max_conc = float(dose_means[-1])
        obs_span = float(np.max(dose_means) - np.min(dose_means))
    else:
        emax_observed = None
        response_at_max_conc = None
        obs_span = 0.0

    # Primary curve fit + 3PL/4PL/5PL model comparison
    fit_bundle = fit_curve_with_comparison(
        log_x,
        y,
        model_type=config.model_type,
        direction=direction,
        constrain_bottom=config.constrain_bottom,
        constrain_top=config.constrain_top,
        hill_bounds=config.hill_bounds,
        weighting=config.weighting,
        robust_loss=config.robust_loss,
    )
    fit = fit_bundle["selected"]
    converged = bool(fit and fit.get("converged"))
    residual_outlier_candidates: list[dict[str, Any]] = []

    if not converged:
        flags.append("non_convergence")
        rel_potency = format_threshold_metric(
            None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            curve_valid=False, not_reached_reason=fit.get("message", "Curve fit did not converge.") if fit else "Insufficient data.",
        )
        abs_ic50 = format_threshold_metric(
            None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            curve_valid=False, not_reached_reason="Curve fit did not converge.",
        )
        ic20 = format_threshold_metric(
            None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            curve_valid=False, not_reached_reason="Curve fit did not converge.",
        )
        ic90 = format_threshold_metric(
            None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
            curve_valid=False, not_reached_reason="Curve fit did not converge.",
        )
        emax_asymptotic = None
        prediction_grid: list[dict[str, Any]] = []
        residual_points: list[dict[str, Any]] = []
        bootstrap_info: dict[str, Any] = {
            "ci_estimable": False,
            "reason": "Fit did not converge.",
            "experimental_unit": None,
            "n_independent_units": 0,
        }
        fit_public: dict[str, Any] = {
            "model_selected": config.model_type.upper(),
            "selection_reason": fit_bundle["selection_reason"],
            "converged": False,
            "message": fit.get("message", "Fit failed") if fit else "Insufficient data",
            "bottom": None,
            "top": None,
            "hill_slope": None,
            "asymmetry": None,
            "r_squared": None,
            "adj_r_squared": None,
            "rmse": None,
            "aic": None,
            "aicc": None,
            "bic": None,
            "shapiro_p": None,
            "durbin_watson": None,
            "se_params": {},
            "wald_potency_ci95_display": None,
        }
    else:
        b = float(fit["bottom"])
        t = float(fit["top"])
        xm = float(fit["log10_xmid"])
        lec50 = float(fit["log10_ec50"])
        h = float(fit["hill_slope"])
        s = float(fit["asymmetry"])
        r2 = float(fit["r_squared"])
        rmse = float(fit["rmse"])

        # Diagnostic flags
        noise_sd = float(np.std(fit["residuals"], ddof=1)) if len(y) > 4 else rmse
        # Flat/inactive detection: small response span relative to noise & scale, or very low R²
        # Do NOT misclassify clear monotonic downturns starting near C_max (R² >= 0.85, span >= 8%) as flat
        scale_floor = 15.0 if config.normalization_method in {
            "percent_viability", "percent_inhibition", "pos_neg_control_viability",
            "pos_neg_control_inhibition", "nci60_percent_growth"
        } else (0.15 * abs(baseline_ref) if (baseline_ref is not None and abs(baseline_ref) > 1e-6) else 0.15)
        clear_downturn = (r2 >= 0.85) and (obs_span >= max(3.0 * noise_sd, 8.0))
        is_flat = ((obs_span < max(3.0 * noise_sd, scale_floor)) and not clear_downturn) or (r2 < 0.25)
        if is_flat:
            flags.append("flat_or_weak_response")

        # Non-monotonicity check
        if len(dose_means) >= 4 and obs_span > 1e-9:
            diffs = np.diff(dose_means)
            expected_sign = -1.0 if direction == "decreasing" else 1.0
            if int(np.sum((diffs * expected_sign) < (-0.25 * obs_span))) >= 1:
                flags.append("non_monotonic_response")

        # Incomplete plateau check
        fitted_span = abs(t - b)
        if fitted_span > 1e-9 and not is_flat:
            y_min_c = float(eval_logistic(np.array([d_min]), b, t, xm, h, s, direction)[0])
            y_max_c = float(eval_logistic(np.array([d_max]), b, t, xm, h, s, direction)[0])
            if direction == "decreasing":
                if abs(t - y_min_c) / fitted_span > 0.15:
                    flags.append("incomplete_upper_plateau")
                if abs(y_max_c - b) / fitted_span > 0.15:
                    flags.append("incomplete_lower_plateau")
            else:
                if abs(y_min_c - b) / fitted_span > 0.15:
                    flags.append("incomplete_lower_plateau")
                if abs(t - y_max_c) / fitted_span > 0.15:
                    flags.append("incomplete_upper_plateau")

        if r2 < 0.7 and not is_flat:
            flags.append("poor_curve_fit(R2<0.7)")

        # Relative IC50 / EC50
        rel_potency = format_threshold_metric(
            lec50,
            d_min=d_min,
            d_max=d_max,
            dimension=dimension,
            display_unit=display_unit,
            curve_valid=not is_flat,
            not_reached_reason="Response curve is flat/inactive; midpoint potency is not identifiable.",
        )
        if rel_potency["status"] in {"above_tested_range", "below_tested_range"}:
            flags.append(f"potency_{rel_potency['status']}")

        # Absolute 50%, 20%, 90% threshold targets depending on normalization scale & direction
        t50: float | None = None
        t20: float | None = None
        t90: float | None = None
        if config.normalization_method in {"percent_viability", "pos_neg_control_viability"} and direction == "decreasing":
            t50, t20, t90 = 50.0, 80.0, 10.0
        elif config.normalization_method in {"percent_inhibition", "pos_neg_control_inhibition"} and direction == "increasing":
            t50, t20, t90 = 50.0, 20.0, 90.0
        elif config.normalization_method == "raw" and direction == "decreasing" and baseline_ref is not None and baseline_ref > 0:
            t50, t20, t90 = 0.5 * baseline_ref, 0.8 * baseline_ref, 0.1 * baseline_ref

        if is_flat:
            abs_ic50 = format_threshold_metric(
                None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
                curve_valid=False, not_reached_reason="Response curve is flat/inactive.",
            )
            ic20 = format_threshold_metric(
                None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
                curve_valid=False, not_reached_reason="Response curve is flat/inactive.",
            )
            ic90 = format_threshold_metric(
                None, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
                curve_valid=False, not_reached_reason="Response curve is flat/inactive.",
            )
        else:
            log_abs50 = solve_crossing_log10(b, t, xm, h, s, t50, direction) if t50 is not None else None
            log_ic20 = solve_crossing_log10(b, t, xm, h, s, t20, direction) if t20 is not None else None
            log_ic90 = solve_crossing_log10(b, t, xm, h, s, t90, direction) if t90 is not None else None
            abs_ic50 = format_threshold_metric(
                log_abs50, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
                not_reached_reason=f"Absolute 50% threshold (y={t50}) not crossed by fitted curve.",
            )
            ic20 = format_threshold_metric(
                log_ic20, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
                not_reached_reason=f"20% effect threshold (y={t20}) not crossed by fitted curve.",
            )
            ic90 = format_threshold_metric(
                log_ic90, d_min=d_min, d_max=d_max, dimension=dimension, display_unit=display_unit,
                not_reached_reason=f"90% effect threshold (y={t90}) not crossed by fitted curve.",
            )

        emax_asymptotic = b if direction == "decreasing" else t

        # Residual points & candidate outlier residuals (|z| > 3.0) — surfaced strictly for user review
        residual_points = []
        for rec, pred_v, res_v, z_v in zip(
            active_pos, fit["predicted"], fit["residuals"], fit["standardized_residuals"], strict=False
        ):
            residual_points.append(
                {
                    "row_id": rec["row_id"],
                    "plate_id": rec["plate_id"],
                    "well": rec["well"],
                    "log10_conc_base": rec["log10_conc_base"],
                    "concentration_display": rec["concentration_display"],
                    "observed": rec["normalized_response"],
                    "predicted": round(float(pred_v), 4),
                    "residual": round(float(res_v), 4),
                    "standardized_residual": round(float(z_v), 3),
                }
            )
            if abs(float(z_v)) > 3.0 and abs(float(res_v)) > 12.0:
                residual_outlier_candidates.append(
                    {
                        "row_id": rec["row_id"],
                        "plate_id": rec["plate_id"],
                        "well": rec["well"],
                        "compound": compound,
                        "cell_line": cell_line,
                        "concentration_display": rec["concentration_display"],
                        "display_unit": display_unit,
                        "raw_response": rec["raw_response"],
                        "normalized_response": round(float(rec["normalized_response"]), 4),
                        "predicted_response": round(float(pred_v), 4),
                        "standardized_residual": round(float(z_v), 3),
                        "method": "curve_fit_residual",
                        "auto_excluded": False,
                        "recommendation": "High curve-fit residual; inspect well before optional user-approved exclusion.",
                    }
                )

        # Biological-replicate-aware bootstrap CI (strictly never treating technical wells as independent replicates)
        unit_col, unit_ids = _detect_independent_bio_units(active_pos)
        n_units = len(unit_ids)
        boot_curves: list[np.ndarray] = []
        grid_x = np.linspace(d_min, d_max, 80)

        if (
            n_units >= 3
            and unit_col != "single_unit"
            and n_distinct >= 4
            and config.bootstrap_n >= 20
            and not is_flat
        ):
            rng = np.random.default_rng(config.random_seed)
            by_u: dict[str, list[dict[str, Any]]] = {}
            for rec in active_pos:
                by_u.setdefault(str(rec.get(unit_col)), []).append(rec)
            boot_lecs: list[float] = []
            for _ in range(config.bootstrap_n):
                sampled = rng.choice(unit_ids, size=n_units, replace=True)
                bx, by = [], []
                for u in sampled:
                    for rec in by_u.get(str(u), []):
                        bx.append(float(rec["log10_conc_base"]))
                        by.append(float(rec["normalized_response"]))
                if len(bx) < 4:
                    continue
                bf = warm_start_bootstrap_fit(
                    np.asarray(bx, dtype=np.float64),
                    np.asarray(by, dtype=np.float64),
                    model=fit["model"],
                    direction=direction,
                    init_params=(b, t, xm, h, s),
                    constrain_bottom=config.constrain_bottom,
                    constrain_top=config.constrain_top,
                    hill_bounds=config.hill_bounds,
                    weighting=config.weighting,
                    robust_loss=config.robust_loss,
                )
                if bf and bf.get("converged"):
                    boot_lecs.append(float(bf["log10_ec50"]))
                    boot_curves.append(
                        eval_logistic(
                            grid_x,
                            bf["bottom"],
                            bf["top"],
                            bf["log10_xmid"],
                            bf["hill_slope"],
                            bf["asymmetry"],
                            direction=direction,
                        )
                    )
            if len(boot_lecs) >= max(15, int(0.3 * config.bootstrap_n)):
                ci_lo, ci_hi = [float(v) for v in np.percentile(boot_lecs, [2.5, 97.5])]
                bootstrap_info = {
                    "ci_estimable": True,
                    "reason": f"Bootstrapped across {n_units} independent '{unit_col}' units.",
                    "experimental_unit": unit_col,
                    "n_independent_units": n_units,
                    "bootstrap_converged": len(boot_lecs),
                    "log10_ci95": [round(ci_lo, 5), round(ci_hi, 5)],
                    "potency_display_ci95": [
                        from_base_concentration(10.0**ci_lo, dimension, display_unit),
                        from_base_concentration(10.0**ci_hi, dimension, display_unit),
                    ],
                    "p_metric_ci95": (
                        [round(-ci_hi, 4), round(-ci_lo, 4)] if dimension == "molar" else None
                    ),
                }
            else:
                bootstrap_info = {
                    "ci_estimable": False,
                    "reason": f"Too few bootstrap fits converged ({len(boot_lecs)}/{config.bootstrap_n}).",
                    "experimental_unit": unit_col,
                    "n_independent_units": n_units,
                }
        else:
            bootstrap_info = {
                "ci_estimable": False,
                "reason": (
                    f"Biological-replicate bootstrap CI requires >=3 independent biological replicates/plates "
                    f"(detected {unit_col!r}, n={n_units}). Technical wells are never bootstrapped as biological replicates."
                ),
                "experimental_unit": unit_col,
                "n_independent_units": n_units,
            }

        prediction_grid = compute_prediction_grid(
            fit,
            d_min=d_min,
            d_max=d_max,
            direction=direction,
            dimension=dimension,
            display_unit=display_unit,
            bootstrap_curves=boot_curves if boot_curves else None,
        )

        wald_disp_ci = None
        if fit.get("wald_log10_ci95") and rel_potency["status"] == "in_range":
            wlo, whi = fit["wald_log10_ci95"]
            wald_disp_ci = [
                from_base_concentration(10.0**wlo, dimension, display_unit),
                from_base_concentration(10.0**whi, dimension, display_unit),
            ]

        fit_public = {
            "model_selected": fit["model"].upper(),
            "selection_reason": fit_bundle["selection_reason"],
            "converged": True,
            "message": fit["message"],
            "bottom": round(b, 4),
            "top": round(t, 4),
            "hill_slope": round(h, 4),
            "asymmetry": round(s, 4),
            "r_squared": round(r2, 5),
            "adj_r_squared": round(float(fit["adj_r_squared"]), 5),
            "rmse": round(rmse, 5),
            "aic": round(float(fit["aic"]), 3) if fit.get("aic") is not None else None,
            "aicc": round(float(fit["aicc"]), 3) if fit.get("aicc") is not None else None,
            "bic": round(float(fit["bic"]), 3) if fit.get("bic") is not None else None,
            "shapiro_p": round(float(fit["shapiro_p"]), 5) if fit.get("shapiro_p") is not None else None,
            "durbin_watson": round(float(fit["durbin_watson"]), 4) if fit.get("durbin_watson") is not None else None,
            "se_params": {k: (round(v, 5) if v is not None else None) for k, v in fit["se_params"].items()},
            "wald_potency_ci95_display": wald_disp_ci,
        }

    # Growth inhibition & growth-rate metrics (strictly T0-gated)
    growth_metrics = _compute_growth_metrics_for_series(
        active_pos,
        dimension=dimension,
        display_unit=display_unit,
        d_min=d_min,
        d_max=d_max,
        hill_bounds=config.hill_bounds,
        robust_loss=config.robust_loss,
    )

    # Individual biological replicate fits & aggregate biological-replicate statistics
    bio_unit_col, bio_unit_ids = _detect_independent_bio_units(active_pos)
    per_replicate_fits: list[dict[str, Any]] = []
    bio_aggregate: dict[str, Any] = {
        "unit_column": bio_unit_col,
        "n_biological_replicates": len(bio_unit_ids) if bio_unit_col != "single_unit" else 1,
        "geometric_mean_potency_display": None,
        "mean_p_metric": None,
        "sd_p_metric": None,
        "sem_p_metric": None,
    }
    if config.fit_individual_biological_replicates and bio_unit_col != "single_unit" and len(bio_unit_ids) >= 2:
        in_range_logs: list[float] = []
        for uid in bio_unit_ids:
            u_recs = [r for r in active_pos if str(r.get(bio_unit_col) or "").strip() == uid]
            if len(u_recs) < 4:
                continue
            ux = np.array([float(r["log10_conc_base"]) for r in u_recs], dtype=np.float64)
            uy = np.array([float(r["normalized_response"]) for r in u_recs], dtype=np.float64)
            uf = fit_curve_with_comparison(
                ux,
                uy,
                model_type=config.model_type if config.model_type != "auto" else "4pl",
                direction=direction,
                constrain_bottom=config.constrain_bottom,
                constrain_top=config.constrain_top,
                hill_bounds=config.hill_bounds,
                weighting=config.weighting,
                robust_loss=config.robust_loss,
            )["selected"]
            u_ok = bool(uf and uf.get("converged"))
            u_min, u_max = float(np.min(ux)), float(np.max(ux))
            u_pot = (
                format_threshold_metric(
                    uf["log10_ec50"],
                    d_min=u_min,
                    d_max=u_max,
                    dimension=dimension,
                    display_unit=display_unit,
                    curve_valid=(uf["r_squared"] >= 0.25),
                )
                if u_ok
                else format_threshold_metric(
                    None, d_min=u_min, d_max=u_max, dimension=dimension, display_unit=display_unit, curve_valid=False
                )
            )
            if u_pot["status"] == "in_range" and u_pot["log10_base"] is not None:
                in_range_logs.append(float(u_pot["log10_base"]))
            per_replicate_fits.append(
                {
                    "replicate_id": uid,
                    "n_wells": len(u_recs),
                    "converged": u_ok,
                    "relative_potency": u_pot,
                    "hill_slope": round(float(uf["hill_slope"]), 4) if u_ok else None,
                    "r_squared": round(float(uf["r_squared"]), 5) if u_ok else None,
                    "bottom": round(float(uf["bottom"]), 3) if u_ok else None,
                    "top": round(float(uf["top"]), 3) if u_ok else None,
                }
            )
        if in_range_logs:
            arr_l = np.asarray(in_range_logs, dtype=np.float64)
            mean_log = float(np.mean(arr_l))
            sd_log = float(np.std(arr_l, ddof=1)) if len(arr_l) >= 2 else None
            sem_log = (sd_log / math.sqrt(len(arr_l))) if sd_log is not None else None
            bio_aggregate.update(
                {
                    "n_in_range_replicates": len(in_range_logs),
                    "geometric_mean_potency_display": from_base_concentration(
                        10.0**mean_log, dimension, display_unit
                    ),
                    "mean_p_metric": round(-mean_log, 4) if dimension == "molar" else None,
                    "sd_p_metric": round(sd_log, 4) if (sd_log is not None and dimension == "molar") else None,
                    "sem_p_metric": round(sem_log, 4) if (sem_log is not None and dimension == "molar") else None,
                }
            )

    series_id = f"{compound} | {cell_line or 'All Models'} | {time_point or 'Endpoint'}"
    result = {
        "series_id": series_id,
        "compound": compound,
        "cell_line": cell_line,
        "time_point": time_point,
        "direction": direction,
        "potency_label": potency_label,
        "p_metric_label": p_label,
        "display_unit": display_unit,
        "concentration_dimension": dimension,
        "n_positive_wells": len(active_pos),
        "n_excluded_wells": len(excluded_recs),
        "n_distinct_doses": n_distinct,
        "tested_range_display": [
            from_base_concentration(10.0**d_min, dimension, display_unit),
            from_base_concentration(10.0**d_max, dimension, display_unit),
        ]
        if n_distinct
        else None,
        "tested_range_log10": [d_min, d_max] if n_distinct else None,
        "flags": flags,
        "fit": fit_public,
        "model_comparison": fit_bundle["model_comparison"],
        "metrics": {
            "relative_ic50": rel_potency,
            "absolute_ic50": abs_ic50,
            "ic20": ic20,
            "ic90": ic90,
            "emax_observed": round(emax_observed, 4) if emax_observed is not None else None,
            "emax_asymptotic": round(emax_asymptotic, 4) if emax_asymptotic is not None else None,
            "response_at_max_conc": round(response_at_max_conc, 4) if response_at_max_conc is not None else None,
            "auc": auc_info,
            "growth": growth_metrics,
        },
        "bootstrap": bootstrap_info,
        "biological_replicates": {
            "summary": bio_aggregate,
            "individual_fits": per_replicate_fits,
        },
        "vehicle_summary": vehicle_summary,
        "replicate_summaries": replicate_summaries,
        "prediction_grid": prediction_grid,
        "residuals": residual_points,
        "well_points": [
            {
                "row_id": r["row_id"],
                "plate_id": r["plate_id"],
                "well": r["well"],
                "biological_replicate": r["biological_replicate"],
                "technical_replicate": r["technical_replicate"],
                "log10_conc_base": r["log10_conc_base"],
                "concentration_display": r["concentration_display"],
                "raw_response": r["raw_response"],
                "normalized_response": r["normalized_response"],
                "is_excluded": r["is_excluded"],
            }
            for r in (active_pos + excluded_recs + zero_recs)
        ],
    }
    return result, residual_outlier_candidates


def run_pharmacology_analysis(
    df: pd.DataFrame,
    mapping: dict[str, str | None],
    config: PharmacologyConfig,
    *,
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Execute complete Universal Pharmacology Analyzer workflow on a dataset."""
    if progress_cb:
        progress_cb(10.0, "Normalizing assay measurements & control references")

    norm_result = prepare_and_normalize(df, mapping, config)
    records = norm_result["records"]
    dimension = norm_result["primary_dimension"]
    display_unit = norm_result["display_unit"]
    all_warnings = list(norm_result["warnings"])

    if progress_cb:
        progress_cb(25.0, "Evaluating plate & replicate quality control")

    qc_summary = evaluate_plate_qc(records)
    all_warnings.extend(qc_summary["warnings"])

    # Group treatment observations into (compound, cell_line, time_point) series
    series_buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for r in records:
        if r["control_type"] in {"blank", "time_zero", "vehicle", "positive"}:
            continue
        comp = r["compound"]
        if not comp:
            continue
        cl = r["cell_line"] if config.group_by_cell_line else ""
        tp = r["time_point"] if config.group_by_time_point else ""
        series_buckets.setdefault((comp, cl, tp), []).append(r)

    curves: list[dict[str, Any]] = []
    residual_outliers: list[dict[str, Any]] = []
    series_items = sorted(series_buckets.items())
    total = max(1, len(series_items))

    for i, ((comp, cl, tp), recs) in enumerate(series_items):
        if progress_cb:
            pct = 30.0 + 55.0 * (i / total)
            progress_cb(pct, f"Fitting {comp}" + (f" ({cl})" if cl else ""))
        veh_recs = [
            r
            for r in records
            if not r.get("is_excluded")
            and r["control_type"] == "vehicle"
            and (not cl or r["cell_line"] == cl)
            and (not tp or r["time_point"] == tp)
        ]
        curve_res, cand_outs = _analyze_single_series(
            recs,
            compound=comp,
            cell_line=cl,
            time_point=tp,
            config=config,
            dimension=dimension,
            display_unit=display_unit,
            vehicle_records=veh_recs,
        )
        curves.append(curve_res)
        residual_outliers.extend(cand_outs)

    if progress_cb:
        progress_cb(90.0, "Computing common-range AUC, ranking, and selectivity comparisons")

    # Merge candidate outliers deduplicated by row_id (never auto-excluded)
    seen_out_rows: set[int] = {o["row_id"] for o in qc_summary["candidate_outliers"]}
    for co in residual_outliers:
        if co["row_id"] not in seen_out_rows:
            seen_out_rows.add(co["row_id"])
            qc_summary["candidate_outliers"].append(co)

    # Common-range AUC across curves when overlap exists
    ranges = [tuple(c["tested_range_log10"]) for c in curves if c.get("tested_range_log10")]
    common_range: tuple[float, float] | None = None
    if len(ranges) >= 2:
        lo = max(r[0] for r in ranges)
        hi = min(r[1] for r in ranges)
        if hi > lo + 1e-6:
            common_range = (lo, hi)

    ranking_table: list[dict[str, Any]] = []
    for c in curves:
        rs = c["replicate_summaries"]
        if common_range is not None and len(rs) >= 2:
            xs = np.array([s["log10_conc_base"] for s in rs], dtype=np.float64)
            ys = np.array([s["mean"] for s in rs], dtype=np.float64)
            base_ref = c["vehicle_summary"]["median"] if c.get("vehicle_summary") else float(ys[0])
            c_auc = compute_trapezoidal_auc(xs, ys, log_range=common_range, baseline_ref=base_ref)
            c["metrics"]["common_range_auc"] = c_auc
        else:
            c["metrics"]["common_range_auc"] = c["metrics"]["auc"]

        rel = c["metrics"]["relative_ic50"]
        abs50 = c["metrics"]["absolute_ic50"]
        g = c["metrics"]["growth"]
        ranking_table.append(
            {
                "series_id": c["series_id"],
                "compound": c["compound"],
                "cell_line": c["cell_line"] or "All",
                "time_point": c["time_point"] or "Endpoint",
                "direction": c["direction"],
                "model": c["fit"]["model_selected"],
                "potency_label": c["potency_label"],
                "relative_potency_display": rel["display_text"],
                "relative_potency_value": rel["value_display"],
                "relative_potency_status": rel["status"],
                "p_metric": round(rel["p_metric"], 3) if rel.get("p_metric") is not None else None,
                "absolute_ic50_display": abs50["display_text"],
                "absolute_ic50_value": abs50["value_display"],
                "ic20_display": c["metrics"]["ic20"]["display_text"],
                "ic90_display": c["metrics"]["ic90"]["display_text"],
                "emax_observed": c["metrics"]["emax_observed"],
                "emax_asymptotic": c["metrics"]["emax_asymptotic"],
                "auc_normalized": c["metrics"]["common_range_auc"].get("auc_normalized"),
                "activity_area": c["metrics"]["common_range_auc"].get("activity_area"),
                "hill_slope": c["fit"]["hill_slope"],
                "r_squared": c["fit"]["r_squared"],
                "gi50_display": g["gi50"]["display_text"] if (g["enabled"] and g.get("gi50")) else "N/A (T0 required)",
                "tgi_display": g["tgi"]["display_text"] if (g["enabled"] and g.get("tgi")) else "N/A",
                "lc50_display": g["lc50"]["display_text"] if (g["enabled"] and g.get("lc50")) else "N/A",
                "gmax_pct": g.get("gmax_pct"),
                "gr50_display": g["gr50"]["display_text"] if (g["enabled"] and g.get("gr50")) else "N/A (T0 required)",
                "grmax_observed": g.get("grmax_observed"),
                "grinf": g.get("grinf"),
                "gec50_display": g["gec50"]["display_text"] if (g["enabled"] and g.get("gec50")) else "N/A",
                "growth_phenotype": g.get("growth_phenotype"),
                "n_bio_replicates": c["biological_replicates"]["summary"]["n_biological_replicates"],
                "flags": c["flags"],
            }
        )

    # Sort ranking table: in-range potent compounds first, then by normalized AUC
    ranking_table.sort(
        key=lambda r: (
            0 if r["relative_potency_status"] == "in_range" else 1,
            r["relative_potency_value"] if r["relative_potency_value"] is not None else float("inf"),
            r["auc_normalized"] if r["auc_normalized"] is not None else float("inf"),
        )
    )

    # Cell-line selectivity comparison (for compounds tested across >=2 cell lines)
    by_comp: dict[str, list[dict[str, Any]]] = {}
    for c in curves:
        if c["cell_line"]:
            by_comp.setdefault(c["compound"], []).append(c)

    selectivity_comparisons: list[dict[str, Any]] = []
    for comp, cl_curves in sorted(by_comp.items()):
        if len(cl_curves) < 2:
            continue
        potencies = [
            (c["cell_line"], c["metrics"]["relative_ic50"]["value_base"], c["metrics"]["relative_ic50"]["value_display"])
            for c in cl_curves
            if c["metrics"]["relative_ic50"]["status"] == "in_range"
            and c["metrics"]["relative_ic50"]["value_base"] is not None
        ]
        if len(potencies) >= 2:
            potencies.sort(key=lambda x: x[1])
            most_sens = potencies[0]
            least_sens = potencies[-1]
            fold_sel = least_sens[1] / most_sens[1] if most_sens[1] > 0 else None
            delta_p = (
                (molar_to_p_metric(most_sens[1]) - molar_to_p_metric(least_sens[1]))
                if dimension == "molar"
                else None
            )
            selectivity_comparisons.append(
                {
                    "compound": comp,
                    "most_sensitive_model": most_sens[0],
                    "most_sensitive_ic50": most_sens[2],
                    "least_sensitive_model": least_sens[0],
                    "least_sensitive_ic50": least_sens[2],
                    "fold_selectivity": round(fold_sel, 2) if fold_sel is not None else None,
                    "delta_p_metric": round(delta_p, 3) if delta_p is not None else None,
                    "unit": display_unit,
                    "models": [
                        {
                            "cell_line": c["cell_line"],
                            "relative_ic50_display": c["metrics"]["relative_ic50"]["display_text"],
                            "relative_ic50_value": c["metrics"]["relative_ic50"]["value_display"],
                            "p_metric": c["metrics"]["relative_ic50"]["p_metric"],
                            "emax_observed": c["metrics"]["emax_observed"],
                            "auc_normalized": c["metrics"]["common_range_auc"].get("auc_normalized"),
                        }
                        for c in cl_curves
                    ],
                }
            )

    payload: dict[str, Any] = {
        "module_id": "universal_pharmacology",
        "module_version": "0.1.0",
        "config": config.model_dump(),
        "primary_dimension": dimension,
        "display_unit": display_unit,
        "common_auc_log10_range": list(common_range) if common_range else None,
        "warnings": list(dict.fromkeys(all_warnings)),
        "unclipped_counts": norm_result["unclipped_counts"],
        "qc_summary": qc_summary,
        "curves": curves,
        "ranking_table": ranking_table,
        "selectivity_comparisons": selectivity_comparisons,
        "normalized_records": records,
        "metric_definitions": METRIC_DEFINITIONS,
    }
    payload["structured_summary"] = summarize_structured_evidence(payload)

    if progress_cb:
        progress_cb(100.0, "Analysis complete")
    return payload
