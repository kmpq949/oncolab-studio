"""Experimental Planner engine (Phase 9).

Provides:
- Exact statistical power & sample-size planning (Two-Sample t-test, Paired t-test, One-Way ANOVA, Two-Proportion z-test)
  via SciPy non-central t / F distributions — strictly emphasizing independent biological replicates rather than technical wells.
- Structured in vitro assay protocol & timeline generator with QC checkpoints and Markdown export.
"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, Field
from scipy import stats


class PowerAnalysisRequest(BaseModel):
    design: Literal["two_sample_t", "paired_t", "one_way_anova", "two_proportion"] = "two_sample_t"
    alpha: float = Field(default=0.05, gt=0.0001, lt=0.5)
    target_power: float = Field(default=0.80, gt=0.1, lt=0.999)
    effect_size_d: float = Field(default=1.5, gt=0.05, le=10.0)
    n_groups: int = Field(default=4, ge=2, le=20)
    prop_1: float = Field(default=0.20, gt=0.01, lt=0.99)
    prop_2: float = Field(default=0.65, gt=0.01, lt=0.99)
    two_sided: bool = True


def _power_for_n(req: PowerAnalysisRequest, n_per_group: int) -> float:
    if n_per_group < 2:
        return 0.0
    if req.design == "two_sample_t":
        df = 2 * n_per_group - 2
        ncp = req.effect_size_d * math.sqrt(n_per_group / 2.0)
        if req.two_sided:
            t_crit = float(stats.t.ppf(1.0 - req.alpha / 2.0, df))
            p = float(1.0 - stats.nct.cdf(t_crit, df, ncp) + stats.nct.cdf(-t_crit, df, ncp))
        else:
            t_crit = float(stats.t.ppf(1.0 - req.alpha, df))
            p = float(1.0 - stats.nct.cdf(t_crit, df, ncp))
        return max(0.0, min(1.0, p))

    if req.design == "paired_t":
        df = n_per_group - 1
        ncp = req.effect_size_d * math.sqrt(n_per_group)
        if req.two_sided:
            t_crit = float(stats.t.ppf(1.0 - req.alpha / 2.0, df))
            p = float(1.0 - stats.nct.cdf(t_crit, df, ncp) + stats.nct.cdf(-t_crit, df, ncp))
        else:
            t_crit = float(stats.t.ppf(1.0 - req.alpha, df))
            p = float(1.0 - stats.nct.cdf(t_crit, df, ncp))
        return max(0.0, min(1.0, p))

    if req.design == "one_way_anova":
        k = req.n_groups
        df1 = k - 1
        df2 = k * (n_per_group - 1)
        # Convert Cohen's d (spread) to Cohen's f = d / 2, lambda = N * f^2
        f_eff = req.effect_size_d / 2.0
        lam = (k * n_per_group) * (f_eff**2)
        f_crit = float(stats.f.ppf(1.0 - req.alpha, df1, df2))
        p = float(1.0 - stats.ncf.cdf(f_crit, df1, df2, lam))
        return max(0.0, min(1.0, p))

    # two_proportion normal approximation
    p1, p2 = req.prop_1, req.prop_2
    pbar = 0.5 * (p1 + p2)
    se0 = math.sqrt(2.0 * pbar * (1.0 - pbar) / n_per_group)
    se1 = math.sqrt((p1 * (1.0 - p1) + p2 * (1.0 - p2)) / n_per_group)
    if se1 <= 1e-12:
        return 0.0
    z_crit = float(stats.norm.ppf(1.0 - (req.alpha / 2.0 if req.two_sided else req.alpha)))
    z_stat = (abs(p2 - p1) - z_crit * se0) / se1
    return max(0.0, min(1.0, float(stats.norm.cdf(z_stat))))


def compute_power_analysis(req: PowerAnalysisRequest) -> dict[str, Any]:
    """Compute minimum independent biological replicates per group and power curve."""
    required_n = None
    achieved_power = 0.0
    for n in range(2, 201):
        pw = _power_for_n(req, n)
        if pw >= req.target_power:
            required_n = n
            achieved_power = pw
            break
    if required_n is None:
        required_n = 200
        achieved_power = _power_for_n(req, 200)

    max_plot_n = min(60, max(15, required_n + 6))
    curve = [{"n_per_group": n, "power": round(_power_for_n(req, n), 4)} for n in range(2, max_plot_n + 1)]

    total_units = required_n * (req.n_groups if req.design == "one_way_anova" else (1 if req.design == "paired_t" else 2))

    return {
        "module_id": "experimental_planner",
        "module_version": "1.0.0",
        "design": req.design,
        "alpha": req.alpha,
        "target_power": req.target_power,
        "required_bio_replicates_per_group": required_n,
        "achieved_power": round(achieved_power, 4),
        "total_independent_biological_units": total_units,
        "power_curve": curve,
        "guardrail": (
            "Sample size n refers strictly to independent biological replicates (separate cell passages, "
            "independent donor PBMCs, or independent organoid lines). Technical replicate wells on the same "
            "plate reduce within-plate measurement noise but do NOT increase biological n."
        ),
    }


class ProtocolTimelineRequest(BaseModel):
    study_title: str = "72h Oncology Dose-Response & GR50 Study"
    assay_modality: Literal[
        "ctg_2d_gr50",
        "organoid_3d_ctg",
        "synergy_checkerboard",
        "flow_apoptosis",
        "western_protac_dc50",
        "elispot_pbmc",
    ] = "ctg_2d_gr50"
    cell_model: str = "MDA-MB-231"
    n_compounds: int = Field(default=4, ge=1, le=50)
    n_bio_replicates: int = Field(default=3, ge=1, le=20)
    n_tech_replicates: int = Field(default=3, ge=1, le=12)
    treatment_hours: int = Field(default=72, ge=1, le=336)


def build_protocol_timeline(req: ProtocolTimelineRequest) -> dict[str, Any]:
    """Generate a structured, day-by-day bench protocol timeline with QC gates and Markdown summary."""
    steps: list[dict[str, Any]] = []
    if req.assay_modality == "western_protac_dc50":
        steps = [
            {"day": "Day -1", "time": "0h", "phase": "Seeding", "action": f"Seed {req.cell_model} in 6-well or 12-well plates for ~70% confluence at dosing.", "qc_gate": "Verify viability >95% & mycoplasma-free."},
            {"day": "Day 0", "time": "24h", "phase": "Dosing", "action": f"Dose {req.n_compounds} PROTAC(s) across 7–8 concentrations + DMSO vehicle (<=0.1% DMSO) for {req.treatment_hours}h.", "qc_gate": "Confirm DMSO parity across all lanes."},
            {"day": "Day 1", "time": f"{24 + req.treatment_hours}h", "phase": "Lysis & BCA", "action": "Lyse in RIPA + protease/phosphatase inhibitors; equalize protein load (20 µg/lane) via BCA.", "qc_gate": "BCA R² >= 0.99; equal total protein loading."},
            {"day": "Day 2", "time": "Post-blot", "phase": "Imaging & DC50", "action": "Acquire unsaturated 16-bit TIFF blot; quantify Target & Housekeeping (β-Actin/GAPDH) in OncoLab Western Blot Analyzer.", "qc_gate": "Zero saturated pixels; Housekeeping CV < 15%."},
        ]
    elif req.assay_modality == "flow_apoptosis":
        steps = [
            {"day": "Day -1", "time": "0h", "phase": "Seeding", "action": f"Seed {req.cell_model} across {req.n_bio_replicates} biological replicates (include unstained, single-stain FMO & Staurosporine positive controls).", "qc_gate": "Passage matched within ±2 passages."},
            {"day": "Day 0", "time": "24h", "phase": "Treatment", "action": f"Treat with {req.n_compounds} compound(s) for {req.treatment_hours}h.", "qc_gate": "DMSO <= 0.5%."},
            {"day": "Endpoint", "time": f"{24 + req.treatment_hours}h", "phase": "Harvest & Stain", "action": "Collect floating + adherent cells; stain Annexin V-FITC / PI in Ca2+ binding buffer; acquire >=10,000 singlet events/well as FCS 3.0/3.1.", "qc_gate": "Single-stain compensation beads & FMO gates verified."},
            {"day": "Analysis", "time": "Post-run", "phase": "Gating & EC50", "action": "Import FCS files into OncoLab Flow Cytometry Analyzer for compensation, singlet gating, quadrant % apoptosis, and EC50.", "qc_gate": "Singlet rate > 85%; vehicle dead cells < 10%."},
        ]
    elif req.assay_modality == "elispot_pbmc":
        steps = [
            {"day": "Day -1", "time": "-18h", "phase": "Coating & Rest", "action": "Coat 96-well PVDF plates with anti-IFN-γ capture Ab; thaw & overnight-rest donor PBMCs.", "qc_gate": "PBMC post-rest viability > 85%."},
            {"day": "Day 0", "time": "0h", "phase": "Plating & Stim", "action": f"Plate 250,000 PBMCs/well across {req.n_bio_replicates} donors × {req.n_tech_replicates} tech wells with DMSO negative, antigen pools, and PHA positive controls.", "qc_gate": "Donor-matched negative controls on every plate."},
            {"day": "Day 1", "time": "20h", "phase": "Develop", "action": "Wash, add biotinylated detection Ab, Streptavidin-ALP, and BCIP/NBT substrate until crisp spots appear.", "qc_gate": "Stop reaction before background darkening."},
            {"day": "Day 2", "time": "44h", "phase": "EVOS Scan & QC", "action": "Dry membrane overnight; scan on EVOS M7000; analyze Net SFU/10^6, SI, and Z' in OncoLab ELISpot Analyzer.", "qc_gate": "Plate Z' >= 0.50; DMSO background < 20 SFU/well."},
        ]
    else:
        steps = [
            {"day": "Day -1", "time": "-24h", "phase": "Plate Design & Seeding", "action": f"Design randomized plate in Smart Plate Designer; seed {req.cell_model} ({req.n_tech_replicates} tech wells/dose × {req.n_bio_replicates} independent bio-replicate plates + Day-0 T0 satellite plate).", "qc_gate": "Fill perimeter moat with PBS; log cell stock viability >95%."},
            {"day": "Day 0", "time": "0h", "phase": "T0 Read & Dosing", "action": f"Read T0 satellite plate before dosing; dispense {req.n_compounds} compound(s) via Echo/multichannel with matched DMSO <=0.5%.", "qc_gate": "T0 %CV < 10%; confirm DMSO parity."},
            {"day": f"Day {max(1, req.treatment_hours // 24)}", "time": f"{req.treatment_hours}h", "phase": "Endpoint Read", "action": f"Acquire endpoint luminescence/fluorescence/imaging readout ({req.assay_modality}).", "qc_gate": "Vehicle growth >= 2× T0; Plate Z' >= 0.50; no edge bias."},
            {"day": "Post-Run", "time": "Analysis", "action": "Import raw file + plate map into OncoLab Studio, review QC & residuals, compose multi-panel figures, and export ELN report.", "qc_gate": "Archive SHA-256 raw files & reproducible JSON manifest."},
        ]

    md_lines = [
        f"# Experimental Protocol: {req.study_title}",
        f"- **Model**: {req.cell_model} | **Modality**: `{req.assay_modality}`",
        f"- **Design**: {req.n_compounds} compound(s), n={req.n_bio_replicates} biological replicates × {req.n_tech_replicates} technical wells, {req.treatment_hours}h treatment",
        "",
        "| Day | Time | Phase | Action | QC Gate |",
        "|---|---|---|---|---|",
    ]
    for s in steps:
        md_lines.append(f"| {s['day']} | {s['time']} | {s['phase']} | {s['action']} | {s['qc_gate']} |")

    return {
        "module_id": "experimental_planner",
        "module_version": "1.0.0",
        "study_title": req.study_title,
        "assay_modality": req.assay_modality,
        "steps": steps,
        "protocol_markdown": "\n".join(md_lines),
    }
