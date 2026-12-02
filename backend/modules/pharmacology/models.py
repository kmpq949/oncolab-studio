"""Pydantic schemas and explicit mathematical definitions for Universal Pharmacology Analyzer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

NormalizationMethod = Literal[
    "raw",
    "percent_viability",
    "percent_inhibition",
    "pos_neg_control_viability",
    "pos_neg_control_inhibition",
    "fold_change",
    "log2_transform",
    "log10_transform",
    "user_baseline",
    "time_zero_ratio",
    "nci60_percent_growth",
    "gr_value",
]

ModelType = Literal["3pl", "4pl", "5pl", "auto"]
ResponseDirection = Literal["auto", "decreasing", "increasing"]
WeightingMode = Literal["none", "1_over_y", "1_over_y2", "1_over_sd2"]
RobustLossMode = Literal["linear", "soft_l1", "huber", "cauchy"]


class ExcludedObservation(BaseModel):
    """Explicitly user-approved outlier or artifact exclusion recorded in the audit trail."""

    row_id: int
    plate_id: str = ""
    well: str = ""
    compound: str = ""
    reason: str = "User-approved exclusion"
    approved_by_user: bool = True


class PharmacologyConfig(BaseModel):
    """Complete reproducible configuration for a Universal Pharmacology Analyzer run."""

    normalization_method: NormalizationMethod = "percent_viability"
    subtract_blank: bool = True
    control_summary_stat: Literal["median", "mean"] = "median"
    plate_specific_normalization: bool = True
    user_baseline_value: float | None = None
    response_direction: ResponseDirection = "auto"

    model_type: ModelType = "4pl"
    constrain_bottom: tuple[float, float] | None = None
    constrain_top: tuple[float, float] | None = None
    hill_bounds: tuple[float, float] = (0.2, 6.0)
    weighting: WeightingMode = "none"
    robust_loss: RobustLossMode = "linear"

    display_unit: str = "uM"
    bootstrap_n: int = Field(default=100, ge=0, le=1000)
    random_seed: int = 42
    group_by_cell_line: bool = True
    group_by_time_point: bool = True
    fit_individual_biological_replicates: bool = True
    excluded_observations: list[ExcludedObservation] = Field(default_factory=list)


METRIC_DEFINITIONS: dict[str, str] = {
    "three_pl": (
        "3-Parameter Logistic (fixed Hill slope = 1.0): "
        "Decreasing: y(x) = Bottom + (Top - Bottom) / (1 + 10^(x - log10_EC50)); "
        "Increasing: y(x) = Bottom + (Top - Bottom) / (1 + 10^(log10_EC50 - x)), where x = log10(concentration)."
    ),
    "four_pl": (
        "4-Parameter Logistic: "
        "Decreasing: y(x) = Bottom + (Top - Bottom) / (1 + 10^((x - log10_EC50) * Hill)); "
        "Increasing: y(x) = Bottom + (Top - Bottom) / (1 + 10^((log10_EC50 - x) * Hill)), with Hill > 0."
    ),
    "five_pl": (
        "5-Parameter Asymmetric Logistic (Richards): "
        "Decreasing: y(x) = Bottom + (Top - Bottom) / (1 + 10^((x - x_mid) * Hill))^s, with asymmetry s > 0. "
        "True midpoint log10(EC50) where y = (Top + Bottom)/2 is x_mid + log10(2^(1/s) - 1) / Hill "
        "(or x_mid - log10(2^(1/s) - 1) / Hill for increasing curves). Selected automatically only when statistically justified (AICc improvement >= 2 and >= 7 distinct doses)."
    ),
    "relative_ic50_ec50": (
        "Relative IC50 (decreasing) or EC50 (increasing): concentration producing 50% of the FITTED response span, "
        "y = (Top + Bottom) / 2. Reported as outside tested range if outside [min_tested, max_tested]."
    ),
    "absolute_ic50": (
        "Absolute IC50: concentration where the fitted curve crosses the absolute 50% benchmark "
        "(y = 50% on viability or inhibition scales, or 0.5 * vehicle_control on raw scale). "
        "Reported as 'not_reached' if the curve does not cross 50%, or '< min_tested' / '> max_tested' if outside tested concentrations."
    ),
    "ic20_ic90": (
        "Absolute IC20 / IC90: concentrations where the fitted curve reaches 20% or 90% inhibition "
        "(80% or 10% viability on percent-viability scale; 20% or 90% on percent-inhibition scale). "
        "Reported as 'not_reached' or outside range when not crossed within tested concentrations."
    ),
    "p_metric": "pIC50 or pEC50 = -log10(IC50_molar), calculated strictly when concentrations have molar units.",
    "emax": (
        "Emax is reported separately as (1) Emax_observed: observed maximum biological effect across tested concentration means "
        "(minimum viability or maximum inhibition/activation at tested concentrations), and (2) Emax_asymptotic: model-estimated lower/upper asymptote."
    ),
    "gmax": (
        "Gmax (observed maximum growth inhibition at highest tested concentration): "
        "Gmax = 100 - percent_growth(C_max), where percent_growth is the NCI-60 time-zero-corrected growth metric. "
        "Values of 100% indicate complete cytostasis (TGI); values > 100% (up to 200%) indicate net cytotoxicity."
    ),
    "gi50_tgi_lc50": (
        "NCI-60 Growth Inhibition metrics strictly require valid background-corrected time-zero (T0 > 0) and growing vehicle control (N_veh > N_T0 * 1.05): "
        "percent_growth(c) = 100 * (N(c) - N_T0) / (N_veh - N_T0) if N(c) >= N_T0, else 100 * (N(c) - N_T0) / N_T0. "
        "GI50 is the concentration where percent_growth = +50%; TGI where percent_growth = 0%; LC50 where percent_growth = -50%. "
        "Endpoint viability is NEVER substituted for GI50."
    ),
    "gr_metrics": (
        "Hafner et al. (Nature Methods 2016) Growth Rate metrics strictly require valid T0 > 0 and N_veh > N_T0 * 1.05: "
        "GR(c) = 2^(log2(N(c) / N_T0) / log2(N_veh / N_T0)) - 1. "
        "GR50: concentration where GR(c) = 0.5; GRmax: minimum observed GR (also reported at highest tested dose); "
        "GRinf: fitted lower asymptote of 4PL GR curve; GEC50: relative midpoint of the fitted GR curve."
    ),
    "auc": (
        "Trapezoidal Area Under the Response Curve integrated over log10(concentration) across [log10(C_min), log10(C_max)]. "
        "Normalized AUC divides AUC by the log10 concentration span width so curves over different spans remain comparable; "
        "cross-compound comparisons also compute common-overlap AUC when concentration ranges overlap."
    ),
    "z_prime": (
        "Zhang et al. (1999) Z-prime = 1 - 3 * (SD_neg + SD_pos) / |Mean_neg - Mean_pos|. "
        "Robust Z-prime substitutes Median and 1.4826 * MAD."
    ),
    "ssmd": (
        "Strictly Standardized Mean Difference: SSMD = (Mean_neg - Mean_pos) / sqrt(SD_neg^2 + SD_pos^2)."
    ),
}
