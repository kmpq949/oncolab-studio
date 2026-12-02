"""Time-Course Kinetic Proliferation & Cytotoxicity Analyzer (Phase 9).

Supports Incucyte confluence / cell-count / cytotoxicity kinetic tables:
- Exponential growth rate k (h^-1) and exact doubling time Td = ln(2)/k via OLS/nonlinear fit
- Verhulst logistic growth modeling N(t) = K / (1 + ((K-N0)/N0) * exp(-r*t))
- Time-integrated kinetic AUC (trapezoidal) and time-to-50% confluence (t50)
- Time-resolved Hafner Growth Rate GR(t) relative to vehicle k_ctrl
- Kinetic dose-response 4PL pharmacology (GR50 & Kinetic AUC IC50)
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from scipy import optimize

from backend.modules.pharmacology.models import PharmacologyConfig
from backend.modules.pharmacology.pipeline import run_pharmacology_analysis


class TimeCourseConfig(BaseModel):
    time_col: str = "time_h"
    compound_col: str = "compound"
    concentration_col: str = "concentration"
    value_col: str = "confluence_pct"
    replicate_col: str = "biological_replicate"
    vehicle_label: str = "DMSO"
    carrying_capacity_max: float = Field(default=100.0, gt=10.0)


def _fit_exponential(t: np.ndarray, y: np.ndarray) -> tuple[float, float, float]:
    """Fit N(t) = N0 * exp(k * t) on positive signal points; return (n0, k_per_h, r2)."""
    mask = np.isfinite(t) & np.isfinite(y) & (y > 0)
    if np.sum(mask) < 3:
        return float(y[0]) if len(y) else 1.0, 0.0, 0.0
    tm, ym = t[mask], y[mask]
    log_y = np.log(ym)
    slope, intercept = np.polyfit(tm, log_y, 1)
    n0 = float(math.exp(intercept))
    pred = n0 * np.exp(slope * tm)
    ss_res = float(np.sum((ym - pred) ** 2))
    ss_tot = float(np.sum((ym - np.mean(ym)) ** 2))
    r2 = 1.0 - ss_res / max(ss_tot, 1e-12)
    return n0, float(slope), max(-1.0, min(1.0, r2))


def _fit_logistic(t: np.ndarray, y: np.ndarray, k_cap: float) -> dict[str, Any]:
    """Fit Verhulst logistic growth model N(t) = K / (1 + ((K-N0)/N0)*exp(-r*t))."""
    if len(t) < 4:
        return {"converged": False}

    def _model(tv: np.ndarray, k_val: float, r_val: float, n0_val: float) -> np.ndarray:
        return k_val / (1.0 + ((k_val - n0_val) / max(n0_val, 1e-6)) * np.exp(-r_val * tv))

    y0 = max(float(y[0]), 0.5)
    ymax = max(float(np.max(y)), y0 + 1.0)
    try:
        popt, _ = optimize.curve_fit(
            _model,
            t,
            y,
            p0=[min(k_cap, ymax * 1.1), 0.03, y0],
            bounds=([y0 * 0.5, -0.2, 0.05], [k_cap * 1.25, 0.35, k_cap]),
            maxfev=3000,
        )
        pred = _model(t, *popt)
        ss_res = float(np.sum((y - pred) ** 2))
        ss_tot = float(np.sum((y - np.mean(y)) ** 2))
        r2 = 1.0 - ss_res / max(ss_tot, 1e-12)
        return {
            "converged": True,
            "carrying_capacity_K": round(float(popt[0]), 2),
            "growth_rate_r": round(float(popt[1]), 5),
            "initial_N0": round(float(popt[2]), 2),
            "r_squared": round(max(-1.0, min(1.0, r2)), 4),
            "curve_y": [round(float(v), 2) for v in pred],
        }
    except Exception:
        return {"converged": False}


def generate_synthetic_time_course_dataset(seed: int = 2026) -> pd.DataFrame:
    """Generate a deterministic 96-hour Incucyte oncology kinetic dataset (Cytotoxic ATRi vs Cytostatic CDK4/6i, 3 bio reps)."""
    rng = np.random.default_rng(seed)
    times = np.arange(0, 100, 8, dtype=np.float64)  # 0..96h every 8h
    concs = [0.0, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0]
    compounds = [
        ("ONC-101_ATRi", 0.25, -0.022),      # Cytotoxic: negative growth rate at high dose
        ("ONC-204_CDK46i", 0.35, 0.001),     # Cytostatic: growth rate approaches 0 without lysis
    ]

    rows: list[dict[str, Any]] = []
    k_ctrl = 0.026  # ~26.7h doubling time
    K_cap = 95.0
    n0_base = 12.0

    for rep in range(1, 4):
        n0_rep = n0_base * rng.uniform(0.95, 1.05)
        for comp, ic50, k_min in compounds:
            for conc in concs:
                if conc == 0.0:
                    k_eff = k_ctrl
                    cname = "DMSO"
                else:
                    eff = 1.0 / (1.0 + (ic50 / conc) ** 1.4)
                    k_eff = k_ctrl + (k_min - k_ctrl) * eff
                    cname = comp
                for t in times:
                    if k_eff >= 0:
                        # Verhulst logistic trajectory
                        val = K_cap / (1.0 + ((K_cap - n0_rep) / n0_rep) * math.exp(-k_eff * float(t)))
                    else:
                        # Cytotoxic net cell loss after 12h onset delay
                        t_eff = max(0.0, float(t) - 12.0)
                        val = n0_rep * math.exp(k_eff * t_eff)
                    noisy = max(0.5, val + float(rng.normal(0.0, 0.9)))
                    rows.append(
                        {
                            "time_h": float(t),
                            "compound": cname if conc == 0.0 else comp,
                            "series_group": comp,
                            "concentration": conc,
                            "concentration_unit": "uM",
                            "control_type": "vehicle" if conc == 0.0 else "treatment",
                            "biological_replicate": f"BioRep_{rep}",
                            "confluence_pct": round(noisy, 2),
                        }
                    )
    return pd.DataFrame(rows)


def analyze_time_course_dataframe(df: pd.DataFrame, config: TimeCourseConfig | None = None) -> dict[str, Any]:
    """Analyze kinetic trajectories, compute doubling times, GR(t), AUC, and kinetic dose-response fits."""
    cfg = config or TimeCourseConfig()
    work = df.copy()
    work[cfg.time_col] = pd.to_numeric(work[cfg.time_col], errors="coerce")
    work[cfg.value_col] = pd.to_numeric(work[cfg.value_col], errors="coerce")
    work[cfg.concentration_col] = pd.to_numeric(work[cfg.concentration_col], errors="coerce").fillna(0.0)
    work = work.dropna(subset=[cfg.time_col, cfg.value_col])

    # Estimate vehicle control growth rate k_ctrl (from concentration == 0 or compound == vehicle_label)
    veh_df = work[(work[cfg.concentration_col] == 0.0) | (work[cfg.compound_col].astype(str) == cfg.vehicle_label)]
    veh_mean = veh_df.groupby(cfg.time_col, as_index=False)[cfg.value_col].mean().sort_values(cfg.time_col)
    veh_ts = veh_mean[cfg.time_col].to_numpy(dtype=np.float64)
    veh_ys = veh_mean[cfg.value_col].to_numpy(dtype=np.float64)
    veh_log_fit = _fit_logistic(veh_ts, veh_ys, cfg.carrying_capacity_max)
    # Fit exponential on sub-confluent log phase (<45% carrying capacity) to avoid contact-inhibition bias
    early_veh = veh_mean[veh_mean[cfg.value_col] < cfg.carrying_capacity_max * 0.45]
    if len(early_veh) < 3:
        early_veh = veh_mean
    _, k_exp_ctrl, r2_veh = _fit_exponential(early_veh[cfg.time_col].to_numpy(), early_veh[cfg.value_col].to_numpy())
    if veh_log_fit.get("converged") and (veh_log_fit.get("r_squared") or 0.0) >= 0.95 and (veh_log_fit.get("growth_rate_r") or 0.0) > 1e-4:
        k_ctrl = float(veh_log_fit["growth_rate_r"])
        r2_veh = float(veh_log_fit["r_squared"])
    else:
        k_ctrl = k_exp_ctrl
    td_ctrl = round(math.log(2.0) / k_ctrl, 2) if k_ctrl > 1e-5 else None

    series_list: list[dict[str, Any]] = []
    rep_auc_records: list[dict[str, Any]] = []
    group_col = "series_group" if "series_group" in work.columns else cfg.compound_col

    for (grp_name, conc), sub in work.groupby([group_col, cfg.concentration_col], sort=True):
        mean_traj = sub.groupby(cfg.time_col, as_index=False)[cfg.value_col].agg(["mean", "std"]).reset_index()
        mean_traj = mean_traj.sort_values(cfg.time_col)
        ts = mean_traj[cfg.time_col].to_numpy(dtype=np.float64)
        ys = mean_traj["mean"].to_numpy(dtype=np.float64)
        sds = mean_traj["std"].fillna(0.0).to_numpy(dtype=np.float64)

        # Fit exponential on early growth window if growing, else full window
        fit_mask = ys < cfg.carrying_capacity_max * 0.72 if np.max(ys) > ys[0] else np.ones_like(ys, dtype=bool)
        if int(np.sum(fit_mask)) < 3:
            fit_mask = np.ones_like(ys, dtype=bool)
        _, k_val, exp_r2 = _fit_exponential(ts[fit_mask], ys[fit_mask])
        td = round(math.log(2.0) / k_val, 2) if k_val > 1e-4 else None
        log_fit = _fit_logistic(ts, ys, cfg.carrying_capacity_max)
        auc_val = float(np.trapezoid(ys, ts)) if len(ts) >= 2 else 0.0

        # Hafner kinetic Growth Rate GR = 2^(k / k_ctrl) - 1
        gr_val = None
        if k_ctrl > 1e-5:
            ratio = max(-4.0, min(2.0, k_val / k_ctrl))
            gr_val = round(float(2.0**ratio - 1.0), 3)

        # Time to 50% confluence
        above50 = np.where(ys >= 50.0)[0]
        t50 = round(float(ts[above50[0]]), 1) if len(above50) > 0 else None

        phenotype = (
            "cytotoxic"
            if (gr_val is not None and gr_val < -0.15)
            else ("cytostatic" if (gr_val is not None and gr_val <= 0.30) else "proliferating")
        )

        series_list.append(
            {
                "series_id": f"{grp_name}_{conc:g}uM",
                "compound": str(grp_name),
                "concentration": float(conc),
                "growth_rate_k_per_h": round(k_val, 5),
                "doubling_time_h": td,
                "exp_r_squared": round(exp_r2, 4),
                "kinetic_auc": round(auc_val, 1),
                "t50_confluence_h": t50,
                "kinetic_gr": gr_val,
                "phenotype": phenotype,
                "logistic_fit": log_fit,
                "time_h": [round(float(v), 2) for v in ts],
                "mean_value": [round(float(v), 2) for v in ys],
                "sd_value": [round(float(v), 2) for v in sds],
            }
        )

        # Per-biological-replicate kinetic AUC for replicate-aware dose-response fitting
        rep_col = cfg.replicate_col if cfg.replicate_col in sub.columns else None
        if rep_col:
            for rep_id, rsub in sub.groupby(rep_col):
                rsub = rsub.sort_values(cfg.time_col)
                r_auc = float(np.trapezoid(rsub[cfg.value_col].to_numpy(), rsub[cfg.time_col].to_numpy()))
                rep_auc_records.append(
                    {
                        "plate_id": f"{grp_name}_{rep_id}",
                        "well": f"A{int(conc * 100) % 96 + 1:02d}",
                        "compound": "DMSO" if conc == 0.0 else str(grp_name),
                        "concentration": float(conc),
                        "concentration_unit": "uM",
                        "control_type": "vehicle" if conc == 0.0 else "treatment",
                        "cell_line": "Kinetic_Model",
                        "time_point": f"{int(np.max(ts))}h_AUC",
                        "biological_replicate": str(rep_id),
                        "technical_replicate": "1",
                        "response": r_auc,
                    }
                )

    # Kinetic AUC 4PL pharmacology per compound
    kinetic_pharmacology: list[dict[str, Any]] = []
    if rep_auc_records:
        rdf = pd.DataFrame(rep_auc_records)
        try:
            pharm = run_pharmacology_analysis(
                rdf,
                {
                    "plate_id": "plate_id",
                    "well": "well",
                    "compound": "compound",
                    "concentration": "concentration",
                    "concentration_unit": "concentration_unit",
                    "control_type": "control_type",
                    "cell_line": "cell_line",
                    "time_point": "time_point",
                    "biological_replicate": "biological_replicate",
                    "technical_replicate": "technical_replicate",
                    "response": "response",
                },
                PharmacologyConfig(normalization_method="percent_viability", subtract_blank=False, bootstrap_n=30),
            )
            kinetic_pharmacology = pharm.get("ranking_table", [])
        except Exception:
            kinetic_pharmacology = []

    return {
        "module_id": "time_course",
        "module_version": "1.0.0",
        "vehicle_summary": {
            "growth_rate_k_per_h": round(k_ctrl, 5),
            "doubling_time_h": td_ctrl,
            "r_squared": round(r2_veh, 4),
        },
        "series": series_list,
        "kinetic_pharmacology": kinetic_pharmacology,
    }
