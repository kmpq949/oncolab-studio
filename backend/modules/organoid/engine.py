"""Organoid Intelligence computational engine (Phase 5).

Provides genuine scikit-image + SciPy 2D/3D organoid analysis:
- Watershed organoid segmentation & debris filtering
- Calibrated diameter (um), area (um^2), spherical/voxel volume (um^3), circularity, solidity
- Automated lumen detection (interior cavity ratio)
- Live/dead fluorescence viability (green vs red) & spatial core-vs-rim biomarker penetration ratio
- Fragmentation index & inter-organoid heterogeneity (diameter CV%)
- Organoid-level 4PL pharmacology & Pearson/Spearman correlation with CellTiter-Glo 3D luminescence
"""

from __future__ import annotations

import base64
import io
import math
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from scipy import ndimage as ndi
from scipy import stats
from skimage import feature, filters, measure, morphology, segmentation

from backend.modules.pharmacology.models import PharmacologyConfig
from backend.modules.pharmacology.pipeline import run_pharmacology_analysis


class OrganoidConfig(BaseModel):
    pixel_size_um: float = Field(default=2.0, gt=0.0)
    z_step_um: float = Field(default=5.0, gt=0.0)
    min_organoid_diameter_um: float = Field(default=35.0, gt=5.0)
    fragment_diameter_max_um: float = Field(default=35.0, gt=2.0)
    threshold_scale: float = Field(default=1.0, gt=0.2, le=3.0)


