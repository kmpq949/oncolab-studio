"""Schemas and mathematical definitions for Drug Combination and Synergy Analyzer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

ResponseInputMode = Literal["viability_pct", "inhibition_pct"]


class SynergyConfig(BaseModel):
    response_mode: ResponseInputMode = "viability_pct"
    drug_a_col: str = "drug_a"
    conc_a_col: str = "conc_a"
    drug_b_col: str = "drug_b"
    conc_b_col: str = "conc_b"
    response_col: str = "response"
    replicate_col: str = "replicate"
    cell_line_col: str = "cell_line"
    synergy_threshold: float = 10.0
    antagonism_threshold: float = -10.0


SYNERGY_METRIC_DEFINITIONS: dict[str, str] = {
    "effect_conversion": (
        "All synergy reference models operate on fractional inhibition E in [0, 1]. "
        "For viability_pct inputs: E = (100 - viability_pct) / 100. "
        "For inhibition_pct inputs: E = inhibition_pct / 100. Observed values outside [0, 100]% are retained in raw outputs; "
        "monotherapy expectations are bounded to physical probability space [0, 1] for Bliss/Loewe calculations."
    ),
    "hsa": (
        "Highest Single Agent (HSA): E_HSA(a, b) = max(E_A(a), E_B(b)). "
        "Synergy score δ_HSA(a, b) = 100 × (E_obs(a, b) − E_HSA(a, b))."
    ),
    "bliss": (
        "Bliss Independence: assumes statistically independent mechanisms: "
        "E_Bliss(a, b) = E_A(a) + E_B(b) − E_A(a)·E_B(b). "
        "Synergy score δ_Bliss(a, b) = 100 × (E_obs(a, b) − E_Bliss(a, b))."
    ),
    "loewe": (
        "Loewe Additivity: solves a / f_A⁻¹(y) + b / f_B⁻¹(y) = 1 numerically (Brent's root-finding method) "
        "using 4PL monotherapy fits f_A and f_B. For partial-efficacy monotherapies where y exceeds one drug's fitted Emax, "
        "the generalized Loewe boundary convention (1/f⁻¹(y) → 0) is applied. "
        "Synergy score δ_Loewe(a, b) = 100 × (E_obs(a, b) − E_Loewe(a, b))."
    ),
    "zip": (
        "Zero Interaction Potency (Yadav et al., CSBJ 2015): compares smoothed conditional 4PL combination curves "
        "(Drug A at fixed b, and Drug B at fixed a) against the fitted Bliss expectation surface y_Bliss_fit(a, b) = f_A(a) + f_B(b) − f_A(a)·f_B(b): "
        "δ_ZIP(a, b) = 100 × (0.5·(ŷ_{A|b} + ŷ_{B|a}) − y_Bliss_fit(a, b))."
    ),
    "classification": (
        "Standard SynergyFinder interpretation convention: Mean δ > +10 indicates synergy; "
        "−10 ≤ δ ≤ +10 indicates additivity; δ < −10 indicates antagonism. "
        "Most Synergistic Area (MSA) reports the highest mean δ over a contiguous 3×3 (or 2×2) concentration submatrix."
    ),
}
