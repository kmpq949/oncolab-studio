"""Multi-start 3PL, 4PL, and 5PL (Richards asymmetric) nonlinear dose-response regression engine.

Scientific guarantees:
- Exact 5PL midpoint solving (true EC50/IC50 where y = (Top + Bottom)/2, not raw x_mid).
- Strict distinction between relative midpoint potency and absolute threshold crossings (IC50, IC20, IC90).
- Strict out-of-range reporting (< min_tested, > max_tested, or not_reached) — never emits unqualified extrapolated thresholds.
- AICc/BIC model comparison; 5PL auto-selected only when statistically justified (AICc improvement >= 2 and >= 7 distinct doses).
- Configurable weighting (none, 1/y, 1/y^2, 1/sd^2) and robust loss (linear, soft_l1, huber, cauchy).
- Residual diagnostics (Shapiro-Wilk normality, Durbin-Watson, standardized residual outlier candidates).
- Replicate-aware uncertainty: Wald/t-distribution parameter CIs + biological-replicate-aware bootstrap CIs
  (strictly refusing to treat technical replicate wells as independent biological replicates).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy import stats
from scipy.optimize import least_squares

from backend.core.units import from_base_concentration, molar_to_p_metric


def eval_logistic(
    log10_x: np.ndarray,
    bottom: float,
    top: float,
    log10_xmid: float,
    hill: float,
    asymmetry: float = 1.0,
    direction: str = "decreasing",
) -> np.ndarray:
    """Overflow-safe 3PL/4PL/5PL evaluation in log10(concentration) space."""
    if direction == "decreasing":
        expo = np.clip((log10_x - log10_xmid) * hill, -40.0, 40.0)
    else:
        expo = np.clip((log10_xmid - log10_x) * hill, -40.0, 40.0)
    denom = np.power(1.0 + np.power(10.0, expo), asymmetry)
    return bottom + (top - bottom) / denom


def xmid_to_true_log10_ec50(
    log10_xmid: float, hill: float, asymmetry: float, direction: str
) -> float:
    """Convert 5PL x_mid parameter to exact log10(EC50/IC50) where y = (Top + Bottom) / 2."""
    if abs(asymmetry - 1.0) < 1e-12:
        return log10_xmid
    inner = (2.0 ** (1.0 / max(asymmetry, 1e-6))) - 1.0
    if inner <= 0:
        return log10_xmid
    shift = math.log10(inner) / max(hill, 1e-9)
    return (log10_xmid + shift) if direction == "decreasing" else (log10_xmid - shift)


def solve_crossing_log10(
    bottom: float,
    top: float,
    log10_xmid: float,
    hill: float,
    asymmetry: float,
    target_y: float,
    direction: str,
) -> float | None:
    """Exact inverse of 3PL/4PL/5PL: solve for log10(conc) where y = target_y."""
    lo, hi = min(bottom, top), max(bottom, top)
    if not (lo < target_y < hi):
        return None
    span = top - bottom
    if abs(span) <= 1e-12:
        return None
    frac = span / (target_y - bottom)
    if frac <= 1.0:
        return None
    inner = (frac ** (1.0 / max(asymmetry, 1e-6))) - 1.0
    if inner <= 0:
        return None
    delta = math.log10(inner) / max(hill, 1e-9)
    return (log10_xmid + delta) if direction == "decreasing" else (log10_xmid - delta)


def _compute_weights(
    log_x: np.ndarray,
    y: np.ndarray,
    weighting: str,
) -> np.ndarray:
    """Compute per-observation square-root weights w_i so weighted residual is w_i * (pred - y)."""
    n = len(y)
    if weighting == "none":
        return np.ones(n, dtype=np.float64)
    if weighting == "1_over_y":
        return 1.0 / np.sqrt(np.maximum(np.abs(y), 1.0))
    if weighting == "1_over_y2":
        return 1.0 / np.maximum(np.abs(y), 1.0)
    if weighting == "1_over_sd2":
        w = np.ones(n, dtype=np.float64)
        uniq = np.unique(log_x)
        global_sd = float(np.std(y, ddof=1)) if n > 2 else 1.0
        floor_sd = max(global_sd * 0.1, 1e-3)
        for ux in uniq:
            mask = log_x == ux
            if int(np.sum(mask)) >= 2:
                sd = max(float(np.std(y[mask], ddof=1)), floor_sd)
                w[mask] = 1.0 / sd
            else:
                w[mask] = 1.0 / max(global_sd, floor_sd)
        return w
    return np.ones(n, dtype=np.float64)


def _aicc_bic(n: int, k: int, ss_res: float) -> tuple[float | None, float | None, float | None]:
    """Compute AIC, small-sample corrected AICc, and BIC under Gaussian residual likelihood."""
    if n <= k + 1:
        return None, None, None
    mse = max(ss_res / n, 1e-18)
    aic = n * math.log(mse) + 2.0 * k
    aicc = aic + (2.0 * k * (k + 1.0)) / max(n - k - 1.0, 1e-9)
    bic = n * math.log(mse) + k * math.log(n)
    return aic, aicc, bic


def _fit_single_model(
    log_x: np.ndarray,
    y: np.ndarray,
    *,
    model: str,
    direction: str,
    constrain_bottom: tuple[float, float] | None,
    constrain_top: tuple[float, float] | None,
    hill_bounds: tuple[float, float],
    weighting: str,
    robust_loss: str,
) -> dict[str, Any]:
    """Multi-start Trust Region Reflective fit for '3pl', '4pl', or '5pl'."""
    n = len(log_x)
    uniq_x = np.sort(np.unique(log_x))
    n_doses = len(uniq_x)
    min_doses = 3 if model == "3pl" else (4 if model == "4pl" else 6)
    if n < min_doses or n_doses < min_doses:
        return {
            "model": model,
            "converged": False,
            "message": f"{model.upper()} requires at least {min_doses} distinct positive concentrations (found {n_doses}).",
        }

    d_min, d_max = float(uniq_x[0]), float(uniq_x[-1])
    y_min, y_max = float(np.min(y)), float(np.max(y))
    y_span = max(abs(y_max - y_min), 1e-6)
    dose_meds = np.array([float(np.median(y[log_x == ux])) for ux in uniq_x], dtype=np.float64)

    low_y = float(np.median(dose_meds[: min(2, n_doses)]))
    high_y = float(np.median(dose_meds[max(0, n_doses - 2) :]))
    if direction == "decreasing":
        init_top = max(low_y, y_max)
        init_bottom = min(high_y, y_min)
    else:
        init_bottom = min(low_y, y_min)
        init_top = max(high_y, y_max)

    if init_top <= init_bottom + 1e-6:
        init_top = y_max + 0.05 * y_span
        init_bottom = y_min - 0.05 * y_span

    default_b_lo = min(0.0, y_min - 0.6 * y_span) if y_min >= 0 else (y_min - 0.6 * y_span)
    b_lo = constrain_bottom[0] if constrain_bottom else default_b_lo
    b_hi = constrain_bottom[1] if constrain_bottom else (y_max + 0.6 * y_span)
    t_lo = constrain_top[0] if constrain_top else default_b_lo
    t_hi = constrain_top[1] if constrain_top else (y_max + 0.6 * y_span)
    if b_lo >= b_hi:
        b_hi = b_lo + 1e-4
    if t_lo >= t_hi:
        t_hi = t_lo + 1e-4

    ec_lo, ec_hi = d_min - 2.0, d_max + 2.0
    h_lo, h_hi = max(0.05, float(hill_bounds[0])), min(12.0, float(hill_bounds[1]))
    s_lo, s_hi = 0.2, 5.0

    mid_y = 0.5 * (init_top + init_bottom)
    mid_idx = int(np.argmin(np.abs(dose_meds - mid_y)))
    cand_xmids = list(
        dict.fromkeys(
            [
                float(uniq_x[mid_idx]),
                0.5 * (d_min + d_max),
                float(uniq_x[max(0, n_doses // 3)]),
                float(uniq_x[min(n_doses - 1, (2 * n_doses) // 3)]),
                d_max + 0.5,
            ]
        )
    )

    weights = _compute_weights(log_x, y, weighting)
    f_scale = max(0.1 * y_span, 1.0)

    def _unpack(theta: np.ndarray) -> tuple[float, float, float, float, float]:
        if model == "3pl":
            return float(theta[0]), float(theta[1]), float(theta[2]), 1.0, 1.0
        if model == "4pl":
            return float(theta[0]), float(theta[1]), float(theta[2]), float(theta[3]), 1.0
        return float(theta[0]), float(theta[1]), float(theta[2]), float(theta[3]), float(theta[4])

    def _residuals(theta: np.ndarray) -> np.ndarray:
        b, t, xm, h, s = _unpack(theta)
        pred = eval_logistic(log_x, b, t, xm, h, s, direction=direction)
        return weights * (pred - y)

    if model == "3pl":
        lb = [b_lo, t_lo, ec_lo]
        ub = [b_hi, t_hi, ec_hi]
        starts = [[init_bottom, init_top, xm] for xm in cand_xmids]
        k_params = 3
    elif model == "4pl":
        lb = [b_lo, t_lo, ec_lo, h_lo]
        ub = [b_hi, t_hi, ec_hi, h_hi]
        starts = []
        for xm in cand_xmids:
            for h0 in (1.0, 2.0):
                starts.append([init_bottom, init_top, xm, h0])
        k_params = 4
    else:
        lb = [b_lo, t_lo, ec_lo, h_lo, s_lo]
        ub = [b_hi, t_hi, ec_hi, h_hi, s_hi]
        starts = []
        for xm in cand_xmids[:3]:
            for s0 in (1.0, 0.5, 2.2):
                starts.append([init_bottom, init_top, xm, 1.2, s0])
        k_params = 5

    best_res = None
    best_cost = float("inf")
    last_err = ""
    for raw_p0 in starts:
        p0 = np.array(
            [np.clip(v, lo + 1e-6, hi - 1e-6) for v, lo, hi in zip(raw_p0, lb, ub, strict=False)],
            dtype=np.float64,
        )
        try:
            res = least_squares(
                _residuals,
                p0,
                bounds=(lb, ub),
                method="trf",
                loss=robust_loss,
                f_scale=f_scale,
                max_nfev=4000,
            )
            if res.success and np.all(np.isfinite(res.x)) and float(res.cost) < best_cost:
                best_cost = float(res.cost)
                best_res = res
        except Exception as exc:
            last_err = str(exc)

    if best_res is None:
        return {
            "model": model,
            "converged": False,
            "message": f"Optimizer did not converge for {model.upper()}: {last_err or 'no feasible start'}",
        }

    b, t, xm, h, s = _unpack(best_res.x)
    log10_ec50 = xmid_to_true_log10_ec50(xm, h, s, direction)
    y_pred = eval_logistic(log_x, b, t, xm, h, s, direction=direction)
    raw_resid = y - y_pred
    ss_res = float(np.sum(raw_resid**2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = float(1.0 - ss_res / ss_tot) if ss_tot > 1e-12 else 0.0
    dof = max(1, n - k_params)
    adj_r2 = float(1.0 - (1.0 - r2) * (n - 1) / dof) if n > k_params + 1 else r2
    rmse = float(np.sqrt(ss_res / n))
    aic, aicc, bic = _aicc_bic(n, k_params, ss_res)

    # Jacobian-based asymptotic covariance matrix for parameter SEs and 95% t-CIs
    se_params: dict[str, float | None] = {
        "bottom": None,
        "top": None,
        "log10_xmid": None,
        "hill_slope": None,
        "asymmetry": None,
    }
    cov_matrix: np.ndarray | None = None
    try:
        J = best_res.jac
        _, svals, vt = np.linalg.svd(J, full_matrices=False)
        thresh = np.finfo(float).eps * max(J.shape) * (svals[0] if len(svals) else 1.0)
        keep = svals > thresh
        if np.any(keep):
            s_inv2 = np.zeros_like(svals)
            s_inv2[keep] = 1.0 / (svals[keep] ** 2)
            # Residual variance estimate in weighted units
            w_resid = best_res.fun
            s2 = float(np.sum(w_resid**2)) / max(1, n - k_params)
            cov_matrix = (vt.T * s_inv2) @ vt * s2
            diag = np.diag(cov_matrix)
            names = ["bottom", "top", "log10_xmid", "hill_slope", "asymmetry"][:k_params]
            for nm, var_v in zip(names, diag, strict=False):
                if np.isfinite(var_v) and var_v >= 0:
                    se_params[nm] = float(math.sqrt(var_v))
    except Exception:
        cov_matrix = None

    t_crit = float(stats.t.ppf(0.975, df=dof)) if dof >= 1 else 1.96
    se_log10_ec50 = se_params["log10_xmid"]
    wald_log10_ci95: list[float] | None = None
    if se_log10_ec50 is not None and math.isfinite(se_log10_ec50) and se_log10_ec50 < 2.5:
        wald_log10_ci95 = [
            float(log10_ec50 - t_crit * se_log10_ec50),
            float(log10_ec50 + t_crit * se_log10_ec50),
        ]

    # Residual diagnostics (use robust MAD-based scale so extreme outliers cannot mask themselves!)
    resid_sd = float(np.std(raw_resid, ddof=1)) if n > 2 else max(rmse, 1e-9)
    mad_scale = float(1.4826 * np.median(np.abs(raw_resid - np.median(raw_resid)))) if n >= 4 else resid_sd
    robust_scale = max(mad_scale, resid_sd * 0.25, 1e-9)
    std_resid = raw_resid / robust_scale
    shapiro_p: float | None = None
    if 3 <= n <= 5000 and resid_sd > 1e-12:
        try:
            _, sp = stats.shapiro(raw_resid)
            shapiro_p = float(sp) if math.isfinite(float(sp)) else None
        except Exception:
            shapiro_p = None

    # Durbin-Watson ordered by dose
    order = np.argsort(log_x)
    ordered_r = raw_resid[order]
    dw = (
        float(np.sum(np.diff(ordered_r) ** 2) / max(np.sum(ordered_r**2), 1e-12))
        if n >= 3
        else None
    )

    return {
        "model": model,
        "converged": True,
        "message": "converged",
        "k_params": k_params,
        "bottom": b,
        "top": t,
        "log10_xmid": xm,
        "log10_ec50": log10_ec50,
        "hill_slope": h,
        "asymmetry": s,
        "r_squared": r2,
        "adj_r_squared": adj_r2,
        "rmse": rmse,
        "aic": aic,
        "aicc": aicc,
        "bic": bic,
        "se_params": se_params,
        "wald_log10_ci95": wald_log10_ci95,
        "residuals": raw_resid.tolist(),
        "standardized_residuals": std_resid.tolist(),
        "predicted": y_pred.tolist(),
        "shapiro_p": shapiro_p,
        "durbin_watson": dw,
        "cov_matrix": cov_matrix,
        "dof": dof,
    }


def warm_start_bootstrap_fit(
    log_x: np.ndarray,
    y: np.ndarray,
    *,
    model: str,
    direction: str,
    init_params: tuple[float, float, float, float, float],
    constrain_bottom: tuple[float, float] | None,
    constrain_top: tuple[float, float] | None,
    hill_bounds: tuple[float, float],
    weighting: str,
    robust_loss: str,
) -> dict[str, Any] | None:
    """Fast single-start warm-started fit from converged parent parameters for biological-replicate bootstrapping."""
    d_min, d_max = float(np.min(log_x)), float(np.max(log_x))
    y_min, y_max = float(np.min(y)), float(np.max(y))
    y_span = max(abs(y_max - y_min), 1e-6)
    b0, t0, xm0, h0, s0 = init_params

    b_lo = constrain_bottom[0] if constrain_bottom else (y_min - 0.6 * y_span)
    b_hi = constrain_bottom[1] if constrain_bottom else (y_max + 0.6 * y_span)
    t_lo = constrain_top[0] if constrain_top else (y_min - 0.6 * y_span)
    t_hi = constrain_top[1] if constrain_top else (y_max + 0.6 * y_span)
    if b_lo >= b_hi:
        b_hi = b_lo + 1e-4
    if t_lo >= t_hi:
        t_hi = t_lo + 1e-4
    ec_lo, ec_hi = d_min - 2.0, d_max + 2.0
    h_lo, h_hi = max(0.05, float(hill_bounds[0])), min(12.0, float(hill_bounds[1]))
    s_lo, s_hi = 0.2, 5.0

    weights = _compute_weights(log_x, y, weighting)
    f_scale = max(0.1 * y_span, 1.0)

    if model == "3pl":
        lb, ub, raw_p0 = [b_lo, t_lo, ec_lo], [b_hi, t_hi, ec_hi], [b0, t0, xm0]
    elif model == "4pl":
        lb, ub, raw_p0 = [b_lo, t_lo, ec_lo, h_lo], [b_hi, t_hi, ec_hi, h_hi], [b0, t0, xm0, h0]
    else:
        lb, ub, raw_p0 = [b_lo, t_lo, ec_lo, h_lo, s_lo], [b_hi, t_hi, ec_hi, h_hi, s_hi], [b0, t0, xm0, h0, s0]

    p0 = np.array(
        [np.clip(v, lo + 1e-6, hi - 1e-6) for v, lo, hi in zip(raw_p0, lb, ub, strict=True)],
        dtype=np.float64,
    )

    def _unpack(theta: np.ndarray) -> tuple[float, float, float, float, float]:
        if model == "3pl":
            return float(theta[0]), float(theta[1]), float(theta[2]), 1.0, 1.0
        if model == "4pl":
            return float(theta[0]), float(theta[1]), float(theta[2]), float(theta[3]), 1.0
        return float(theta[0]), float(theta[1]), float(theta[2]), float(theta[3]), float(theta[4])

    def _resid(theta: np.ndarray) -> np.ndarray:
        b, t, xm, h, s = _unpack(theta)
        return weights * (eval_logistic(log_x, b, t, xm, h, s, direction=direction) - y)

    try:
        res = least_squares(
            _resid, p0, bounds=(lb, ub), method="trf", loss=robust_loss, f_scale=f_scale, max_nfev=800
        )
        if not res.success or not np.all(np.isfinite(res.x)):
            return None
        b, t, xm, h, s = _unpack(res.x)
        return {
            "converged": True,
            "bottom": b,
            "top": t,
            "log10_xmid": xm,
            "log10_ec50": xmid_to_true_log10_ec50(xm, h, s, direction),
            "hill_slope": h,
            "asymmetry": s,
        }
    except Exception:
        return None


def format_threshold_metric(
    log10_val: float | None,
    *,
    d_min: float,
    d_max: float,
    dimension: str,
    display_unit: str,
    curve_valid: bool = True,
    not_reached_reason: str = "Threshold not crossed by fitted response curve",
) -> dict[str, Any]:
    """Format a concentration threshold metric with strict out-of-range / not-reached guardrails."""
    min_disp = from_base_concentration(10.0**d_min, dimension, display_unit)
    max_disp = from_base_concentration(10.0**d_max, dimension, display_unit)

    if not curve_valid:
        return {
            "status": "not_estimable",
            "value_base": None,
            "value_display": None,
            "log10_base": None,
            "p_metric": None,
            "unit": display_unit,
            "display_text": "Not estimable",
            "note": not_reached_reason,
        }

    if log10_val is None or not math.isfinite(log10_val):
        return {
            "status": "not_reached",
            "value_base": None,
            "value_display": None,
            "log10_base": None,
            "p_metric": None,
            "unit": display_unit,
            "display_text": f"> {max_disp:.4g} {display_unit} (not reached)",
            "note": not_reached_reason,
        }

    if log10_val > d_max:
        return {
            "status": "above_tested_range",
            "value_base": None,
            "value_display": None,
            "log10_base": None,
            "p_metric": None,
            "unit": display_unit,
            "display_text": f"> {max_disp:.4g} {display_unit}",
            "note": f"Estimated threshold exceeds highest tested concentration ({max_disp:.4g} {display_unit}).",
        }

    if log10_val < d_min:
        return {
            "status": "below_tested_range",
            "value_base": None,
            "value_display": None,
            "log10_base": None,
            "p_metric": None,
            "unit": display_unit,
            "display_text": f"< {min_disp:.4g} {display_unit}",
            "note": f"Estimated threshold is below lowest tested concentration ({min_disp:.4g} {display_unit}).",
        }

    base_val = 10.0**log10_val
    disp_val = from_base_concentration(base_val, dimension, display_unit)
    p_val = molar_to_p_metric(base_val) if dimension == "molar" else None
    return {
        "status": "in_range",
        "value_base": base_val,
        "value_display": disp_val,
        "log10_base": log10_val,
        "p_metric": p_val,
        "unit": display_unit,
        "display_text": f"{disp_val:.4g} {display_unit}",
        "note": "Within tested concentration range.",
    }


def detect_direction(log_x: np.ndarray, y: np.ndarray, requested: str, normalization: str) -> str:
    """Resolve response direction explicitly (never silently flipping when user specifies a direction)."""
    if requested in {"decreasing", "increasing"}:
        return requested
    if normalization in {"percent_inhibition", "pos_neg_control_inhibition"}:
        return "increasing"
    if normalization in {"percent_viability", "pos_neg_control_viability", "nci60_percent_growth", "gr_value"}:
        # Still check if data strongly increases (e.g. proliferation activator), otherwise default decreasing
        uniq = np.sort(np.unique(log_x))
        if len(uniq) >= 3:
            low_med = float(np.median(y[log_x <= uniq[1]]))
            high_med = float(np.median(y[log_x >= uniq[-2]]))
            y_span = max(float(np.max(y) - np.min(y)), 1e-6)
            if (high_med - low_med) > 0.35 * y_span and high_med > low_med + 15.0:
                return "increasing"
        return "decreasing"
    uniq = np.sort(np.unique(log_x))
    if len(uniq) < 2:
        return "decreasing"
    low_med = float(np.median(y[log_x <= uniq[min(1, len(uniq) - 1)]]))
    high_med = float(np.median(y[log_x >= uniq[max(0, len(uniq) - 2)]]))
    return "decreasing" if low_med >= high_med else "increasing"


def fit_curve_with_comparison(
    log_x: np.ndarray,
    y: np.ndarray,
    *,
    model_type: str = "4pl",
    direction: str = "decreasing",
    constrain_bottom: tuple[float, float] | None = None,
    constrain_top: tuple[float, float] | None = None,
    hill_bounds: tuple[float, float] = (0.2, 6.0),
    weighting: str = "none",
    robust_loss: str = "linear",
) -> dict[str, Any]:
    """Fit requested model plus comparison metrics across 3PL, 4PL, and 5PL (where data permits)."""
    models_to_try = ["3pl", "4pl", "5pl"] if model_type == "auto" else list(dict.fromkeys([model_type, "4pl", "3pl"]))
    n_distinct = len(np.unique(log_x))

    fits: dict[str, dict[str, Any]] = {}
    for m in models_to_try:
        if m == "5pl" and n_distinct < 6:
            fits[m] = {
                "model": "5pl",
                "converged": False,
                "message": "5PL skipped: requires >= 6 distinct positive concentrations.",
            }
            continue
        fits[m] = _fit_single_model(
            log_x,
            y,
            model=m,
            direction=direction,
            constrain_bottom=constrain_bottom,
            constrain_top=constrain_top,
            hill_bounds=hill_bounds,
            weighting=weighting,
            robust_loss=robust_loss,
        )

    comparison: list[dict[str, Any]] = []
    for m in ("3pl", "4pl", "5pl"):
        if m not in fits:
            continue
        f = fits[m]
        comparison.append(
            {
                "model": m.upper(),
                "converged": bool(f.get("converged")),
                "r_squared": round(f["r_squared"], 5) if f.get("r_squared") is not None else None,
                "rmse": round(f["rmse"], 5) if f.get("rmse") is not None else None,
                "aic": round(f["aic"], 3) if f.get("aic") is not None else None,
                "aicc": round(f["aicc"], 3) if f.get("aicc") is not None else None,
                "bic": round(f["bic"], 3) if f.get("bic") is not None else None,
                "message": f.get("message", ""),
            }
        )

    if model_type != "auto":
        chosen = fits[model_type]
        selection_reason = f"User-selected {model_type.upper()} model."
    else:
        # Statistically justified automatic model selection via AICc
        f3, f4, f5 = fits.get("3pl"), fits.get("4pl"), fits.get("5pl")
        chosen = f4 if (f4 and f4.get("converged")) else (f3 if (f3 and f3.get("converged")) else f4 or f3)
        selection_reason = "Default 4PL selected."
        if f3 and f3.get("converged") and f4 and f4.get("converged"):
            if f3.get("aicc") is not None and f4.get("aicc") is not None:
                if f4["aicc"] < f3["aicc"] - 2.0:
                    chosen = f4
                    selection_reason = "4PL selected over 3PL (AICc improved by >= 2.0)."
                else:
                    chosen = f3
                    selection_reason = "3PL selected (parsimonious; 4PL AICc improvement < 2.0)."
        if (
            f5
            and f5.get("converged")
            and n_distinct >= 7
            and chosen
            and chosen.get("aicc") is not None
            and f5.get("aicc") is not None
            and f5["aicc"] < chosen["aicc"] - 2.0
        ):
            chosen = f5
            selection_reason = "5PL selected over 4PL (statistically justified: >=7 doses and AICc improved by >= 2.0)."

    return {
        "selected": chosen,
        "selection_reason": selection_reason,
        "model_comparison": comparison,
    }


def compute_prediction_grid(
    fit: dict[str, Any],
    *,
    d_min: float,
    d_max: float,
    direction: str,
    dimension: str,
    display_unit: str,
    n_points: int = 80,
    bootstrap_curves: list[np.ndarray] | None = None,
) -> list[dict[str, Any]]:
    """Build smooth prediction grid with optional 95% confidence band."""
    grid_x = np.linspace(d_min, d_max, n_points)
    b = fit["bottom"]
    t = fit["top"]
    xm = fit["log10_xmid"]
    h = fit["hill_slope"]
    s = fit["asymmetry"]
    pred = eval_logistic(grid_x, b, t, xm, h, s, direction=direction)

    band_lo: np.ndarray | None = None
    band_hi: np.ndarray | None = None
    if bootstrap_curves and len(bootstrap_curves) >= 15:
        stack = np.vstack(bootstrap_curves)
        band_lo = np.percentile(stack, 2.5, axis=0)
        band_hi = np.percentile(stack, 97.5, axis=0)
    elif fit.get("cov_matrix") is not None:
        # Delta-method approximate 95% prediction CI band using finite-difference Jacobian on grid
        try:
            cov = fit["cov_matrix"]
            k = fit["k_params"]
            theta = np.array([b, t, xm, h, s][:k], dtype=np.float64)
            eps = 1e-5
            J_grid = np.zeros((n_points, k), dtype=np.float64)
            for j in range(k):
                step = max(abs(theta[j]) * eps, 1e-6)
                t_plus = theta.copy()
                t_plus[j] += step
                t_minus = theta.copy()
                t_minus[j] -= step
                p_vals = list(t_plus) + [1.0] * (5 - k)
                m_vals = list(t_minus) + [1.0] * (5 - k)
                if k == 3:
                    p_vals = [t_plus[0], t_plus[1], t_plus[2], 1.0, 1.0]
                    m_vals = [t_minus[0], t_minus[1], t_minus[2], 1.0, 1.0]
                elif k == 4:
                    p_vals = [t_plus[0], t_plus[1], t_plus[2], t_plus[3], 1.0]
                    m_vals = [t_minus[0], t_minus[1], t_minus[2], t_minus[3], 1.0]
                J_grid[:, j] = (
                    eval_logistic(grid_x, *p_vals, direction=direction)
                    - eval_logistic(grid_x, *m_vals, direction=direction)
                ) / (2.0 * step)
            var_grid = np.einsum("ij,jk,ik->i", J_grid, cov, J_grid)
            se_grid = np.sqrt(np.maximum(var_grid, 0.0))
            t_crit = float(stats.t.ppf(0.975, df=max(1, fit.get("dof", 1))))
            band_lo = pred - t_crit * se_grid
            band_hi = pred + t_crit * se_grid
        except Exception:
            band_lo = None
            band_hi = None

    grid: list[dict[str, Any]] = []
    for i, (gx, gy) in enumerate(zip(grid_x, pred, strict=False)):
        base_c = 10.0 ** float(gx)
        grid.append(
            {
                "log10_conc_base": float(gx),
                "concentration_base": base_c,
                "concentration_display": from_base_concentration(base_c, dimension, display_unit),
                "predicted": float(gy),
                "ci95_low": float(band_lo[i]) if (band_lo is not None and math.isfinite(float(band_lo[i]))) else None,
                "ci95_high": float(band_hi[i]) if (band_hi is not None and math.isfinite(float(band_hi[i]))) else None,
            }
        )
    return grid


def compute_trapezoidal_auc(
    sorted_log_x: np.ndarray,
    dose_means: np.ndarray,
    *,
    log_range: tuple[float, float] | None = None,
    baseline_ref: float | None = None,
) -> dict[str, Any]:
    """Compute trapezoidal AUC, range-normalized AUC, and Activity Area (AOC) over log10 concentration."""
    if len(sorted_log_x) < 2:
        return {
            "auc_raw": None,
            "auc_normalized": None,
            "activity_area": None,
            "log10_range": None,
            "range_width": None,
            "common_range_used": False,
        }
    xs = sorted_log_x.astype(np.float64)
    ys = dose_means.astype(np.float64)
    clipped = False
    if log_range is not None:
        r_lo, r_hi = float(log_range[0]), float(log_range[1])
        if r_lo >= xs[0] - 1e-9 and r_hi <= xs[-1] + 1e-9 and r_hi > r_lo:
            inner = (xs > r_lo) & (xs < r_hi)
            grid_x = np.concatenate([[r_lo], xs[inner], [r_hi]])
            grid_y = np.interp(grid_x, xs, ys)
            xs, ys = grid_x, grid_y
            clipped = True
    width = float(xs[-1] - xs[0])
    if width <= 1e-12:
        return {
            "auc_raw": None,
            "auc_normalized": None,
            "activity_area": None,
            "log10_range": [float(xs[0]), float(xs[-1])],
            "range_width": 0.0,
            "common_range_used": clipped,
        }
    auc_raw = float(np.trapezoid(ys, xs))
    auc_norm = auc_raw / width
    activity_area = (float(baseline_ref) - auc_norm) if baseline_ref is not None else None
    return {
        "auc_raw": round(auc_raw, 6),
        "auc_normalized": round(auc_norm, 6),
        "activity_area": round(activity_area, 6) if activity_area is not None else None,
        "log10_range": [round(float(xs[0]), 6), round(float(xs[-1]), 6)],
        "range_width": round(width, 6),
        "common_range_used": clipped,
    }
