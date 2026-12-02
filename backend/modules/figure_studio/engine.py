"""Scientific Figure Studio engine (Phase 8A).

Composes publication-quality multi-panel figures (1x1, 1x2, 2x2, 2x3) with bold A/B/C/D panel labels,
colorblind-safe scientific palettes, calibrated microscopy overlays, and editable SVG / PDF / PNG / TIFF
exports at 150-600 DPI strictly from real saved analysis run outputs.
"""

from __future__ import annotations

import base64
import io
from typing import Any, Literal

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
import numpy as np
from pydantic import BaseModel, Field

PALETTES: dict[str, list[str]] = {
    "oncolab_teal": ["#0F766E", "#1E3A8A", "#D97706", "#DC2626", "#7C3AED", "#0284C7", "#059669"],
    "okabe_ito": ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#000000"],
    "nature_muted": ["#3B5B92", "#C44E52", "#55A868", "#8172B3", "#CCB974", "#64B5CD", "#4C72B0"],
}

LAYOUT_DIMS: dict[str, tuple[int, int]] = {
    "1x1": (1, 1),
    "1x2": (1, 2),
    "2x2": (2, 2),
    "2x3": (2, 3),
}


class PanelSpec(BaseModel):
    panel_type: Literal[
        "dose_response",
        "potency_waterfall",
        "synergy_heatmap",
        "qc_control_chart",
        "cell_cycle",
        "organoid_correlation",
        "microscopy_overlay",
        "elispot_summary",
    ] = "dose_response"
    run_id: str | None = None
    title: str = ""


class FigureComposeConfig(BaseModel):
    title: str = "OncoLab Studio — Multi-Panel Scientific Figure"
    layout_grid: Literal["1x1", "1x2", "2x2", "2x3"] = "2x2"
    palette: Literal["oncolab_teal", "okabe_ito", "nature_muted"] = "oncolab_teal"
    width_in: float = Field(default=10.5, ge=4.0, le=20.0)
    height_in: float = Field(default=7.5, ge=3.0, le=18.0)
    dpi: int = Field(default=300, ge=150, le=600)
    fmt: Literal["svg", "pdf", "png", "tiff"] = "png"
    panels: list[PanelSpec] = Field(default_factory=list)


