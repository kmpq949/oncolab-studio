"""Western Blot Densitometry & PROTAC Target Degradation Analyzer (Phase 9).

Provides:
- Unmodified raw pixel lane/band densitometry with local flanking background subtraction
- Saturation audit (flags saturated pixels >=99.5% of dynamic range)
- Housekeeping loading control normalization (Target IOD / β-Actin or GAPDH IOD)
- % Remaining Protein & % Target Degradation relative to DMSO Vehicle
- 4PL nonlinear regression for PROTAC DC50 (50% Degradation Concentration) and observed Dmax (%)
- Annotated blot overlay PNG showing exact target & loading-control ROIs
"""

from __future__ import annotations

import base64
import io
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from backend.modules.pharmacology.models import PharmacologyConfig
from backend.modules.pharmacology.pipeline import run_pharmacology_analysis


class WesternBlotConfig(BaseModel):
    n_lanes: int = Field(default=8, ge=3, le=24)
    concentrations_uM: list[float] = Field(default_factory=lambda: [0.0, 0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0])
    target_band_y_frac: tuple[float, float] = (0.20, 0.44)
    loading_band_y_frac: tuple[float, float] = (0.62, 0.84)
    dark_bands_on_light_bg: bool = True
    target_name: str = "BRD4 (Target)"
    loading_control_name: str = "β-Actin (Loading)"
    compound_name: str = "PROTAC-dBET6"


