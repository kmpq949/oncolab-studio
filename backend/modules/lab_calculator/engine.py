"""Exact dimensional-analysis Laboratory Calculators for oncology bench scientists.

Covers:
- Molarity & mass preparation
- C1V1 = C2V2 & multi-step serial dilution planner with DMSO tracking
- Cell seeding calculator with overage
- Cell doubling time (2-point exact & multi-point log-linear OLS regression)
- Master mix & reagent scaling
- Single & multiplex antibody dilution planner
- Compound dispensing & DMSO backfill normalization
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy import stats

from backend.core.units import MOLAR_UNIT_TO_M, canonicalize_unit, from_molar, to_molar

VOLUME_TO_L: dict[str, float] = {
    "L": 1.0,
    "mL": 1e-3,
    "uL": 1e-6,
    "µL": 1e-6,
    "nL": 1e-9,
}

MASS_TO_G: dict[str, float] = {
    "g": 1.0,
    "mg": 1e-3,
    "ug": 1e-6,
    "µg": 1e-6,
    "ng": 1e-9,
}


def calc_molarity(
    *,
    molecular_weight_g_mol: float,
    mass_value: float | None = None,
    mass_unit: str = "mg",
    volume_value: float | None = None,
    volume_unit: str = "mL",
    concentration_value: float | None = None,
    concentration_unit: str = "mM",
) -> dict[str, Any]:
    """Solve m = C * V * MW for whichever single quantity (mass, volume, or concentration) is omitted."""
    if molecular_weight_g_mol <= 0:
        raise ValueError("Molecular weight must be > 0 g/mol.")
    if mass_unit not in MASS_TO_G:
        raise ValueError(f"Unsupported mass unit: {mass_unit}")
    if volume_unit not in VOLUME_TO_L:
        raise ValueError(f"Unsupported volume unit: {volume_unit}")
    canon_c = canonicalize_unit(concentration_unit)
    if canon_c not in MOLAR_UNIT_TO_M:
        raise ValueError(f"Unsupported molar unit: {concentration_unit}")

    provided = [mass_value is not None, volume_value is not None, concentration_value is not None]
    if sum(provided) != 2:
        raise ValueError("Provide exactly two of (mass, volume, concentration) to solve for the third.")

    if mass_value is None:
        assert volume_value is not None and concentration_value is not None
        if volume_value <= 0 or concentration_value < 0:
            raise ValueError("Volume must be > 0 and concentration >= 0.")
        vol_L = volume_value * VOLUME_TO_L[volume_unit]
        conc_M, _ = to_molar(concentration_value, canon_c)
        assert conc_M is not None
        mass_g = conc_M * vol_L * molecular_weight_g_mol
        solved_mass = mass_g / MASS_TO_G[mass_unit]
        return {
            "solved_for": "mass",
            "mass_value": round(solved_mass, 6),
            "mass_unit": mass_unit,
            "volume_value": volume_value,
            "volume_unit": volume_unit,
            "concentration_value": concentration_value,
            "concentration_unit": canon_c,
            "molecular_weight_g_mol": molecular_weight_g_mol,
            "formula": "m (g) = C (mol/L) × V (L) × MW (g/mol)",
            "instruction": f"Weigh {solved_mass:.4g} {mass_unit} (MW {molecular_weight_g_mol} g/mol) and dissolve in {volume_value} {volume_unit} solvent to obtain {concentration_value} {canon_c}.",
        }

    if volume_value is None:
        assert concentration_value is not None
        if mass_value < 0 or concentration_value <= 0:
            raise ValueError("Mass must be >= 0 and concentration > 0.")
        mass_g = mass_value * MASS_TO_G[mass_unit]
        conc_M, _ = to_molar(concentration_value, canon_c)
        assert conc_M is not None
        vol_L = mass_g / (conc_M * molecular_weight_g_mol)
        solved_vol = vol_L / VOLUME_TO_L[volume_unit]
        return {
            "solved_for": "volume",
            "mass_value": mass_value,
            "mass_unit": mass_unit,
            "volume_value": round(solved_vol, 6),
            "volume_unit": volume_unit,
            "concentration_value": concentration_value,
            "concentration_unit": canon_c,
            "molecular_weight_g_mol": molecular_weight_g_mol,
            "formula": "V (L) = m (g) / (C (mol/L) × MW (g/mol))",
            "instruction": f"Dissolve {mass_value} {mass_unit} in {solved_vol:.4g} {volume_unit} solvent to obtain {concentration_value} {canon_c}.",
        }

    assert mass_value is not None and volume_value is not None
    if mass_value < 0 or volume_value <= 0:
        raise ValueError("Mass must be >= 0 and volume > 0.")
    mass_g = mass_value * MASS_TO_G[mass_unit]
    vol_L = volume_value * VOLUME_TO_L[volume_unit]
    conc_M = mass_g / (molecular_weight_g_mol * vol_L)
    solved_conc = from_molar(conc_M, canon_c)
    return {
        "solved_for": "concentration",
        "mass_value": mass_value,
        "mass_unit": mass_unit,
        "volume_value": volume_value,
        "volume_unit": volume_unit,
        "concentration_value": round(solved_conc, 6),
        "concentration_unit": canon_c,
        "molecular_weight_g_mol": molecular_weight_g_mol,
        "formula": "C (mol/L) = m (g) / (MW (g/mol) × V (L))",
        "instruction": f"Dissolving {mass_value} {mass_unit} in {volume_value} {volume_unit} yields {solved_conc:.4g} {canon_c}.",
    }


def calc_serial_dilution(
    *,
    stock_conc: float,
    stock_unit: str = "mM",
    top_conc: float = 30.0,
    top_unit: str = "uM",
    fold_factor: float = 3.0,
    n_points: int = 8,
    final_volume_per_step_uL: float = 300.0,
    stock_dmso_pct: float = 100.0,
    max_dmso_pct: float = 0.5,
) -> dict[str, Any]:
    """Plan C1V1=C2V2 top working solution plus multi-step serial dilution table with DMSO verification."""
    if fold_factor <= 1.0:
        raise ValueError("Fold dilution factor must be > 1.0.")
    if n_points < 1 or final_volume_per_step_uL <= 0:
        raise ValueError("n_points must be >= 1 and final volume > 0 uL.")

    c1_M, e1 = to_molar(stock_conc, stock_unit)
    c2_M, e2 = to_molar(top_conc, top_unit)
    if e1 or e2 or not c1_M or not c2_M:
        raise ValueError(e1 or e2 or "Stock and top concentrations must be positive molar values.")
    if c2_M > c1_M:
        raise ValueError("Top target concentration cannot exceed stock concentration.")

    # Transfer volume for each step i -> i+1: V_transfer = V_total / (fold - 1) so remaining volume equals final_volume_per_step_uL
    transfer_uL = final_volume_per_step_uL / (fold_factor - 1.0)
    prep_top_uL = final_volume_per_step_uL + (transfer_uL if n_points > 1 else 0.0)
    stock_vol_uL = prep_top_uL * (c2_M / c1_M)
    diluent_top_uL = prep_top_uL - stock_vol_uL
    top_dmso_pct = stock_dmso_pct * (c2_M / c1_M)

    steps: list[dict[str, Any]] = []
    for i in range(n_points):
        step_M = c2_M / (fold_factor**i)
        step_disp = from_molar(step_M, top_unit)
        if i == 0:
            steps.append(
                {
                    "step": 1,
                    "target_conc": round(step_disp, 6),
                    "unit": top_unit,
                    "source": f"Stock ({stock_conc} {stock_unit})",
                    "transfer_uL": round(stock_vol_uL, 3),
                    "diluent_uL": round(diluent_top_uL, 3),
                    "total_prepared_uL": round(prep_top_uL, 2),
                    "residual_usable_uL": round(final_volume_per_step_uL, 2),
                    "dmso_pct_if_undiluted_carrier": round(top_dmso_pct, 4),
                }
            )
        else:
            prep_i = final_volume_per_step_uL + (transfer_uL if i < n_points - 1 else 0.0)
            steps.append(
                {
                    "step": i + 1,
                    "target_conc": round(step_disp, 6),
                    "unit": top_unit,
                    "source": f"Step {i}",
                    "transfer_uL": round(transfer_uL, 3),
                    "diluent_uL": round(prep_i - transfer_uL, 3),
                    "total_prepared_uL": round(prep_i, 2),
                    "residual_usable_uL": round(final_volume_per_step_uL, 2),
                    "dmso_pct_if_undiluted_carrier": round(top_dmso_pct / (fold_factor**i), 4),
                }
            )

    warnings = []
    if top_dmso_pct > max_dmso_pct:
        warnings.append(
            f"Top concentration carries {top_dmso_pct:.3f}% DMSO, exceeding {max_dmso_pct}% threshold."
        )
    if stock_vol_uL < 1.0:
        warnings.append(
            f"Direct stock transfer ({stock_vol_uL:.3f} uL) is below 1.0 uL pipetting precision; prepare an intermediate stock dilution."
        )

    return {
        "formula": "C1 × V1 = C2 × V2; V_transfer = V_usable / (fold − 1)",
        "top_dmso_pct": round(top_dmso_pct, 4),
        "dmso_within_limit": top_dmso_pct <= max_dmso_pct,
        "steps": steps,
        "warnings": warnings,
    }


def calc_cell_seeding(
    *,
    current_density_per_mL: float,
    target_cells_per_well: float,
    n_wells: int,
    volume_per_well_uL: float = 100.0,
    overage_pct: float = 15.0,
) -> dict[str, Any]:
    """Calculate cell suspension & media volumes for seeding multiwell plates."""
    if current_density_per_mL <= 0 or target_cells_per_well <= 0 or n_wells <= 0 or volume_per_well_uL <= 0:
        raise ValueError("All cell seeding numeric inputs must be positive.")
    mult = 1.0 + max(0.0, overage_pct) / 100.0
    total_vol_mL = (n_wells * volume_per_well_uL * mult) / 1000.0
    total_cells = n_wells * target_cells_per_well * mult
    target_density_per_mL = (target_cells_per_well / volume_per_well_uL) * 1000.0
    cell_stock_mL = total_cells / current_density_per_mL
    media_mL = total_vol_mL - cell_stock_mL
    warnings = []
    if media_mL < 0:
        warnings.append(
            "Current cell stock density is lower than required seeding density. Centrifuge and resuspend cells in a smaller volume."
        )
    return {
        "formula": "V_stock (mL) = (N_wells × cells/well × (1 + overage)) / Stock_Density",
        "target_density_per_mL": round(target_density_per_mL, 1),
        "total_cells_required": int(round(total_cells)),
        "total_suspension_mL": round(total_vol_mL, 3),
        "cell_stock_volume_mL": round(cell_stock_mL, 3),
        "fresh_media_volume_mL": round(max(0.0, media_mL), 3),
        "feasible": media_mL >= 0,
        "warnings": warnings,
    }


def calc_doubling_time(
    *,
    times_hours: list[float],
    cell_counts: list[float],
) -> dict[str, Any]:
    """Calculate cell doubling time from 2 points (exact) or >=3 points (log-linear exponential regression)."""
    if len(times_hours) != len(cell_counts) or len(times_hours) < 2:
        raise ValueError("Provide at least 2 matching (time_hours, cell_count) observations.")
    t = np.asarray(times_hours, dtype=np.float64)
    n = np.asarray(cell_counts, dtype=np.float64)
    if np.any(n <= 0) or not np.all(np.isfinite(t)) or not np.all(np.isfinite(n)):
        raise ValueError("Cell counts must be strictly positive finite numbers.")
    order = np.argsort(t)
    t, n = t[order], n[order]
    if float(t[-1] - t[0]) <= 0:
        raise ValueError("Time span must be strictly positive.")

    if len(t) == 2:
        dt = float(t[1] - t[0])
        ratio = float(n[1] / n[0])
        if ratio <= 1.0:
            return {
                "method": "two_point_exact",
                "growth_detected": False,
                "doubling_time_hours": None,
                "growth_rate_per_hour": round(math.log(ratio) / dt, 6),
                "doublings": round(math.log2(ratio), 4),
                "r_squared": None,
                "note": "No net proliferation detected (N_final <= N_initial).",
                "formula": "Td = Δt × ln(2) / ln(N2 / N1)",
            }
        k = math.log(ratio) / dt
        td = math.log(2.0) / k
        return {
            "method": "two_point_exact",
            "growth_detected": True,
            "doubling_time_hours": round(td, 3),
            "growth_rate_per_hour": round(k, 6),
            "doublings": round(math.log2(ratio), 4),
            "r_squared": 1.0,
            "formula": "Td = Δt × ln(2) / ln(N2 / N1)",
        }

    # Log-linear OLS regression on ln(N) = a + k*t
    ln_n = np.log(n)
    lr = stats.linregress(t, ln_n)
    k = float(lr.slope)
    r2 = float(lr.rvalue**2)
    doublings = float(math.log2(n[-1] / n[0]))
    if k <= 0:
        return {
            "method": "log_linear_regression",
            "growth_detected": False,
            "doubling_time_hours": None,
            "growth_rate_per_hour": round(k, 6),
            "doublings": round(doublings, 4),
            "r_squared": round(r2, 5),
            "note": "Fitted exponential growth rate k <= 0 (non-proliferating or dying population).",
            "formula": "ln(N(t)) = ln(N0) + k·t; Td = ln(2) / k",
        }
    td = math.log(2.0) / k
    return {
        "method": "log_linear_regression",
        "growth_detected": True,
        "doubling_time_hours": round(td, 3),
        "growth_rate_per_hour": round(k, 6),
        "doublings": round(doublings, 4),
        "r_squared": round(r2, 5),
        "p_value": round(float(lr.pvalue), 6),
        "formula": "ln(N(t)) = ln(N0) + k·t; Td = ln(2) / k",
    }


def calc_master_mix(
    *,
    n_reactions: int,
    overage_pct: float = 10.0,
    components: list[dict[str, Any]],
) -> dict[str, Any]:
    """Scale reagent/master mix recipes with dead-volume overage."""
    if n_reactions <= 0:
        raise ValueError("n_reactions must be > 0.")
    eff_n = n_reactions * (1.0 + max(0.0, overage_pct) / 100.0)
    scaled = []
    total_per_rxn = 0.0
    total_batch = 0.0
    for c in components:
        per_rxn = float(c.get("volume_per_rxn_uL", 0.0))
        if per_rxn < 0:
            raise ValueError("Component volume cannot be negative.")
        batch_v = per_rxn * eff_n
        total_per_rxn += per_rxn
        total_batch += batch_v
        scaled.append(
            {
                "name": str(c.get("name", "Component")),
                "volume_per_rxn_uL": round(per_rxn, 3),
                "total_volume_uL": round(batch_v, 3),
                "total_volume_mL": round(batch_v / 1000.0, 4),
            }
        )
    return {
        "n_reactions": n_reactions,
        "overage_pct": overage_pct,
        "effective_reactions": round(eff_n, 2),
        "total_per_rxn_uL": round(total_per_rxn, 3),
        "total_master_mix_uL": round(total_batch, 3),
        "total_master_mix_mL": round(total_batch / 1000.0, 4),
        "components": scaled,
    }


def calc_antibody_dilution(
    *,
    total_volume_uL: float,
    antibodies: list[dict[str, Any]],
) -> dict[str, Any]:
    """Calculate single or multiplex antibody staining cocktail volumes from ratios (1:X) or ug/mL targets."""
    if total_volume_uL <= 0:
        raise ValueError("total_volume_uL must be > 0.")
    rows = []
    total_ab_uL = 0.0
    for ab in antibodies:
        name = str(ab.get("name", "Antibody"))
        mode = str(ab.get("mode", "ratio"))
        if mode == "concentration":
            stock_ug_mL = float(ab.get("stock_ug_mL", 0.0))
            target_ug_mL = float(ab.get("target_ug_mL", 0.0))
            if stock_ug_mL <= 0 or target_ug_mL <= 0 or target_ug_mL > stock_ug_mL:
                raise ValueError(f"Invalid stock/target concentration for {name}.")
            vol_uL = total_volume_uL * (target_ug_mL / stock_ug_mL)
            spec_str = f"{target_ug_mL} ug/mL (from {stock_ug_mL} ug/mL)"
        else:
            ratio = float(ab.get("dilution_factor", 100.0))
            if ratio <= 1.0:
                raise ValueError(f"Dilution factor must be > 1 for {name}.")
            vol_uL = total_volume_uL / ratio
            spec_str = f"1:{int(ratio) if ratio.is_integer() else ratio}"
        total_ab_uL += vol_uL
        rows.append(
            {
                "name": name,
                "specification": spec_str,
                "antibody_volume_uL": round(vol_uL, 3),
            }
        )
    buffer_uL = total_volume_uL - total_ab_uL
    if buffer_uL < 0:
        raise ValueError("Combined antibody volumes exceed total staining cocktail volume.")
    return {
        "total_volume_uL": round(total_volume_uL, 2),
        "total_antibody_volume_uL": round(total_ab_uL, 3),
        "blocking_buffer_volume_uL": round(buffer_uL, 3),
        "antibodies": rows,
    }


def calc_compound_dispensing(
    *,
    stock_conc_mM: float,
    target_concs_uM: list[float],
    well_volume_uL: float = 100.0,
    target_dmso_pct: float = 0.5,
    replicates: int = 3,
) -> dict[str, Any]:
    """Compute per-well acoustic/pipette dispense volumes (nL) and uniform DMSO backfill."""
    if stock_conc_mM <= 0 or well_volume_uL <= 0 or target_dmso_pct <= 0:
        raise ValueError("stock_conc_mM, well_volume_uL, and target_dmso_pct must be > 0.")
    well_nL = well_volume_uL * 1000.0
    stock_uM = stock_conc_mM * 1000.0
    target_dmso_nL = well_nL * (target_dmso_pct / 100.0)

    schedule = []
    warnings = []
    total_stock_nL = 0.0
    total_dmso_nL = 0.0
    for c_uM in target_concs_uM:
        if c_uM < 0:
            raise ValueError("Target concentration cannot be negative.")
        drug_nL = well_nL * (c_uM / stock_uM)
        raw_dmso_pct = 100.0 * (drug_nL / well_nL)
        backfill_nL = max(0.0, target_dmso_nL - drug_nL)
        exceeds = raw_dmso_pct > target_dmso_pct + 1e-6
        if exceeds:
            warnings.append(
                f"{c_uM} uM requires {drug_nL:.1f} nL ({raw_dmso_pct:.3f}% DMSO), exceeding {target_dmso_pct}% target."
            )
        total_stock_nL += drug_nL * replicates
        total_dmso_nL += backfill_nL * replicates
        schedule.append(
            {
                "target_conc_uM": c_uM,
                "drug_dispense_nL": round(drug_nL, 2),
                "dmso_backfill_nL": round(backfill_nL, 2),
                "final_dmso_pct": round(100.0 * ((drug_nL + backfill_nL) / well_nL), 4),
                "exceeds_dmso_limit": exceeds,
            }
        )
    return {
        "stock_conc_mM": stock_conc_mM,
        "well_volume_uL": well_volume_uL,
        "target_dmso_pct": target_dmso_pct,
        "replicates": replicates,
        "total_stock_needed_uL": round(total_stock_nL / 1000.0, 3),
        "total_dmso_backfill_uL": round(total_dmso_nL / 1000.0, 3),
        "schedule": schedule,
        "warnings": warnings,
    }