def _style_axis(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(labelsize=8.5)
    ax.grid(True, linestyle="--", alpha=0.25, linewidth=0.6)


def _find_run(
    runs_by_id: dict[str, tuple[dict[str, Any], dict[str, Any]]],
    run_id: str | None,
    module_id: str,
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    if run_id and run_id in runs_by_id:
        return runs_by_id[run_id]
    for rec, res in runs_by_id.values():
        if rec.get("module_id") == module_id:
            return rec, res
    return None


def _render_panel(
    ax: plt.Axes,
    spec: PanelSpec,
    runs_by_id: dict[str, tuple[dict[str, Any], dict[str, Any]]],
    colors: list[str],
) -> None:
    pt = spec.panel_type

    if pt == "dose_response":
        found = _find_run(runs_by_id, spec.run_id, "universal_pharmacology")
        if not found:
            ax.text(0.5, 0.5, "No Pharmacology run available", ha="center", va="center", fontsize=9, color="#64748B")
            ax.set_axis_off()
            return
        _, res = found
        curves = res.get("curves", [])[:6]
        for idx, c in enumerate(curves):
            col = colors[idx % len(colors)]
            label = f"{c.get('compound')} ({c.get('cell_line') or 'All'})"
            pts = c.get("points", [])
            xs = [p["concentration_display"] for p in pts if (p.get("concentration_display") or 0) > 0 and not p.get("excluded")]
            ys = [p["response_norm"] for p in pts if (p.get("concentration_display") or 0) > 0 and not p.get("excluded")]
            if xs:
                ax.scatter(xs, ys, s=16, color=col, alpha=0.65)
            fx = c.get("fit", {}).get("curve_x_display", [])
            fy = c.get("fit", {}).get("curve_y", [])
            if fx and fy:
                ax.plot(fx, fy, color=col, linewidth=1.8, label=label)
        ax.set_xscale("log")
        ax.set_xlabel(f"Concentration ({res.get('config', {}).get('display_unit', 'uM')})", fontsize=9)
        ax.set_ylabel("Normalized Response (%)", fontsize=9)
        ax.set_title(spec.title or "Dose-Response Curves", fontsize=10, fontweight="bold")
        handles, _ = ax.get_legend_handles_labels()
        if handles:
            ax.legend(fontsize=7, frameon=False, loc="best")
        _style_axis(ax)

    elif pt == "potency_waterfall":
        found = _find_run(runs_by_id, spec.run_id, "universal_pharmacology")
        if not found:
            ax.text(0.5, 0.5, "No Pharmacology run available", ha="center", va="center", fontsize=9, color="#64748B")
            ax.set_axis_off()
            return
        _, res = found
        ranking = res.get("ranking_table", [])[:10]
        labels = [f"{r.get('compound')}\n{r.get('cell_line') or ''}".strip() for r in ranking]
        vals = [float(r.get("emax_pct") or 0.0) for r in ranking]
        y_pos = np.arange(len(labels))
        ax.barh(y_pos, vals, color=[colors[i % len(colors)] for i in range(len(labels))], alpha=0.88)
        ax.set_yticks(y_pos)
        ax.set_yticklabels(labels, fontsize=7.5)
        ax.invert_yaxis()
        ax.set_xlabel("Observed Emax (%)", fontsize=9)
        ax.set_title(spec.title or "Compound Efficacy Ranking (Emax)", fontsize=10, fontweight="bold")
        _style_axis(ax)

    elif pt == "synergy_heatmap":
        found = _find_run(runs_by_id, spec.run_id, "drug_synergy")
        if not found:
            ax.text(0.5, 0.5, "No Drug Synergy run available", ha="center", va="center", fontsize=9, color="#64748B")
            ax.set_axis_off()
            return
        _, res = found
        pairs = res.get("pairs", [])
        if not pairs:
            ax.text(0.5, 0.5, "No synergy pairs found", ha="center", va="center", fontsize=9)
            ax.set_axis_off()
            return
        pair = next(
            (
                p
                for p in pairs
                if str(p.get("models", {}).get("bliss", {}).get("summary", {}).get("classification", "")).lower()
                == "synergistic"
            ),
            pairs[0],
        )
        raw_mat = pair.get("models", {}).get("bliss", {}).get("delta_matrix") or [[0.0]]
        mat = np.asarray([[np.nan if v is None else float(v) for v in row] for row in raw_mat], dtype=np.float64)
        im = ax.imshow(mat, cmap="RdBu_r", vmin=-30, vmax=30, aspect="auto")
        concs_b = pair.get("concs_b", [])
        concs_a = pair.get("concs_a", [])
        ax.set_xticks(range(len(concs_b)))
        ax.set_xticklabels([f"{v:g}" for v in concs_b], fontsize=7.5)
        ax.set_yticks(range(len(concs_a)))
        ax.set_yticklabels([f"{v:g}" for v in concs_a], fontsize=7.5)
        ax.set_xlabel(f"{pair['drug_b']} (uM)", fontsize=8.5)
        ax.set_ylabel(f"{pair['drug_a']} (uM)", fontsize=8.5)
        ax.set_title(spec.title or f"Bliss Synergy: {pair['drug_a']} + {pair['drug_b']}", fontsize=9.5, fontweight="bold")
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="Excess (%)")

    elif pt == "qc_control_chart":
        found = _find_run(runs_by_id, spec.run_id, "assay_qc")
        if not found:
            ax.text(0.5, 0.5, "No Longitudinal Assay QC run available", ha="center", va="center", fontsize=9, color="#64748B")
            ax.set_axis_off()
            return
        _, res = found
        plates = res.get("plates", [])
        xs = np.arange(len(plates))
        zps = [p.get("z_prime") if p.get("z_prime") is not None else np.nan for p in plates]
        ax.plot(xs, zps, "-o", color=colors[0], linewidth=1.8, markersize=5)
        ax.axhline(0.5, color="#DC2626", linestyle="--", linewidth=1.2, label="Z' = 0.50 Threshold")
        ax.set_xticks(xs)
        ax.set_xticklabels([p.get("plate_id", f"P{i+1}") for i, p in enumerate(plates)], rotation=35, ha="right", fontsize=7.5)
        ax.set_ylabel("Z'-Factor", fontsize=9)
        ax.set_title(spec.title or "Longitudinal Assay QC (Z'-Factor)", fontsize=10, fontweight="bold")
        ax.legend(fontsize=7.5, frameon=False)
        _style_axis(ax)

    elif pt == "cell_cycle":
        found = _find_run(runs_by_id, spec.run_id, "single_cell_phenotyping")
        if not found:
            ax.text(0.5, 0.5, "No Single-Cell run available", ha="center", va="center", fontsize=9, color="#64748B")
            ax.set_axis_off()
            return
        _, res = found
        rows = res.get("cell_cycle", {}).get("by_condition", [])[:6]
        conds = [r["condition"] for r in rows]
        x = np.arange(len(conds))
        bottom = np.zeros(len(conds))
        for pi, (key, lbl) in enumerate([("sub_g1_pct", "Sub-G1"), ("g0_g1_pct", "G0/G1"), ("s_pct", "S"), ("g2_m_pct", "G2/M")]):
            vals = np.array([float(r.get(key, 0.0)) for r in rows])
            ax.bar(x, vals, bottom=bottom, label=lbl, color=colors[pi % len(colors)], width=0.6)
            bottom += vals
        ax.set_xticks(x)
        ax.set_xticklabels(conds, rotation=20, ha="right", fontsize=7.5)
        ax.set_ylabel("Population (%)", fontsize=9)
        ax.set_title(spec.title or "Single-Cell Cell-Cycle Distribution", fontsize=10, fontweight="bold")
        ax.legend(fontsize=7, frameon=False, ncol=2)
        _style_axis(ax)

    elif pt == "organoid_correlation":
        found = _find_run(runs_by_id, spec.run_id, "organoid_intelligence")
        if not found:
            ax.text(0.5, 0.5, "No Organoid run available", ha="center", va="center", fontsize=9, color="#64748B")
            ax.set_axis_off()
            return
        _, res = found
        recs = res.get("well_records", [])
        xs = np.array([float(r.get("ctg3d_viability_pct", 0.0)) for r in recs])
        ys = np.array([float(r.get("image_viability_pct", 0.0)) for r in recs])
        ax.scatter(xs, ys, color=colors[0], s=24, alpha=0.8)
        if len(xs) >= 2:
            m_slope, b_int = np.polyfit(xs, ys, 1)
            lx = np.linspace(float(np.min(xs)), float(np.max(xs)), 50)
            ax.plot(lx, m_slope * lx + b_int, "--", color=colors[1], linewidth=1.5)
        pr = res.get("ctg3d_correlation", {}).get("pearson_r")
        ax.set_xlabel("CellTiter-Glo 3D Viability (%)", fontsize=9)
        ax.set_ylabel("Image Live/Dead Viability (%)", fontsize=9)
        ax.set_title(spec.title or f"Organoid Image vs CTG-3D (r = {pr})", fontsize=9.5, fontweight="bold")
        _style_axis(ax)

    elif pt == "microscopy_overlay":
        found = _find_run(runs_by_id, spec.run_id, "microscopy_image_analysis")
        if not found or not found[1].get("composite_overlay_png"):
            ax.text(0.5, 0.5, "No Microscopy composite overlay available", ha="center", va="center", fontsize=9, color="#64748B")
            ax.set_axis_off()
            return
        data_uri = found[1]["composite_overlay_png"]
        b64 = data_uri.split(",", 1)[1] if "," in data_uri else data_uri
        img = mpimg.imread(io.BytesIO(base64.b64decode(b64)), format="png")
        ax.imshow(img)
        ax.set_title(spec.title or "Multichannel Microscopy (Scale Bar 20 µm)", fontsize=9.5, fontweight="bold")
        ax.set_axis_off()

    elif pt == "elispot_summary":
        found = _find_run(runs_by_id, spec.run_id, "elispot_analyzer")
        if not found:
            ax.text(0.5, 0.5, "No ELISpot run available", ha="center", va="center", fontsize=9, color="#64748B")
            ax.set_axis_off()
            return
        _, res = found
        groups = res.get("group_summary", [])
        labels = [g["condition"] for g in groups]
        vals = [float(g.get("mean_net_sfu_per_million", 0.0)) for g in groups]
        x = np.arange(len(labels))
        ax.bar(x, vals, color=[colors[i % len(colors)] for i in range(len(labels))], width=0.6)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=7.5)
        ax.set_ylabel("Net SFU / 10⁶ Cells", fontsize=9)
        ax.set_title(spec.title or f"ELISpot Response (Z'={res.get('z_prime')})", fontsize=9.5, fontweight="bold")
        _style_axis(ax)