def _encode_png(fig: plt.Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def segment_organoid_image(
    brightfield_or_mask_signal: np.ndarray,
    *,
    live_channel: np.ndarray | None = None,
    dead_channel: np.ndarray | None = None,
    config: OrganoidConfig | None = None,
    render_overlay: bool = False,
) -> dict[str, Any]:
    """Segment 2D or 3D organoid volume/image and quantify morphology, lumens, live/dead, rim/core, and fragmentation."""
    cfg = config or OrganoidConfig()
    arr = np.asarray(brightfield_or_mask_signal, dtype=np.float64)
    is_3d = arr.ndim == 3
    img_2d = np.max(arr, axis=0) if is_3d else arr

    smooth = filters.gaussian(img_2d, sigma=1.4)
    try:
        thresh = float(filters.threshold_otsu(smooth)) * cfg.threshold_scale
    except ValueError:
        thresh = float(np.mean(smooth) + np.std(smooth))

    raw_mask = smooth > thresh
    raw_mask = morphology.remove_small_objects(raw_mask, max_size=11)
    filled = ndi.binary_fill_holes(raw_mask)

    # Distance-transform watershed to split touching organoids
    dist = ndi.distance_transform_edt(filled)
    min_rad_px = max(3, int(round((cfg.min_organoid_diameter_um / 2.0) / cfg.pixel_size_um)))
    coords = feature.peak_local_max(dist, min_distance=max(4, min_rad_px), labels=filled)
    if len(coords) > 0:
        markers = np.zeros(filled.shape, dtype=np.int32)
        for idx, (r, c) in enumerate(coords, start=1):
            markers[r, c] = idx
        labels = segmentation.watershed(-dist, markers, mask=filled)
    else:
        labels = measure.label(filled)

    px_area_um2 = cfg.pixel_size_um**2
    min_org_area_px = math.pi * ((cfg.min_organoid_diameter_um / (2.0 * cfg.pixel_size_um)) ** 2)

    organoids: list[dict[str, Any]] = []
    fragment_count = 0

    live_2d = (np.max(live_channel, axis=0) if (live_channel is not None and live_channel.ndim == 3) else live_channel)
    dead_2d = (np.max(dead_channel, axis=0) if (dead_channel is not None and dead_channel.ndim == 3) else dead_channel)

    for prop in measure.regionprops(labels):
        area_px = float(prop.area)
        equiv_diam_um = float(prop.equivalent_diameter_area * cfg.pixel_size_um)
        if area_px < min_org_area_px:
            if equiv_diam_um >= 8.0 and equiv_diam_um <= cfg.fragment_diameter_max_um:
                fragment_count += 1
            continue

        obj_mask = labels == prop.label
        # Lumen detection: holes inside filled object that were absent in raw_mask
        lumen_mask = obj_mask & (~raw_mask)
        lumen_area_px = float(np.sum(lumen_mask))
        lumen_ratio = lumen_area_px / max(area_px, 1.0)
        has_lumen = lumen_ratio >= 0.06 and lumen_area_px >= 9.0

        # Volume: direct 3D voxel count if 3D stack provided, else calibrated spherical approximation (4/3 pi r^3)
        if is_3d:
            vol_voxels = float(np.sum((arr > thresh) & obj_mask[None, :, :]))
            volume_um3 = vol_voxels * px_area_um2 * cfg.z_step_um
        else:
            radius_um = equiv_diam_um / 2.0
            volume_um3 = (4.0 / 3.0) * math.pi * (radius_um**3)

        perimeter = max(float(prop.perimeter), 1e-6)
        circularity = float(min(1.0, (4.0 * math.pi * area_px) / (perimeter**2)))

        # Live/dead & spatial rim-vs-core biomarker distribution
        live_mean = float(np.mean(live_2d[obj_mask])) if live_2d is not None else None
        dead_mean = float(np.mean(dead_2d[obj_mask])) if dead_2d is not None else None
        viab_pct: float | None = None
        if live_mean is not None and dead_mean is not None and (live_mean + dead_mean) > 1e-9:
            viab_pct = 100.0 * live_mean / (live_mean + dead_mean)

        rim_to_core: float | None = None
        if live_2d is not None:
            erode_px = max(2, int(round(prop.equivalent_diameter_area * 0.18)))
            core_mask = morphology.erosion(obj_mask, morphology.disk(erode_px))
            rim_mask = obj_mask & (~core_mask)
            if np.any(core_mask) and np.any(rim_mask):
                core_sig = float(np.mean(live_2d[core_mask]))
                rim_sig = float(np.mean(live_2d[rim_mask]))
                if core_sig > 1e-9:
                    rim_to_core = rim_sig / core_sig

        organoids.append(
            {
                "organoid_id": int(prop.label),
                "area_um2": round(area_px * px_area_um2, 1),
                "diameter_um": round(equiv_diam_um, 2),
                "volume_um3": round(volume_um3, 1),
                "circularity": round(circularity, 3),
                "solidity": round(float(prop.solidity), 3),
                "has_lumen": bool(has_lumen),
                "lumen_area_fraction": round(lumen_ratio, 3),
                "live_mean_intensity": round(live_mean, 2) if live_mean is not None else None,
                "dead_mean_intensity": round(dead_mean, 2) if dead_mean is not None else None,
                "image_viability_pct": round(viab_pct, 2) if viab_pct is not None else None,
                "rim_to_core_ratio": round(rim_to_core, 3) if rim_to_core is not None else None,
            }
        )

    diams = np.array([o["diameter_um"] for o in organoids], dtype=np.float64)
    vols = np.array([o["volume_um3"] for o in organoids], dtype=np.float64)
    viabs = np.array([o["image_viability_pct"] for o in organoids if o["image_viability_pct"] is not None], dtype=np.float64)

    n_org = len(organoids)
    frag_index = fragment_count / max(1, n_org + fragment_count)
    diam_cv = float(100.0 * np.std(diams, ddof=1) / np.mean(diams)) if n_org >= 2 and np.mean(diams) > 0 else 0.0

    overlay_b64 = None
    if render_overlay:
        fig, ax = plt.subplots(figsize=(4.4, 4.4))
        rgb = np.zeros((*img_2d.shape, 3), dtype=np.float64)
        bf_norm = img_2d / max(float(np.percentile(img_2d, 99.5)), 1e-6)
        if live_2d is not None and dead_2d is not None:
            g_norm = np.clip(live_2d / max(float(np.percentile(live_2d, 99.5)), 1e-6), 0, 1)
            r_norm = np.clip(dead_2d / max(float(np.percentile(dead_2d, 99.5)), 1e-6), 0, 1)
            rgb[:, :, 0] = np.clip(0.25 * bf_norm + 0.85 * r_norm, 0, 1)
            rgb[:, :, 1] = np.clip(0.25 * bf_norm + 0.85 * g_norm, 0, 1)
            rgb[:, :, 2] = np.clip(0.35 * bf_norm, 0, 1)
        else:
            rgb[:, :, 0] = rgb[:, :, 1] = rgb[:, :, 2] = np.clip(bf_norm, 0, 1)
        ax.imshow(rgb)
        for o in organoids:
            bmask = segmentation.find_boundaries(labels == o["organoid_id"], mode="outer")
            ys, xs = np.where(bmask)
            ax.plot(xs, ys, ".", color="#38BDF8" if o["has_lumen"] else "#FDE047", markersize=0.9)
        # Calibrated 100 um scale bar
        bar_px = 100.0 / cfg.pixel_size_um
        h, w = img_2d.shape
        ax.plot([w - 15 - bar_px, w - 15], [h - 16, h - 16], color="white", linewidth=3)
        ax.text(w - 15 - bar_px / 2, h - 22, "100 µm", color="white", ha="center", fontsize=8, fontweight="bold")
        ax.set_axis_off()
        overlay_b64 = _encode_png(fig)

    return {
        "is_3d_stack": is_3d,
        "organoid_count": n_org,
        "fragment_count": fragment_count,
        "fragmentation_index": round(frag_index, 4),
        "mean_diameter_um": round(float(np.mean(diams)), 2) if n_org else 0.0,
        "median_diameter_um": round(float(np.median(diams)), 2) if n_org else 0.0,
        "diameter_cv_pct": round(diam_cv, 2),
        "mean_volume_um3": round(float(np.mean(vols)), 1) if n_org else 0.0,
        "lumen_positive_pct": round(100.0 * sum(1 for o in organoids if o["has_lumen"]) / max(1, n_org), 2),
        "mean_image_viability_pct": round(float(np.mean(viabs)), 2) if viabs.size else None,
        "organoids": organoids,
        "overlay_png": overlay_b64,
    }


def _synthesize_organoid_field(
    *,
    conc_uM: float,
    rng: np.random.Generator,
    shape: tuple[int, int] = (220, 220),
    pixel_size_um: float = 2.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generate realistic synthetic multichannel organoid image (signal, live Calcein, dead EthD-1) with lumens & dose shrinkage."""
    yy, xx = np.mgrid[0 : shape[0], 0 : shape[1]]
    sig = rng.normal(12.0, 2.0, size=shape)
    live = rng.normal(8.0, 1.5, size=shape)
    dead = rng.normal(8.0, 1.5, size=shape)

    # Dose-dependent drug response (true IC50 ~ 0.35 uM): shrinks organoids, collapses lumens, shifts live -> dead, adds fragments
    eff = 0.0 if conc_uM <= 0 else 1.0 / (1.0 + (0.35 / conc_uM) ** 1.35)
    n_intact = max(2, int(round(9 - 5 * eff)))
    centers = [(48, 52), (50, 115), (52, 172), (112, 50), (115, 112), (114, 174), (174, 54), (172, 116), (170, 172)]

    for i in range(n_intact):
        cy, cx = centers[i]
        cy += int(rng.integers(-8, 9))
        cx += int(rng.integers(-8, 9))
        base_rad_um = rng.normal(52.0 * (1.0 - 0.52 * eff), 5.0)
        rad_px = max(10.0, base_rad_um / pixel_size_um)
        r2 = (yy - cy) ** 2 + (xx - cx) ** 2
        org = r2 <= rad_px**2
        # Cystic lumen present in healthy organoids, collapses at high dose
        has_lumen = (i % 2 == 0) and (eff < 0.6)
        lumen = r2 <= (rad_px * 0.45) ** 2 if has_lumen else np.zeros_like(org)
        wall = org & (~lumen)

        sig[wall] += rng.normal(145.0, 10.0)
        live_amp = max(15.0, 180.0 * (1.0 - 0.85 * eff))
        dead_amp = 15.0 + 175.0 * eff
        live[wall] += live_amp
        # Outer rim shows stronger drug-induced cell death than core
        rim = wall & (r2 >= (rad_px * 0.65) ** 2)
        dead[wall] += dead_amp * 0.7
        dead[rim] += dead_amp * 0.5

    # Drug-induced fragmentation debris at higher doses
    n_frags = int(round(1 + 10 * eff))
    for _ in range(n_frags):
        fy, fx = int(rng.integers(15, shape[0] - 15)), int(rng.integers(15, shape[1] - 15))
        fr = rng.uniform(3.0, 6.5)
        fmask = ((yy - fy) ** 2 + (xx - fx) ** 2) <= fr**2
        sig[fmask] += 110.0
        dead[fmask] += 130.0

    return np.clip(sig, 0, 255), np.clip(live, 0, 255), np.clip(dead, 0, 255)


def run_synthetic_organoid_study(
    config: OrganoidConfig | None = None,
    seed: int = 2026,
) -> dict[str, Any]:
    """Run full multi-dose, multi-biological-replicate organoid segmentation, morphology, pharmacology, and CTG 3D correlation."""
    cfg = config or OrganoidConfig()
    rng = np.random.default_rng(seed)
    concs = [0.0, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0]

    well_records: list[dict[str, Any]] = []
    preview_panels: list[dict[str, Any]] = []

    for rep in range(1, 4):
        for ci, conc in enumerate(concs):
            sig, live, dead = _synthesize_organoid_field(
                conc_uM=conc, rng=rng, pixel_size_um=cfg.pixel_size_um
            )
            seg = segment_organoid_image(
                sig,
                live_channel=live,
                dead_channel=dead,
                config=cfg,
                render_overlay=(rep == 1 and ci in {0, 3, 6}),
            )
            # Paired synthetic CellTiter-Glo 3D luminescence correlated with live organoid biomass
            eff = 0.0 if conc <= 0 else 1.0 / (1.0 + (0.35 / conc) ** 1.35)
            ctg3d_pct = max(3.0, 100.0 * (1.0 - 0.88 * eff) + float(rng.normal(0.0, 3.5)))

            well_records.append(
                {
                    "plate_id": f"ORG3D_Rep{rep}",
                    "well": f"A{ci + 1:02d}",
                    "compound": "DMSO" if conc == 0 else "ONC-101_ATRi",
                    "concentration": conc,
                    "concentration_unit": "uM",
                    "control_type": "vehicle" if conc == 0 else "treatment",
                    "cell_line": "PDO-CRC-014 (Organoid)",
                    "time_point": "120h",
                    "biological_replicate": f"BioRep_{rep}",
                    "technical_replicate": "1",
                    "organoid_count": seg["organoid_count"],
                    "fragment_count": seg["fragment_count"],
                    "fragmentation_index": seg["fragmentation_index"],
                    "mean_diameter_um": seg["mean_diameter_um"],
                    "diameter_cv_pct": seg["diameter_cv_pct"],
                    "mean_volume_um3": seg["mean_volume_um3"],
                    "lumen_positive_pct": seg["lumen_positive_pct"],
                    "image_viability_pct": seg["mean_image_viability_pct"] or 0.0,
                    "ctg3d_viability_pct": round(ctg3d_pct, 2),
                }
            )
            if seg["overlay_png"]:
                preview_panels.append(
                    {
                        "label": f"{'DMSO Vehicle' if conc == 0 else f'ONC-101 {conc} uM'} (Rep 1)",
                        "concentration_uM": conc,
                        "organoid_count": seg["organoid_count"],
                        "mean_diameter_um": seg["mean_diameter_um"],
                        "lumen_positive_pct": seg["lumen_positive_pct"],
                        "image_viability_pct": seg["mean_image_viability_pct"],
                        "fragmentation_index": seg["fragmentation_index"],
                        "overlay_png": seg["overlay_png"],
                    }
                )

    df = pd.DataFrame(well_records)
    # Image-based viability vs CTG 3D correlation
    img_v = df["image_viability_pct"].to_numpy(dtype=np.float64)
    ctg_v = df["ctg3d_viability_pct"].to_numpy(dtype=np.float64)
    pr, pp = stats.pearsonr(img_v, ctg_v)
    sr, sp = stats.spearmanr(img_v, ctg_v)

    # Organoid-level pharmacology (4PL on image_viability_pct and mean_diameter_um)
    base_map = {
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
    }
    pharm_viab = run_pharmacology_analysis(
        df,
        {**base_map, "response": "image_viability_pct"},
        PharmacologyConfig(normalization_method="percent_viability", subtract_blank=False, bootstrap_n=40),
    )
    pharm_diam = run_pharmacology_analysis(
        df,
        {**base_map, "response": "mean_diameter_um"},
        PharmacologyConfig(normalization_method="percent_viability", subtract_blank=False, bootstrap_n=40),
    )

    dose_summary = (
        df.groupby(["compound", "concentration"], as_index=False)[
            [
                "organoid_count",
                "mean_diameter_um",
                "mean_volume_um3",
                "lumen_positive_pct",
                "fragmentation_index",
                "image_viability_pct",
                "ctg3d_viability_pct",
            ]
        ]
        .mean()
        .round(3)
        .to_dict(orient="records")
    )

    return {
        "module_id": "organoid_intelligence",
        "module_version": "0.5.0",
        "config": cfg.model_dump(),
        "well_records": well_records,
        "dose_summary": dose_summary,
        "preview_panels": preview_panels,
        "ctg3d_correlation": {
            "pearson_r": round(float(pr), 4),
            "pearson_p": round(float(pp), 8),
            "spearman_rho": round(float(sr), 4),
            "spearman_p": round(float(sp), 8),
            "n_wells": len(df),
        },
        "pharmacology": {
            "image_viability_ic50": pharm_viab["ranking_table"][0]["relative_potency_display"],
            "image_viability_value_uM": pharm_viab["ranking_table"][0]["relative_potency_value"],
            "diameter_ic50": pharm_diam["ranking_table"][0]["relative_potency_display"],
            "diameter_value_uM": pharm_diam["ranking_table"][0]["relative_potency_value"],
            "viability_curve": pharm_viab["curves"][0],
        },
    }
