"""ELISpot Analyzer Module Adapter (Phase 6B) — preserving SpotSight EVOS M7000 validated methodology.

Supports:
- EVOS M7000 & generic filename-to-well parsing (A01–H12)
- Auto circular well membrane ROI detection + adjustable inset margin
- Beer-Lambert colorimetric Optical Density (BCIP/NBT, AEC, TMB, Grayscale)
- ROI-masked illumination/background correction
- Watershed spot segmentation with circularity dust-fiber rejection
- Audited manual + Add Spot / - Remove Spot overrides
- Multi-well immunology statistics: Donor-matched negative control subtraction, Net SFU / 10^6 cells, Stimulation Index (SI), and Z'-factor QC
"""

from __future__ import annotations

import base64
import io
import math
import re
from typing import Any, Literal

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from pydantic import BaseModel, Field
from scipy import ndimage as ndi
from skimage import feature, filters, measure, morphology, segmentation

from backend.core.units import normalize_well

STAIN_WEIGHTS: dict[str, tuple[float, float, float]] = {
    "BCIP_NBT": (0.45, 0.45, 0.10),  # Purple-blue absorbs red+green strongly
    "AEC": (0.10, 0.55, 0.35),       # Red-brown absorbs green+blue
    "TMB": (0.65, 0.25, 0.10),       # Blue-cyan absorbs red
    "Grayscale": (0.299, 0.587, 0.114),
}

EVOS_WELL_PATTERNS = [
    re.compile(r"[_-]([A-Ha-h](?:0?[1-9]|1[0-2]))(?:f\d+d\d+|[_.-]|$)"),
    re.compile(r"r0?([1-8])c0?([1-9]|1[0-2])", re.IGNORECASE),
]


def parse_elispot_filename_well(filename: str) -> str | None:
    """Extract canonical 96-well ID (e.g. 'A01') from EVOS M7000 or generic well image filenames."""
    for pat in EVOS_WELL_PATTERNS:
        m = pat.search(filename)
        if not m:
            continue
        if len(m.groups()) == 2:
            r = chr(ord("A") + int(m.group(1)) - 1)
            return f"{r}{int(m.group(2)):02d}"
        return normalize_well(m.group(1))
    return None


class ManualSpotEdit(BaseModel):
    action: Literal["add", "remove"]
    x: float
    y: float
    spot_id: int | None = None
    reason: str = "Manual scientist review"


class ELISpotConfig(BaseModel):
    stain: Literal["BCIP_NBT", "AEC", "TMB", "Grayscale"] = "BCIP_NBT"
    pixel_size_um: float = Field(default=8.5, gt=0.1)
    roi_inset_pct: float = Field(default=8.0, ge=0.0, le=25.0)
    od_threshold: float = Field(default=0.14, gt=0.02, le=1.5)
    min_spot_area_px: int = Field(default=6, ge=2, le=200)
    min_circularity: float = Field(default=0.45, ge=0.1, le=0.95)
    cells_plated_per_well: int = Field(default=250000, ge=1000)
    tntc_confluence_pct: float = Field(default=35.0, ge=10.0, le=90.0)