def compose_multipanel_figure(
    runs_with_results: list[tuple[dict[str, Any], dict[str, Any]]],
    config: FigureComposeConfig | None = None,
) -> tuple[bytes, str, str]:
    """Render a multi-panel publication figure and return (export_bytes, media_type, preview_png_data_uri)."""
    cfg = config or FigureComposeConfig()
    rows, cols = LAYOUT_DIMS[cfg.layout_grid]
    n_slots = rows * cols
    colors = PALETTES[cfg.palette]

    runs_by_id = {rec["id"]: (rec, res) for rec, res in runs_with_results}

    # Auto-fill default panels from available runs if caller did not specify enough panels
    panels = list(cfg.panels)
    if not panels:
        module_to_panel = [
            ("universal_pharmacology", "dose_response"),
            ("universal_pharmacology", "potency_waterfall"),
            ("drug_synergy", "synergy_heatmap"),
            ("organoid_intelligence", "organoid_correlation"),
            ("microscopy_image_analysis", "microscopy_overlay"),
            ("elispot_analyzer", "elispot_summary"),
            ("single_cell_phenotyping", "cell_cycle"),
            ("assay_qc", "qc_control_chart"),
        ]
        for mod_id, ptype in module_to_panel:
            if len(panels) >= n_slots:
                break
            for rec, _ in runs_with_results:
                if rec.get("module_id") == mod_id:
                    panels.append(PanelSpec(panel_type=ptype, run_id=rec["id"]))  # type: ignore[arg-type]
                    break
        while len(panels) < n_slots:
            fallback_types = ["dose_response", "synergy_heatmap", "organoid_correlation", "elispot_summary", "cell_cycle", "qc_control_chart"]
            panels.append(PanelSpec(panel_type=fallback_types[len(panels) % len(fallback_types)]))  # type: ignore[arg-type]

    fig, axes = plt.subplots(rows, cols, figsize=(cfg.width_in, cfg.height_in), squeeze=False)
    fig.patch.set_facecolor("white")

    panel_letters = "ABCDEF"
    for idx in range(n_slots):
        r, c = divmod(idx, cols)
        ax = axes[r, c]
        if idx < len(panels):
            _render_panel(ax, panels[idx], runs_by_id, colors)
            ax.text(
                -0.12,
                1.08,
                panel_letters[idx],
                transform=ax.transAxes,
                fontsize=13,
                fontweight="bold",
                color="#0F172A",
                va="top",
                ha="left",
            )
        else:
            ax.set_axis_off()

    fig.suptitle(cfg.title, fontsize=12.5, fontweight="bold", color="#0F172A", y=0.99)
    fig.text(
        0.5,
        0.005,
        "OncoLab Studio — Research Use Only (RUO) | Generated strictly from local quantitative outputs",
        ha="center",
        fontsize=7.5,
        color="#64748B",
    )
    fig.tight_layout(rect=[0.02, 0.025, 0.99, 0.94])

    # Render live PNG preview
    preview_buf = io.BytesIO()
    fig.savefig(preview_buf, format="png", dpi=130)
    preview_uri = "data:image/png;base64," + base64.b64encode(preview_buf.getvalue()).decode("ascii")

    # Render requested export format
    out_buf = io.BytesIO()
    fmt = cfg.fmt.lower()
    if fmt == "svg":
        fig.savefig(out_buf, format="svg")
        media = "image/svg+xml"
    elif fmt == "pdf":
        fig.savefig(out_buf, format="pdf")
        media = "application/pdf"
    elif fmt == "tiff":
        fig.savefig(out_buf, format="tiff", dpi=cfg.dpi)
        media = "image/tiff"
    else:
        fig.savefig(out_buf, format="png", dpi=cfg.dpi)
        media = "image/png"

    plt.close(fig)
    return out_buf.getvalue(), media, preview_uri
