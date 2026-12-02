"""Antibody Panel Designer engine (Phase 9).

Evaluates multiplex immunofluorescence and flow cytometry antibody panels:
- Optical fluorophore database (excitation/emission peaks, FWHM bandwidths, laser lines, stain-index brightness 1-5)
- Quantitative spectral spillover matrix (integrated emission overlap across detector bandpass windows)
- Antigen-density vs brightness pairing audit (flags low-abundance targets paired with dim fluorophores)
- Host species & isotype cross-reactivity detection for indirect secondary-antibody multiplex IF
- Wavelength-resolved emission spectra curves for interactive Plotly overlay visualization
"""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, Field

FLUOROPHORE_DB: dict[str, dict[str, Any]] = {
    "DAPI": {"ex_nm": 358, "em_nm": 461, "fwhm_nm": 58, "laser_nm": 405, "brightness": 4, "filter": "450/50", "color": "#2563EB"},
    "BV421": {"ex_nm": 405, "em_nm": 421, "fwhm_nm": 42, "laser_nm": 405, "brightness": 5, "filter": "450/50", "color": "#4F46E5"},
    "BV510": {"ex_nm": 405, "em_nm": 510, "fwhm_nm": 55, "laser_nm": 405, "brightness": 3, "filter": "525/50", "color": "#06B6D4"},
    "FITC": {"ex_nm": 494, "em_nm": 519, "fwhm_nm": 46, "laser_nm": 488, "brightness": 3, "filter": "530/30", "color": "#16A34A"},
    "AF488": {"ex_nm": 495, "em_nm": 519, "fwhm_nm": 44, "laser_nm": 488, "brightness": 4, "filter": "530/30", "color": "#10B981"},
    "PE": {"ex_nm": 565, "em_nm": 578, "fwhm_nm": 40, "laser_nm": 561, "brightness": 5, "filter": "585/42", "color": "#F59E0B"},
    "PerCP-Cy5.5": {"ex_nm": 482, "em_nm": 695, "fwhm_nm": 60, "laser_nm": 488, "brightness": 3, "filter": "695/40", "color": "#B45309"},
    "AF594": {"ex_nm": 590, "em_nm": 617, "fwhm_nm": 46, "laser_nm": 561, "brightness": 4, "filter": "610/20", "color": "#EA580C"},
    "PE-Cy7": {"ex_nm": 565, "em_nm": 785, "fwhm_nm": 52, "laser_nm": 561, "brightness": 4, "filter": "780/60", "color": "#DC2626"},
    "AF647": {"ex_nm": 650, "em_nm": 668, "fwhm_nm": 42, "laser_nm": 638, "brightness": 5, "filter": "670/30", "color": "#9333EA"},
    "APC": {"ex_nm": 650, "em_nm": 660, "fwhm_nm": 42, "laser_nm": 638, "brightness": 5, "filter": "670/30", "color": "#7C3AED"},
    "APC-Cy7": {"ex_nm": 650, "em_nm": 785, "fwhm_nm": 54, "laser_nm": 638, "brightness": 3, "filter": "780/60", "color": "#BE123C"},
}


class AntibodyEntry(BaseModel):
    target: str = Field(..., min_length=1, max_length=80)
    fluorophore: str
    antigen_density: Literal["low", "medium", "high"] = "medium"
    host_species: Literal["Mouse", "Rabbit", "Rat", "Goat", "Directly_Conjugated"] = "Directly_Conjugated"
    isotype: str = "IgG1"
    clone: str = ""


class PanelDesignRequest(BaseModel):
    modality: Literal["flow_cytometry", "multiplex_if"] = "flow_cytometry"
    available_lasers_nm: list[int] = Field(default_factory=lambda: [405, 488, 561, 638])
    entries: list[AntibodyEntry] = Field(default_factory=list)


def _skewed_emission_spectrum(wl: np.ndarray, peak_nm: float, fwhm_nm: float) -> np.ndarray:
    """Asymmetric skewed Gaussian emission profile capturing realistic red-tail fluorophore spillover."""
    sigma_blue = fwhm_nm / 2.6
    sigma_red = fwhm_nm / 1.75  # Longer red emission tail
    sigma = np.where(wl < peak_nm, sigma_blue, sigma_red)
    spec = np.exp(-0.5 * ((wl - peak_nm) / sigma) ** 2)
    return spec / max(float(np.max(spec)), 1e-9)