def _encode_png(fig: plt.Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def analyze_elispot_well_image(
    rgb_or_gray: np.ndarray,
    config: ELISpotConfig | None = None,
    *,
    manual_edits: list[ManualSpotEdit] | None = None,
    render_overlay: bool = False,
) -> dict[str, Any]:
    """Quantify spots in a brightfield ELISpot well image with circular ROI detection, illumination correction, and watershed splitting."""
    cfg = config or ELISpotConfig()
    arr = np.asarray(rgb_or_gray, dtype=np.float64)
    if arr.ndim == 3 and arr.shape[2] >= 3:
        wr, wg, wb = STAIN_WEIGHTS[cfg.stain]
        gray = wr * arr[:, :, 0] + wg * arr[:, :, 1] + wb * arr[:, :, 2]
    else:
        gray = arr

    max_val = 65535.0 if float(np.max(gray)) > 255.0 else 255.0
    h, w = gray.shape

    # Auto circular well membrane ROI (bright interior vs dark plastic well wall)
    try:
        wall_t = float(filters.threshold_otsu(gray))
    except ValueError:
        wall_t = float(np.mean(gray))
    interior = ndi.binary_fill_holes(gray > wall_t * 0.72)
    props = measure.regionprops(measure.label(interior))
    if props:
        largest = max(props, key=lambda p: p.area)
        cy, cx = float(largest.centroid[0]), float(largest.centroid[1])
        rad = math.sqrt(largest.area / math.pi) * (1.0 - cfg.roi_inset_pct / 100.0)
    else:
        cy, cx = h / 2.0, w / 2.0
        rad = min(h, w) * 0.42 * (1.0 - cfg.roi_inset_pct / 100.0)

    yy, xx = np.mgrid[0:h, 0:w]
    roi_mask = ((yy - cy) ** 2 + (xx - cx) ** 2) <= rad**2

    # Beer-Lambert Optical Density + ROI-masked background/vignetting subtraction
    od = -np.log10(np.clip(gray / max(max_val, 1.0), 1e-4, 1.0))
    bg_od = filters.gaussian(np.where(roi_mask, od, float(np.median(od[roi_mask])) if np.any(roi_mask) else 0.0), sigma=18.0)
    delta_od = np.where(roi_mask, np.maximum(0.0, od - bg_od), 0.0)

    spot_mask = morphology.remove_small_objects(delta_od > cfg.od_threshold, max_size=max(1, cfg.min_spot_area_px - 1))

    # Reject elongated dust fibers / scratches BEFORE watershed splitting so they are not broken into false spots
    rejected_fibers = 0
    cc_labels = measure.label(spot_mask)
    cleaned_mask = np.zeros_like(spot_mask, dtype=bool)
    for cc in measure.regionprops(cc_labels):
        cc_area = float(cc.area)
        cc_perim = max(float(cc.perimeter), 1e-6)
        cc_circ = min(1.0, (4.0 * math.pi * cc_area) / (cc_perim**2))
        axis_ratio = float(cc.axis_major_length) / max(float(cc.axis_minor_length), 1.0)
        if (cc.eccentricity > 0.94 and axis_ratio > 3.2) or (cc_circ < cfg.min_circularity and cc.eccentricity > 0.88):
            rejected_fibers += 1
            continue
        cleaned_mask[cc_labels == cc.label] = True

    dist = ndi.distance_transform_edt(cleaned_mask)
    peaks = feature.peak_local_max(dist, min_distance=4, labels=cleaned_mask)
    if len(peaks) > 0:
        markers = np.zeros_like(cleaned_mask, dtype=np.int32)
        for idx, (ry, rx) in enumerate(peaks, start=1):
            markers[ry, rx] = idx
        spot_labels = segmentation.watershed(-dist, markers, mask=cleaned_mask)
    else:
        spot_labels = measure.label(cleaned_mask)

    px_area_um2 = cfg.pixel_size_um**2
    spots: list[dict[str, Any]] = []

    for prop in measure.regionprops(spot_labels, intensity_image=delta_od):
        area_px = float(prop.area)
        if area_px < cfg.min_spot_area_px:
            continue
        perim = max(float(prop.perimeter), 1e-6)
        circ = min(1.0, (4.0 * math.pi * area_px) / (perim**2))
        if circ < cfg.min_circularity and prop.eccentricity > 0.92:
            rejected_fibers += 1
            continue
        iod = float(np.sum(delta_od[spot_labels == prop.label]))
        spots.append(
            {
                "spot_id": int(prop.label),
                "x": round(float(prop.centroid[1]), 1),
                "y": round(float(prop.centroid[0]), 1),
                "area_um2": round(area_px * px_area_um2, 1),
                "diameter_um": round(float(prop.equivalent_diameter_area * cfg.pixel_size_um), 1),
                "mean_od": round(float(prop.intensity_mean), 4),
                "peak_od": round(float(prop.intensity_max), 4),
                "iod": round(iod, 3),
                "circularity": round(circ, 3),
                "source": "auto",
            }
        )

    # Apply audited manual spot edits (+ Add / - Remove)
    edits_applied = 0
    for ed in manual_edits or []:
        if ed.action == "remove":
            before = len(spots)
            if ed.spot_id is not None:
                spots = [s for s in spots if s["spot_id"] != ed.spot_id]
            else:
                spots = [s for s in spots if math.hypot(s["x"] - ed.x, s["y"] - ed.y) > 8.0]
            if len(spots) < before:
                edits_applied += 1
        elif ed.action == "add":
            new_sid = max((s["spot_id"] for s in spots), default=0) + 1
            spots.append(
                {
                    "spot_id": new_sid,
                    "x": round(ed.x, 1),
                    "y": round(ed.y, 1),
                    "area_um2": round(25.0 * px_area_um2, 1),
                    "diameter_um": round(5.6 * cfg.pixel_size_um, 1),
                    "mean_od": round(cfg.od_threshold * 1.5, 4),
                    "peak_od": round(cfg.od_threshold * 2.0, 4),
                    "iod": round(cfg.od_threshold * 35.0, 3),
                    "circularity": 1.0,
                    "source": "manual_add",
                }
            )
            edits_applied += 1

    roi_area_px = max(float(np.sum(roi_mask)), 1.0)
    confluence_pct = 100.0 * float(np.sum(spot_mask)) / roi_area_px
    tntc = confluence_pct >= cfg.tntc_confluence_pct

    overlay_b64 = None
    if render_overlay:
        fig, ax = plt.subplots(figsize=(3.8, 3.8))
        disp = np.clip(arr / max_val, 0, 1) if arr.ndim == 3 else np.clip(gray / max_val, 0, 1)
        ax.imshow(disp, cmap=None if arr.ndim == 3 else "gray")
        circ_patch = plt.Circle((cx, cy), rad, color="#14B8A6", fill=False, linewidth=1.6, linestyle="--")
        ax.add_patch(circ_patch)
        if spots:
            ax.scatter(
                [s["x"] for s in spots],
                [s["y"] for s in spots],
                s=22,
                facecolors="none",
                edgecolors=["#F43F5E" if s["source"] == "auto" else "#22C55E" for s in spots],
                linewidths=1.0,
            )
        ax.set_axis_off()
        overlay_b64 = _encode_png(fig)

    diams = [s["diameter_um"] for s in spots]
    iods = [s["iod"] for s in spots]
    return {
        "sfu_count": len(spots),
        "sfu_per_million": round(len(spots) * (1_000_000.0 / cfg.cells_plated_per_well), 1),
        "mean_spot_diameter_um": round(float(np.mean(diams)), 1) if diams else 0.0,
        "total_iod": round(float(np.sum(iods)), 2),
        "confluence_pct": round(confluence_pct, 2),
        "tntc_flagged": bool(tntc),
        "rejected_fiber_artifacts": rejected_fibers,
        "manual_edits_applied": edits_applied,
        "manual_audit_log": [ed.model_dump() for ed in (manual_edits or [])],
        "roi_center_xy": [round(cx, 1), round(cy, 1)],
        "roi_radius_px": round(rad, 1),
        "spots": spots,
        "overlay_png": overlay_b64,
    }


def _synthesize_elispot_well(
    n_true_spots: int,
    rng: np.random.Generator,
    *,
    include_fiber: bool = False,
    size: int = 200,
) -> np.ndarray:
    """Generate a realistic BCIP/NBT brightfield ELISpot well image with dark rim, vignetting, spots, and optional dust fiber."""
    yy, xx = np.mgrid[0:size, 0:size]
    cy, cx = size / 2.0, size / 2.0
    r = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    well_rad = size * 0.44

    # Bright ivory membrane with subtle radial vignetting; dark plastic outside rim
    membrane = 232.0 - 18.0 * ((r / well_rad) ** 2) + rng.normal(0.0, 2.2, size=(size, size))
    img = np.stack([membrane, membrane - 2.0, membrane - 5.0], axis=-1)
    outside = r > well_rad
    img[outside] = [32.0, 34.0, 38.0]

    placed: list[tuple[float, float]] = []
    for _ in range(n_true_spots):
        for _attempt in range(30):
            ang = rng.uniform(0, 2 * math.pi)
            dist = math.sqrt(rng.uniform(0.0, 1.0)) * (well_rad * 0.80)
            sy, sx = cy + dist * math.sin(ang), cx + dist * math.cos(ang)
            if all(math.hypot(sy - py, sx - px) > 9.0 for py, px in placed):
                placed.append((sy, sx))
                sigma = rng.uniform(2.1, 3.4)
                amp = rng.uniform(95.0, 145.0)
                spot = np.exp(-(((yy - sy) ** 2 + (xx - sx) ** 2) / (2.0 * sigma**2)))
                # BCIP/NBT purple-blue absorbs R & G strongly
                img[:, :, 0] -= amp * spot
                img[:, :, 1] -= amp * 0.95 * spot
                img[:, :, 2] -= amp * 0.40 * spot
                break

    if include_fiber:
        # Thin elongated scratch/dust fiber that circularity filter should reject
        for t in range(-28, 29):
            fy, fx = int(cy + t * 0.7), int(cx + t * 0.7)
            img[fy - 1 : fy + 1, fx - 1 : fx + 1, :] -= 90.0

    return np.clip(img, 0, 255).astype(np.uint8)


def run_synthetic_elispot_plate(
    config: ELISpotConfig | None = None,
    seed: int = 2026,
) -> dict[str, Any]:
    """Run a realistic 24-well PBMC IFN-gamma ELISpot plate (3 donors × 4 antigen conditions × 2 replicates)."""
    cfg = config or ELISpotConfig()
    rng = np.random.default_rng(seed)

    conditions = [
        ("Unstimulated_DMSO", "negative", 3),
        ("Neoantigen_Pool_A", "sample", 28),
        ("Neoantigen_Pool_B", "sample", 14),
        ("PHA_Positive_Ctrl", "positive", 65),
    ]

    well_rows: list[dict[str, Any]] = []
    previews: list[dict[str, Any]] = []
    col_idx = 0

    for donor_i in range(1, 4):
        donor = f"Donor_{donor_i:02d}"
        donor_mult = 0.85 + 0.15 * donor_i
        for cond_name, role, base_spots in conditions:
            for rep in (1, 2):
                row_l = chr(ord("A") + (donor_i - 1) * 2 + (rep - 1))
                col_n = conditions.index((cond_name, role, base_spots)) + 1
                well_id = f"{row_l}{col_n:02d}"
                n_true = max(1, int(round(base_spots * donor_mult + rng.integers(-2, 3))))
                img = _synthesize_elispot_well(
                    n_true,
                    rng,
                    include_fiber=(donor_i == 1 and rep == 1 and cond_name == "Neoantigen_Pool_A"),
                )
                res = analyze_elispot_well_image(
                    img,
                    cfg,
                    render_overlay=(donor_i == 1 and rep == 1),
                )
                well_rows.append(
                    {
                        "well": well_id,
                        "donor": donor,
                        "condition": cond_name,
                        "role": role,
                        "replicate": rep,
                        "true_synthetic_spots": n_true,
                        "sfu_count": res["sfu_count"],
                        "sfu_per_million": res["sfu_per_million"],
                        "mean_spot_diameter_um": res["mean_spot_diameter_um"],
                        "total_iod": res["total_iod"],
                        "confluence_pct": res["confluence_pct"],
                        "tntc_flagged": res["tntc_flagged"],
                        "rejected_fiber_artifacts": res["rejected_fiber_artifacts"],
                    }
                )
                if res["overlay_png"]:
                    previews.append(
                        {
                            "well": well_id,
                            "condition": cond_name,
                            "donor": donor,
                            "sfu_count": res["sfu_count"],
                            "sfu_per_million": res["sfu_per_million"],
                            "overlay_png": res["overlay_png"],
                        }
                    )
                col_idx += 1

    # Donor-matched negative control subtraction & Stimulation Index (SI)
    neg_by_donor: dict[str, float] = {}
    for donor in {w["donor"] for w in well_rows}:
        nvals = [w["sfu_count"] for w in well_rows if w["donor"] == donor and w["role"] == "negative"]
        neg_by_donor[donor] = float(np.mean(nvals)) if nvals else 0.0

    for w in well_rows:
        bg = neg_by_donor.get(w["donor"], 0.0)
        net = max(0.0, w["sfu_count"] - bg)
        w["net_sfu"] = round(net, 2)
        w["net_sfu_per_million"] = round(net * (1_000_000.0 / cfg.cells_plated_per_well), 1)
        w["stimulation_index"] = round(w["sfu_count"] / max(bg, 1.0), 2)
        w["positive_call"] = bool(net >= 10.0 and w["stimulation_index"] >= 2.0)

    # Group summary + Plate Z'
    neg_all = np.array([w["sfu_count"] for w in well_rows if w["role"] == "negative"], dtype=np.float64)
    pos_all = np.array([w["sfu_count"] for w in well_rows if w["role"] == "positive"], dtype=np.float64)
    z_prime = None
    if neg_all.size >= 2 and pos_all.size >= 2:
        denom = abs(float(np.mean(pos_all) - np.mean(neg_all)))
        if denom > 1e-9:
            z_prime = round(float(1.0 - 3.0 * (np.std(pos_all, ddof=1) + np.std(neg_all, ddof=1)) / denom), 4)

    group_summary = []
    for cond_name, role, _ in conditions:
        grp = [w for w in well_rows if w["condition"] == cond_name]
        sfus = np.array([w["sfu_count"] for w in grp], dtype=np.float64)
        nets = np.array([w["net_sfu_per_million"] for w in grp], dtype=np.float64)
        sis = np.array([w["stimulation_index"] for w in grp], dtype=np.float64)
        group_summary.append(
            {
                "condition": cond_name,
                "role": role,
                "n_wells": len(grp),
                "mean_sfu": round(float(np.mean(sfus)), 2),
                "sd_sfu": round(float(np.std(sfus, ddof=1)), 2) if len(sfus) >= 2 else 0.0,
                "mean_net_sfu_per_million": round(float(np.mean(nets)), 1),
                "mean_stimulation_index": round(float(np.mean(sis)), 2),
                "positive_wells": sum(1 for w in grp if w["positive_call"]),
            }
        )

    return {
        "module_id": "elispot_analyzer",
        "module_version": "0.6.0",
        "adapter_compat": "SpotSight EVOS M7000 Compatible Adapter",
        "config": cfg.model_dump(),
        "z_prime": z_prime,
        "group_summary": group_summary,
        "wells": well_rows,
        "well_previews": previews,
    }