def _encode_png(fig: plt.Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def analyze_western_blot_image(
    blot_image: np.ndarray,
    config: WesternBlotConfig | None = None,
    *,
    render_overlay: bool = True,
) -> dict[str, Any]:
    """Quantify target and loading-control band densitometry across lanes with local background subtraction."""
    cfg = config or WesternBlotConfig()
    arr = np.asarray(blot_image, dtype=np.float64)
    gray = np.mean(arr[:, :, :3], axis=2) if arr.ndim == 3 else arr
    h, w = gray.shape
    max_dyn = 65535.0 if float(np.max(gray)) > 255.0 else 255.0

    # Invert dark bands on light membrane into positive optical signal without altering raw image
    signal = (max_dyn - gray) if cfg.dark_bands_on_light_bg else gray
    saturated_pixels = int(np.sum(gray <= 1.0)) if cfg.dark_bands_on_light_bg else int(np.sum(gray >= max_dyn * 0.995))

    ty0, ty1 = int(h * cfg.target_band_y_frac[0]), int(h * cfg.target_band_y_frac[1])
    ly0, ly1 = int(h * cfg.loading_band_y_frac[0]), int(h * cfg.loading_band_y_frac[1])

    margin_x = int(w * 0.04)
    usable_w = max(w - 2 * margin_x, cfg.n_lanes * 4)
    lane_w = usable_w / cfg.n_lanes

    lanes: list[dict[str, Any]] = []
    concs = cfg.concentrations_uM
    for i in range(cfg.n_lanes):
        x0 = int(round(margin_x + i * lane_w + lane_w * 0.14))
        x1 = int(round(margin_x + (i + 1) * lane_w - lane_w * 0.14))

        def _measure_band(y0: int, y1: int, lx0: int = x0, lx1: int = x1) -> tuple[float, float]:
            band_roi = signal[y0:y1, lx0:lx1]
            # Local flanking background above & below the band ROI
            bg_top = signal[max(0, y0 - 8) : max(1, y0 - 1), lx0:lx1]
            bg_bot = signal[min(h - 1, y1 + 1) : min(h, y1 + 8), lx0:lx1]
            flanks = np.concatenate([bg_top.ravel(), bg_bot.ravel()])
            bg_med = float(np.median(flanks)) if flanks.size else 0.0
            net = np.maximum(0.0, band_roi - bg_med)
            return float(np.sum(net)), bg_med

        target_iod, target_bg = _measure_band(ty0, ty1)
        loading_iod, loading_bg = _measure_band(ly0, ly1)
        norm_ratio = target_iod / max(loading_iod, 1e-6)
        conc = concs[i] if i < len(concs) else float(i)

        lanes.append(
            {
                "lane": i + 1,
                "concentration_uM": conc,
                "control_type": "vehicle" if conc == 0.0 else "treatment",
                "x0": x0,
                "x1": x1,
                "target_iod": round(target_iod, 1),
                "target_local_bg": round(target_bg, 2),
                "loading_iod": round(loading_iod, 1),
                "loading_local_bg": round(loading_bg, 2),
                "normalized_ratio": round(norm_ratio, 5),
            }
        )

    veh_ratios = [ln["normalized_ratio"] for ln in lanes if ln["control_type"] == "vehicle"]
    veh_baseline = float(np.mean(veh_ratios)) if veh_ratios else max(lanes[0]["normalized_ratio"], 1e-6)
    loading_vals = np.array([ln["loading_iod"] for ln in lanes], dtype=np.float64)
    loading_cv = float(100.0 * np.std(loading_vals, ddof=1) / max(float(np.mean(loading_vals)), 1e-9)) if len(loading_vals) >= 2 else 0.0

    for ln in lanes:
        rem_pct = 100.0 * ln["normalized_ratio"] / max(veh_baseline, 1e-9)
        ln["remaining_pct"] = round(rem_pct, 2)
        ln["degradation_pct"] = round(100.0 - rem_pct, 2)

    treated = [ln for ln in lanes if ln["control_type"] == "treatment"]
    dmax_obs = round(max((ln["degradation_pct"] for ln in treated), default=0.0), 2)

    overlay_png = None
    if render_overlay:
        fig, ax = plt.subplots(figsize=(7.5, 3.2))
        ax.imshow(gray, cmap="gray", vmin=0, vmax=max_dyn)
        for ln in lanes:
            rect_t = patches.Rectangle((ln["x0"], ty0), ln["x1"] - ln["x0"], ty1 - ty0, linewidth=1.3, edgecolor="#0F766E", facecolor="none")
            rect_l = patches.Rectangle((ln["x0"], ly0), ln["x1"] - ln["x0"], ly1 - ly0, linewidth=1.3, edgecolor="#D97706", facecolor="none")
            ax.add_patch(rect_t)
            ax.add_patch(rect_l)
            lbl = "DMSO" if ln["concentration_uM"] == 0 else f"{ln['concentration_uM']:g}"
            ax.text((ln["x0"] + ln["x1"]) / 2, max(6, ty0 - 6), lbl, color="#0F172A", ha="center", fontsize=7.5, fontweight="bold")
        ax.text(4, (ty0 + ty1) / 2, cfg.target_name, color="#0F766E", fontsize=8, fontweight="bold", va="center", bbox={"facecolor": "white", "alpha": 0.75, "edgecolor": "none", "pad": 1.5})
        ax.text(4, (ly0 + ly1) / 2, cfg.loading_control_name, color="#B45309", fontsize=8, fontweight="bold", va="center", bbox={"facecolor": "white", "alpha": 0.75, "edgecolor": "none", "pad": 1.5})
        ax.set_axis_off()
        overlay_png = _encode_png(fig)

    return {
        "lanes": lanes,
        "loading_control_cv_pct": round(loading_cv, 2),
        "saturated_pixels": saturated_pixels,
        "dmax_observed_pct": dmax_obs,
        "overlay_png": overlay_png,
    }


def generate_synthetic_protac_blot(
    config: WesternBlotConfig | None = None,
    *,
    dc50_uM: float = 0.018,
    dmax_pct: float = 92.0,
    seed: int = 2026,
) -> np.ndarray:
    """Synthesize a realistic 8-lane chemiluminescent Western blot membrane image (dark bands on light background)."""
    cfg = config or WesternBlotConfig()
    rng = np.random.default_rng(seed)
    h, w = 220, 560
    yy, xx = np.mgrid[0:h, 0:w]

    # Slightly uneven membrane background (~232/255)
    img = 232.0 - 8.0 * (xx / w) + rng.normal(0.0, 2.5, size=(h, w))

    margin_x = int(w * 0.04)
    lane_w = (w - 2 * margin_x) / cfg.n_lanes
    ty_c = h * 0.5 * (cfg.target_band_y_frac[0] + cfg.target_band_y_frac[1])
    ly_c = h * 0.5 * (cfg.loading_band_y_frac[0] + cfg.loading_band_y_frac[1])

    for i, conc in enumerate(cfg.concentrations_uM[: cfg.n_lanes]):
        cx = margin_x + (i + 0.5) * lane_w
        load_factor = float(rng.uniform(0.92, 1.08))
        deg = 0.0 if conc <= 0 else (dmax_pct / 100.0) / (1.0 + (dc50_uM / conc) ** 1.25)
        target_amp = 155.0 * (1.0 - deg) * load_factor
        load_amp = 150.0 * load_factor

        # Elliptical protein bands
        band_t = np.exp(-(((yy - ty_c) / 7.5) ** 2 + ((xx - cx) / (lane_w * 0.28)) ** 2))
        band_l = np.exp(-(((yy - ly_c) / 7.0) ** 2 + ((xx - cx) / (lane_w * 0.28)) ** 2))
        img -= target_amp * band_t + load_amp * band_l

    return np.clip(img, 5.0, 252.0).astype(np.uint8)


def run_synthetic_western_study(config: WesternBlotConfig | None = None, seed: int = 2026) -> dict[str, Any]:
    """Run a 3-biological-replicate PROTAC Western blot study with densitometry + 4PL DC50 / Dmax quantification."""
    cfg = config or WesternBlotConfig()
    all_rows: list[dict[str, Any]] = []
    rep1_blot: dict[str, Any] = {}

    for rep in range(1, 4):
        img = generate_synthetic_protac_blot(cfg, seed=seed + rep * 17)
        res = analyze_western_blot_image(img, cfg, render_overlay=(rep == 1))
        if rep == 1:
            rep1_blot = res
        for ln in res["lanes"]:
            all_rows.append(
                {
                    "plate_id": f"WB_Rep{rep}",
                    "well": f"A{ln['lane']:02d}",
                    "compound": "DMSO" if ln["concentration_uM"] == 0 else cfg.compound_name,
                    "concentration": ln["concentration_uM"],
                    "concentration_unit": "uM",
                    "control_type": ln["control_type"],
                    "cell_line": "MV4-11 (AML)",
                    "time_point": "6h",
                    "biological_replicate": f"BioRep_{rep}",
                    "technical_replicate": "1",
                    "remaining_pct": ln["remaining_pct"],
                    "degradation_pct": ln["degradation_pct"],
                    "target_iod": ln["target_iod"],
                    "loading_iod": ln["loading_iod"],
                }
            )

    df = pd.DataFrame(all_rows)
    pharm = run_pharmacology_analysis(
        df,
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
            "response": "remaining_pct",
        },
        PharmacologyConfig(normalization_method="raw", subtract_blank=False, response_direction="decreasing", bootstrap_n=40),
    )

    dose_summary = (
        df.groupby(["compound", "concentration"], as_index=False)[["remaining_pct", "degradation_pct", "target_iod", "loading_iod"]]
        .mean()
        .round(2)
        .to_dict(orient="records")
    )

    return {
        "module_id": "western_blot",
        "module_version": "1.0.0",
        "config": cfg.model_dump(),
        "dc50_display": pharm["ranking_table"][0]["relative_potency_display"],
        "dc50_uM": pharm["ranking_table"][0]["relative_potency_value"],
        "dmax_observed_pct": round(float(df[df["control_type"] == "treatment"]["degradation_pct"].max()), 2),
        "loading_control_cv_pct": rep1_blot["loading_control_cv_pct"],
        "saturated_pixels": rep1_blot["saturated_pixels"],
        "overlay_png": rep1_blot["overlay_png"],
        "lanes_rep1": rep1_blot["lanes"],
        "dose_summary": dose_summary,
        "curve": pharm["curves"][0],
    }