def evaluate_antibody_panel(req: PanelDesignRequest) -> dict[str, Any]:
    """Compute spectral spillover matrix, complexity score, antigen-brightness pairing, and host conflicts."""
    wl = np.linspace(380.0, 850.0, 236)
    entries = req.entries or [
        AntibodyEntry(target="DNA / Nuclei", fluorophore="DAPI", antigen_density="high"),
        AntibodyEntry(target="γH2AX (Ser139)", fluorophore="AF488", antigen_density="medium"),
        AntibodyEntry(target="Cleaved Caspase-3", fluorophore="PE", antigen_density="low"),
        AntibodyEntry(target="HER2 / ADC", fluorophore="AF647", antigen_density="high"),
    ]

    warnings: list[dict[str, Any]] = []
    spectra_out: list[dict[str, Any]] = []
    specs_arr: list[np.ndarray] = []
    resolved: list[tuple[AntibodyEntry, dict[str, Any]]] = []

    for ent in entries:
        fl = FLUOROPHORE_DB.get(ent.fluorophore)
        if not fl:
            warnings.append(
                {
                    "severity": "critical",
                    "category": "Unknown Fluorophore",
                    "message": f"Fluorophore '{ent.fluorophore}' for {ent.target} is not in optical database.",
                }
            )
            continue
        resolved.append((ent, fl))
        sp = _skewed_emission_spectrum(wl, fl["em_nm"], fl["fwhm_nm"])
        specs_arr.append(sp)
        spectra_out.append(
            {
                "label": f"{ent.target} ({ent.fluorophore})",
                "fluorophore": ent.fluorophore,
                "target": ent.target,
                "laser_nm": fl["laser_nm"],
                "em_nm": fl["em_nm"],
                "brightness": fl["brightness"],
                "color": fl["color"],
                "emission_curve": [round(float(v), 4) for v in sp],
            }
        )

        # Laser availability check
        if fl["laser_nm"] not in req.available_lasers_nm:
            warnings.append(
                {
                    "severity": "critical",
                    "category": "Missing Laser Line",
                    "message": f"{ent.target} ({ent.fluorophore}) requires a {fl['laser_nm']} nm laser not selected in instrument configuration.",
                }
            )

        # Antigen density vs fluorophore brightness pairing check
        if ent.antigen_density == "low" and fl["brightness"] <= 3:
            warnings.append(
                {
                    "severity": "warning",
                    "category": "Brightness Pairing",
                    "message": f"Low-abundance target '{ent.target}' is paired with moderate/dim fluorophore {ent.fluorophore} (brightness {fl['brightness']}/5); consider PE, BV421, or AF647/APC.",
                }
            )

    # Host-species secondary-antibody cross-reactivity check (for indirect multiplex IF)
    if req.modality == "multiplex_if":
        by_host: dict[str, list[str]] = {}
        for ent, _ in resolved:
            if ent.host_species != "Directly_Conjugated":
                key = f"{ent.host_species} ({ent.isotype})"
                by_host.setdefault(key, []).append(ent.target)
        for key, targets in by_host.items():
            if len(targets) >= 2:
                warnings.append(
                    {
                        "severity": "critical",
                        "category": "Host Cross-Reactivity",
                        "message": f"Indirect secondary-antibody conflict: {', '.join(targets)} share {key}. Use directly conjugated primaries or distinct host species/isotypes.",
                    }
                )

    # Pairwise spectral spillover matrix (% of donor emission falling inside acceptor bandpass window)
    n = len(resolved)
    spill_matrix = np.zeros((n, n), dtype=np.float64)
    labels = [f"{e.target} ({e.fluorophore})" for e, _ in resolved]

    for i in range(n):
        ent_i, fl_i = resolved[i]
        sp_i = specs_arr[i]
        for j in range(n):
            if i == j:
                spill_matrix[i, j] = 100.0
                continue
            ent_j, fl_j = resolved[j]
            center_j, bw_j = (float(x) for x in fl_j["filter"].split("/"))
            band_j = (wl >= center_j - bw_j / 2.0) & (wl <= center_j + bw_j / 2.0)
            band_i_c, band_i_bw = (float(x) for x in fl_i["filter"].split("/"))
            band_i = (wl >= band_i_c - band_i_bw / 2.0) & (wl <= band_i_c + band_i_bw / 2.0)
            in_self = max(float(np.sum(sp_i[band_i])), 1e-6)
            in_other = float(np.sum(sp_i[band_j]))
            # Cross-laser attenuation factor (same laser = 1.0, nearby laser = 0.35, distant = 0.12)
            ldiff = abs(fl_i["laser_nm"] - fl_j["laser_nm"])
            laser_factor = 1.0 if ldiff == 0 else (0.35 if ldiff <= 90 else 0.12)
            spill_pct = min(100.0, 100.0 * (in_other / in_self) * laser_factor)
            spill_matrix[i, j] = round(spill_pct, 1)

            if spill_pct >= 45.0:
                warnings.append(
                    {
                        "severity": "critical",
                        "category": "Channel Collision",
                        "message": f"Severe spectral overlap ({spill_pct:.1f}%): {ent_i.fluorophore} ({ent_i.target}) spills directly into {ent_j.fluorophore} ({ent_j.target}) detector {fl_j['filter']}.",
                    }
                )
            elif spill_pct >= 18.0:
                warnings.append(
                    {
                        "severity": "warning",
                        "category": "Spillover Compensation",
                        "message": f"Moderate spillover ({spill_pct:.1f}%) from {ent_i.fluorophore} into {ent_j.fluorophore}; include single-stain compensation controls.",
                    }
                )

    off_diag = [spill_matrix[i, j] for i in range(n) for j in range(n) if i != j]
    complexity_score = round(float(np.mean(off_diag)) if off_diag else 0.0, 2)
    panel_status = (
        "conflict"
        if any(w["severity"] == "critical" for w in warnings)
        else ("caution" if warnings else "optimal")
    )

    return {
        "module_id": "antibody_panel_designer",
        "module_version": "1.0.0",
        "modality": req.modality,
        "panel_status": panel_status,
        "mean_off_diagonal_spillover_pct": complexity_score,
        "wavelengths_nm": [round(float(w), 1) for w in wl],
        "spectra": spectra_out,
        "spillover_matrix": {
            "labels": labels,
            "values": spill_matrix.tolist(),
        },
        "warnings": warnings,
        "available_fluorophores": sorted(FLUOROPHORE_DB.keys()),
    }
