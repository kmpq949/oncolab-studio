"""Verified Drug Combination & Synergy Engine (HSA, Bliss, Loewe Additivity, ZIP) + synthetic oncology benchmark generator."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import brentq

from backend.modules.pharmacology.fitting import (
    eval_logistic,
    fit_curve_with_comparison,
    solve_crossing_log10,
)
from backend.modules.synergy.models import SYNERGY_METRIC_DEFINITIONS, SynergyConfig


def _fit_monotherapy_4pl(concs: np.ndarray, inhib_frac: np.ndarray) -> dict[str, Any] | None:
    """Fit increasing 4PL curve on fractional inhibition [0, 1] over positive concentrations."""
    mask = (concs > 0) & np.isfinite(concs) & np.isfinite(inhib_frac)
    if int(np.sum(mask)) < 3:
        return None
    lx = np.log10(concs[mask])
    y = np.clip(inhib_frac[mask], 0.0, 1.0)
    model_t = "4pl" if len(np.unique(lx)) >= 4 else "3pl"
    bundle = fit_curve_with_comparison(
        lx,
        y,
        model_type=model_t,
        direction="increasing",
        constrain_bottom=(0.0, 0.25),
        constrain_top=(0.05, 1.0),
        hill_bounds=(0.2, 6.0),
    )
    sel = bundle["selected"]
    if not sel or not sel.get("converged"):
        return None
    return sel


def _eval_mono(fit: dict[str, Any] | None, conc: float, fallback_map: dict[float, float]) -> float:
    if conc <= 0:
        return 0.0
    if fit is None:
        return float(np.clip(fallback_map.get(conc, 0.0), 0.0, 1.0))
    val = float(
        eval_logistic(
            np.array([math.log10(conc)]),
            fit["bottom"],
            fit["top"],
            fit["log10_xmid"],
            fit["hill_slope"],
            fit["asymmetry"],
            direction="increasing",
        )[0]
    )
    return float(np.clip(val, 0.0, 1.0))


def _loewe_expected_effect(
    a: float,
    b: float,
    fit_a: dict[str, Any] | None,
    fit_b: dict[str, Any] | None,
    ea_obs: float,
    eb_obs: float,
) -> tuple[float, bool]:
    """Solve Loewe additivity equation a/f_A^-1(y) + b/f_B^-1(y) = 1 via Brent's root-finder.

    Returns (expected_effect_frac, used_generalized_fallback).
    """
    if a <= 0 and b <= 0:
        return 0.0, False
    if a <= 0:
        return eb_obs, False
    if b <= 0:
        return ea_obs, False
    if fit_a is None or fit_b is None:
        return max(ea_obs, eb_obs), True

    ba, ta = float(fit_a["bottom"]), float(fit_a["top"])
    bb, tb = float(fit_b["bottom"]), float(fit_b["top"])
    e_lo = max(min(ba, bb), 1e-6)
    e_hi = min(max(ta, tb), 1.0) - 1e-6
    if e_hi <= e_lo + 1e-6:
        return max(ea_obs, eb_obs), True

    generalized = False

    def _ci_minus_one(y: float) -> float:
        nonlocal generalized
        term_a = 0.0
        if ba < y < ta:
            la = solve_crossing_log10(
                ba, ta, fit_a["log10_xmid"], fit_a["hill_slope"], fit_a["asymmetry"], y, "increasing"
            )
            if la is not None:
                term_a = a / (10.0**la)
        elif y <= ba:
            term_a = 1e6
        else:
            # y >= ta: drug A alone cannot achieve y -> generalized Loewe limit 1/inf = 0
            generalized = True
            term_a = 0.0

        term_b = 0.0
        if bb < y < tb:
            lb = solve_crossing_log10(
                bb, tb, fit_b["log10_xmid"], fit_b["hill_slope"], fit_b["asymmetry"], y, "increasing"
            )
            if lb is not None:
                term_b = b / (10.0**lb)
        elif y <= bb:
            term_b = 1e6
        else:
            generalized = True
            term_b = 0.0

        return (term_a + term_b) - 1.0

    # Evaluate at bracket endpoints
    f_lo = _ci_minus_one(e_lo)
    f_hi = _ci_minus_one(e_hi)
    if f_lo * f_hi < 0:
        try:
            root = float(brentq(_ci_minus_one, e_lo, e_hi, xtol=1e-6, maxiter=100))
            return float(np.clip(root, 0.0, 1.0)), generalized
        except Exception:
            pass

    # If both drugs have same sign at bounds, return closest physical boundary (max single agent or e_hi)
    if f_hi >= 0:
        return float(np.clip(e_hi, 0.0, 1.0)), True
    return float(np.clip(max(ea_obs, eb_obs), 0.0, 1.0)), True


def _most_synergistic_area(delta_matrix: np.ndarray) -> dict[str, Any]:
    """Find contiguous 3x3 (or 2x2 for smaller grids) submatrix with highest mean synergy score."""
    nr, nc = delta_matrix.shape
    # Exclude row 0 and col 0 (monotherapy edges) when matrix >= 3x3
    sub = delta_matrix[1:, 1:] if (nr >= 3 and nc >= 3) else delta_matrix
    sr, sc = sub.shape
    win_r = min(3, sr)
    win_c = min(3, sc)
    if win_r == 0 or win_c == 0:
        return {"msa_score": None, "window_shape": [0, 0]}

    best = -float("inf")
    best_pos = (0, 0)
    for r in range(sr - win_r + 1):
        for c in range(sc - win_c + 1):
            patch = sub[r : r + win_r, c : c + win_c]
            vals = patch[np.isfinite(patch)]
            if vals.size == 0:
                continue
            m = float(np.mean(vals))
            if m > best:
                best = m
                best_pos = (r + (1 if nr >= 3 else 0), c + (1 if nc >= 3 else 0))

    return {
        "msa_score": round(best, 3) if math.isfinite(best) else None,
        "window_shape": [win_r, win_c],
        "start_indices": list(best_pos),
    }


def _summarize_model(
    delta: np.ndarray,
    *,
    synergy_thresh: float,
    antagonism_thresh: float,
) -> dict[str, Any]:
    """Compute mean score, 95% CI, one-sample t-test p-value, MSA, and classification on combination cells (a>0, b>0)."""
    nr, nc = delta.shape
    combo = delta[1:, 1:] if (nr >= 2 and nc >= 2) else delta
    vals = combo[np.isfinite(combo)].ravel()
    if vals.size == 0:
        return {
            "mean_score": None,
            "sd_score": None,
            "ci95": None,
            "p_value": None,
            "max_synergy": None,
            "min_antagonism": None,
            "msa": _most_synergistic_area(delta),
            "classification": "insufficient_data",
        }
    mean_v = float(np.mean(vals))
    sd_v = float(np.std(vals, ddof=1)) if vals.size >= 2 else 0.0
    ci95 = None
    p_val = None
    if vals.size >= 2 and sd_v > 1e-12:
        t_stat, p_raw = stats.ttest_1samp(vals, 0.0)
        p_val = float(p_raw) if math.isfinite(float(p_raw)) else None
        sem = sd_v / math.sqrt(vals.size)
        t_crit = float(stats.t.ppf(0.975, df=vals.size - 1))
        ci95 = [round(mean_v - t_crit * sem, 3), round(mean_v + t_crit * sem, 3)]

    if mean_v > synergy_thresh:
        cls = "synergistic"
    elif mean_v < antagonism_thresh:
        cls = "antagonistic"
    else:
        cls = "additive"

    return {
        "mean_score": round(mean_v, 3),
        "sd_score": round(sd_v, 3),
        "ci95": ci95,
        "p_value": round(p_val, 6) if p_val is not None else None,
        "max_synergy": round(float(np.max(vals)), 3),
        "min_antagonism": round(float(np.min(vals)), 3),
        "msa": _most_synergistic_area(delta),
        "classification": cls,
    }


def _resolve_col(df: pd.DataFrame, preferred: str, aliases: list[str]) -> str | None:
    if preferred in df.columns:
        return preferred
    lower_map = {str(c).strip().lower(): str(c) for c in df.columns}
    for alias in [preferred, *aliases]:
        if alias.lower() in lower_map:
            return lower_map[alias.lower()]
    return None


def analyze_drug_combination(df: pd.DataFrame, config: SynergyConfig) -> dict[str, Any]:
    """Analyze one or more Drug A × Drug B combination matrices under HSA, Bliss, Loewe, and ZIP models."""
    col_da = _resolve_col(df, config.drug_a_col, ["compound_a", "compound", "drug1", "drug_1"])
    col_ca = _resolve_col(df, config.conc_a_col, ["concentration_a", "concentration", "conc1", "conc_1"])
    col_db = _resolve_col(df, config.drug_b_col, ["compound_b", "drug2", "drug_2"])
    col_cb = _resolve_col(df, config.conc_b_col, ["concentration_b", "conc2", "conc_2"])
    col_resp = _resolve_col(df, config.response_col, ["viability", "inhibition", "value", "normalized_response"])
    col_rep = _resolve_col(df, config.replicate_col, ["biological_replicate", "rep", "plate_id"])
    col_cell = _resolve_col(df, config.cell_line_col, ["cell_model", "model"])

    if not all([col_da, col_ca, col_db, col_cb, col_resp]):
        raise ValueError(
            "Combination synergy analysis requires Drug A, Conc A, Drug B, Conc B, and Response columns."
        )

    work = df.copy()
    work["_da"] = work[col_da].astype(str).str.strip()
    work["_db"] = work[col_db].astype(str).str.strip()
    work["_ca"] = pd.to_numeric(work[col_ca], errors="coerce")
    work["_cb"] = pd.to_numeric(work[col_cb], errors="coerce")
    work["_resp"] = pd.to_numeric(work[col_resp], errors="coerce")
    work["_rep"] = work[col_rep].astype(str).str.strip() if col_rep else "Rep_1"
    work["_cell"] = work[col_cell].astype(str).str.strip() if col_cell else "All Models"

    work = work.dropna(subset=["_ca", "_cb", "_resp"])
    if config.response_mode == "viability_pct":
        work["_inhib_pct"] = 100.0 - work["_resp"]
    else:
        work["_inhib_pct"] = work["_resp"]
    work["_inhib_frac"] = work["_inhib_pct"] / 100.0

    # Group by unique drug pair + cell line
    pair_results: list[dict[str, Any]] = []
    # Filter out pure DMSO-labeled rows where _db is empty when inferring pair names, then include (0,0) controls per cell line
    pair_keys = sorted(
        {
            (r["_da"], r["_db"], r["_cell"])
            for _, r in work.iterrows()
            if r["_da"] and r["_db"] and r["_da"].lower() != "dmso" and r["_db"].lower() != "dmso"
        }
    )

    for drug_a, drug_b, cell_line in pair_keys:
        sub = work[
            (work["_cell"] == cell_line)
            & (
                ((work["_da"] == drug_a) & (work["_db"] == drug_b))
                | ((work["_ca"] == 0) & (work["_cb"] == 0) & (work["_da"].isin([drug_a, "DMSO", "vehicle"])))
            )
        ]
        concs_a = sorted({float(v) for v in sub["_ca"].tolist()})
        concs_b = sorted({float(v) for v in sub["_cb"].tolist()})
        if len(concs_a) < 2 or len(concs_b) < 2:
            continue

        nr, nc = len(concs_a), len(concs_b)
        obs_mat = np.full((nr, nc), np.nan, dtype=np.float64)
        sd_mat = np.full((nr, nc), np.nan, dtype=np.float64)
        n_mat = np.zeros((nr, nc), dtype=int)

        a_idx = {v: i for i, v in enumerate(concs_a)}
        b_idx = {v: j for j, v in enumerate(concs_b)}
        rep_matrices: dict[str, np.ndarray] = {}

        for (ca, cb), grp in sub.groupby(["_ca", "_cb"]):
            i, j = a_idx[float(ca)], b_idx[float(cb)]
            vals = grp["_inhib_frac"].to_numpy(dtype=np.float64)
            obs_mat[i, j] = float(np.mean(vals))
            sd_mat[i, j] = float(np.std(vals, ddof=1)) if len(vals) >= 2 else 0.0
            n_mat[i, j] = int(len(vals))
            for rep_id, rgrp in grp.groupby("_rep"):
                rmat = rep_matrices.setdefault(str(rep_id), np.full((nr, nc), np.nan, dtype=np.float64))
                rmat[i, j] = float(np.mean(rgrp["_inhib_frac"].to_numpy(dtype=np.float64)))

        # Replicate consistency across replicate matrices
        rep_corrs: list[float] = []
        rep_ids = sorted(rep_matrices.keys())
        for idx1 in range(len(rep_ids)):
            for idx2 in range(idx1 + 1, len(rep_ids)):
                m1, m2 = rep_matrices[rep_ids[idx1]].ravel(), rep_matrices[rep_ids[idx2]].ravel()
                ok = np.isfinite(m1) & np.isfinite(m2)
                if int(np.sum(ok)) >= 4 and np.std(m1[ok]) > 1e-9 and np.std(m2[ok]) > 1e-9:
                    r_val, _ = stats.pearsonr(m1[ok], m2[ok])
                    if math.isfinite(float(r_val)):
                        rep_corrs.append(float(r_val))

        # Monotherapy edges (b=0 -> col 0; a=0 -> row 0)
        has_zero_a = concs_a[0] == 0.0
        has_zero_b = concs_b[0] == 0.0
        mono_a_map = {concs_a[i]: float(np.clip(obs_mat[i, 0], 0.0, 1.0)) for i in range(nr) if has_zero_b and math.isfinite(obs_mat[i, 0])}
        mono_b_map = {concs_b[j]: float(np.clip(obs_mat[0, j], 0.0, 1.0)) for j in range(nc) if has_zero_a and math.isfinite(obs_mat[0, j])}

        fit_a = _fit_monotherapy_4pl(
            np.array(list(mono_a_map.keys()), dtype=np.float64),
            np.array(list(mono_a_map.values()), dtype=np.float64),
        )
        fit_b = _fit_monotherapy_4pl(
            np.array(list(mono_b_map.keys()), dtype=np.float64),
            np.array(list(mono_b_map.values()), dtype=np.float64),
        )

        # Conditional fits for ZIP (along Drug A at each fixed b, and along Drug B at each fixed a)
        zip_a_given_b = np.copy(obs_mat)
        zip_b_given_a = np.copy(obs_mat)
        for j in range(nc):
            col_c = np.array(concs_a, dtype=np.float64)
            col_y = obs_mat[:, j]
            cf = _fit_monotherapy_4pl(col_c, col_y)
            if cf is not None:
                for i, ca in enumerate(concs_a):
                    if ca > 0:
                        zip_a_given_b[i, j] = _eval_mono(cf, ca, mono_a_map)
        for i in range(nr):
            row_c = np.array(concs_b, dtype=np.float64)
            row_y = obs_mat[i, :]
            rf = _fit_monotherapy_4pl(row_c, row_y)
            if rf is not None:
                for j, cb in enumerate(concs_b):
                    if cb > 0:
                        zip_b_given_a[i, j] = _eval_mono(rf, cb, mono_b_map)

        exp_hsa = np.full((nr, nc), np.nan)
        exp_bliss = np.full((nr, nc), np.nan)
        exp_loewe = np.full((nr, nc), np.nan)
        exp_zip = np.full((nr, nc), np.nan)
        delta_hsa = np.full((nr, nc), np.nan)
        delta_bliss = np.full((nr, nc), np.nan)
        delta_loewe = np.full((nr, nc), np.nan)
        delta_zip = np.full((nr, nc), np.nan)
        loewe_generalized_count = 0

        for i, ca in enumerate(concs_a):
            for j, cb in enumerate(concs_b):
                y_obs = obs_mat[i, j]
                if not math.isfinite(y_obs):
                    continue
                ea_obs = float(np.clip(mono_a_map.get(ca, 0.0), 0.0, 1.0)) if ca > 0 else 0.0
                eb_obs = float(np.clip(mono_b_map.get(cb, 0.0), 0.0, 1.0)) if cb > 0 else 0.0
                ea_fit = _eval_mono(fit_a, ca, mono_a_map)
                eb_fit = _eval_mono(fit_b, cb, mono_b_map)

                # 1. HSA
                e_hsa = max(ea_obs, eb_obs)
                exp_hsa[i, j] = e_hsa
                delta_hsa[i, j] = 100.0 * (y_obs - e_hsa)

                # 2. Bliss Independence
                e_bliss = ea_obs + eb_obs - ea_obs * eb_obs
                exp_bliss[i, j] = e_bliss
                delta_bliss[i, j] = 100.0 * (y_obs - e_bliss)

                # 3. Loewe Additivity (Brent root-finding)
                e_loewe, gen_flag = _loewe_expected_effect(ca, cb, fit_a, fit_b, ea_fit, eb_fit)
                if gen_flag and ca > 0 and cb > 0:
                    loewe_generalized_count += 1
                exp_loewe[i, j] = e_loewe
                delta_loewe[i, j] = 100.0 * (y_obs - e_loewe)

                # 4. ZIP (Yadav et al. 2015)
                e_zip_expected = ea_fit + eb_fit - ea_fit * eb_fit
                exp_zip[i, j] = e_zip_expected
                if ca == 0 or cb == 0:
                    delta_zip[i, j] = 0.0
                else:
                    y_zip_smooth = 0.5 * (zip_a_given_b[i, j] + zip_b_given_a[i, j])
                    delta_zip[i, j] = 100.0 * (y_zip_smooth - e_zip_expected)

        def _mat_to_list(mat: np.ndarray, scale: float = 1.0) -> list[list[float | None]]:
            return [
                [round(float(v * scale), 3) if math.isfinite(v) else None for v in row]
                for row in mat
            ]

        models_out = {
            "hsa": {
                "summary": _summarize_model(
                    delta_hsa,
                    synergy_thresh=config.synergy_threshold,
                    antagonism_thresh=config.antagonism_threshold,
                ),
                "delta_matrix": _mat_to_list(delta_hsa),
                "expected_inhibition_pct": _mat_to_list(exp_hsa, 100.0),
            },
            "bliss": {
                "summary": _summarize_model(
                    delta_bliss,
                    synergy_thresh=config.synergy_threshold,
                    antagonism_thresh=config.antagonism_threshold,
                ),
                "delta_matrix": _mat_to_list(delta_bliss),
                "expected_inhibition_pct": _mat_to_list(exp_bliss, 100.0),
            },
            "loewe": {
                "summary": _summarize_model(
                    delta_loewe,
                    synergy_thresh=config.synergy_threshold,
                    antagonism_thresh=config.antagonism_threshold,
                ),
                "delta_matrix": _mat_to_list(delta_loewe),
                "expected_inhibition_pct": _mat_to_list(exp_loewe, 100.0),
                "generalized_boundary_cells": loewe_generalized_count,
            },
            "zip": {
                "summary": _summarize_model(
                    delta_zip,
                    synergy_thresh=config.synergy_threshold,
                    antagonism_thresh=config.antagonism_threshold,
                ),
                "delta_matrix": _mat_to_list(delta_zip),
                "expected_inhibition_pct": _mat_to_list(exp_zip, 100.0),
            },
        }

        combo_inhib = (obs_mat[1:, 1:] * 100.0) if (nr >= 2 and nc >= 2) else (obs_mat * 100.0)
        valid_combo = combo_inhib[np.isfinite(combo_inhib)]
        mean_rep_sd = float(np.nanmean(sd_mat * 100.0)) if np.any(np.isfinite(sd_mat)) else 0.0

        pair_results.append(
            {
                "pair_id": f"{drug_a} + {drug_b} ({cell_line})",
                "drug_a": drug_a,
                "drug_b": drug_b,
                "cell_line": cell_line,
                "concs_a": concs_a,
                "concs_b": concs_b,
                "observed_inhibition_pct": _mat_to_list(obs_mat, 100.0),
                "observed_sd_pct": _mat_to_list(sd_mat, 100.0),
                "replicate_counts": n_mat.tolist(),
                "combination_efficacy": {
                    "mean_combination_inhibition_pct": round(float(np.mean(valid_combo)), 2) if valid_combo.size else None,
                    "max_combination_inhibition_pct": round(float(np.max(valid_combo)), 2) if valid_combo.size else None,
                    "combination_sensitivity_score_css": round(float(np.mean(valid_combo)), 2) if valid_combo.size else None,
                },
                "replicate_consistency": {
                    "n_replicates": len(rep_ids),
                    "mean_within_cell_sd_pct": round(mean_rep_sd, 3),
                    "mean_inter_replicate_pearson_r": round(float(np.mean(rep_corrs)), 4) if rep_corrs else None,
                },
                "monotherapy_fits": {
                    "drug_a_converged": fit_a is not None,
                    "drug_a_ic50": round(10.0 ** float(fit_a["log10_ec50"]), 5) if fit_a else None,
                    "drug_b_converged": fit_b is not None,
                    "drug_b_ic50": round(10.0 ** float(fit_b["log10_ec50"]), 5) if fit_b else None,
                },
                "models": models_out,
                "model_comparison": [
                    {
                        "model": m.upper(),
                        "mean_score": models_out[m]["summary"]["mean_score"],
                        "ci95": models_out[m]["summary"]["ci95"],
                        "p_value": models_out[m]["summary"]["p_value"],
                        "msa_score": models_out[m]["summary"]["msa"]["msa_score"],
                        "max_synergy": models_out[m]["summary"]["max_synergy"],
                        "min_antagonism": models_out[m]["summary"]["min_antagonism"],
                        "classification": models_out[m]["summary"]["classification"],
                    }
                    for m in ("bliss", "loewe", "hsa", "zip")
                ],
            }
        )

    return {
        "module_id": "drug_synergy",
        "module_version": "0.3.0",
        "config": config.model_dump(),
        "pairs": pair_results,
        "metric_definitions": SYNERGY_METRIC_DEFINITIONS,
    }


def generate_synthetic_synergy_dataset(seed: int = 2026) -> pd.DataFrame:
    """Generate a deterministic 3-replicate synthetic oncology combination study (Synergistic, Additive, Antagonistic)."""
    rng = np.random.default_rng(seed)
    concs = [0.0, 0.03, 0.1, 0.3, 1.0, 3.0]
    scenarios = [
        # (drug_a, drug_b, cell_line, ic50_a, ic50_b, interaction_boost)
        ("Olaparib", "ATRi_ONC101", "MDA-MB-231", 1.2, 0.9, +0.26),   # Strongly synergistic DDR combo
        ("Olaparib", "Olaparib_Sham", "MDA-MB-231", 1.0, 1.0, 0.0),   # Pure Loewe/Bliss additive control
        ("CDK46i_ONC204", "Paclitaxel", "MCF-7", 0.6, 0.4, -0.22),    # Antagonistic (G1 arrest blocks mitotic kill)
    ]

    rows = []
    for da, db, cl, ic_a, ic_b, boost in scenarios:
        for rep in range(1, 4):
            for ca in concs:
                for cb in concs:
                    ea = 0.0 if ca == 0 else 0.92 / (1.0 + (ic_a / ca) ** 1.3)
                    eb = 0.0 if cb == 0 else 0.90 / (1.0 + (ic_b / cb) ** 1.25)
                    if ca == 0 or cb == 0:
                        e_true = max(ea, eb)
                    elif boost == 0.0:
                        # Exact Loewe sham self-combination: f(ca + cb)
                        e_true = 0.92 / (1.0 + (ic_a / (ca + cb)) ** 1.3)
                    else:
                        e_bliss = ea + eb - ea * eb
                        # Peak interaction around mid-concentrations
                        weight = 4.0 * math.sqrt(max(ea * (1 - ea) * eb * (1 - eb), 0.0))
                        e_true = float(np.clip(e_bliss + boost * max(weight, 0.65), 0.0, 0.99))

                    viab = 100.0 * (1.0 - e_true) + float(rng.normal(0.0, 1.8))
                    rows.append(
                        {
                            "drug_a": da,
                            "conc_a": ca,
                            "drug_b": db,
                            "conc_b": cb,
                            "cell_line": cl,
                            "replicate": f"BioRep_{rep}",
                            "response": round(viab, 2),
                        }
                    )
    return pd.DataFrame(rows)
