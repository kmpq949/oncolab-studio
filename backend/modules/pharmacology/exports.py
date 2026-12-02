"""Publication & data exports for Universal Pharmacology Analyzer.

Supports:
- Multi-sheet Excel workbooks (.xlsx) with Summary, Metrics, Fit Parameters, Replicate Fits, QC, Normalized Data, Raw Data, Excluded Observations, and Methods & Formulas
- CSV and Parquet tabular exports
- JSON reproducible analysis manifest
- Methods summary (Markdown)
- High-resolution Matplotlib figures (SVG, PDF, PNG, TIFF at configurable DPI)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import polars as pl

from backend import __release_name__, __version__

PALETTE = [
    "#0F4C5C",
    "#1D4ED8",
    "#D97706",
    "#BE123C",
    "#047857",
    "#6D28D9",
    "#0E7490",
    "#B45309",
]


def export_excel_workbook(
    run_meta: dict[str, Any],
    results: dict[str, Any],
    output_path: Path,
) -> Path:
    """Export comprehensive multi-sheet Excel workbook preserving raw & normalized data, QC, fits, and formulas."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ranking_df = pd.DataFrame(results.get("ranking_table", []))
    norm_records = results.get("normalized_records", [])
    norm_df = pd.DataFrame(norm_records)

    raw_cols = [
        c
        for c in [
            "row_id",
            "plate_id",
            "well",
            "compound",
            "control_type",
            "cell_line",
            "time_point",
            "biological_replicate",
            "technical_replicate",
            "concentration_raw",
            "concentration_unit_raw",
            "raw_response",
        ]
        if c in norm_df.columns
    ]
    raw_df = norm_df[raw_cols] if raw_cols else pd.DataFrame()

    fit_rows = []
    rep_rows = []
    for c in results.get("curves", []):
        f = c.get("fit", {})
        fit_rows.append(
            {
                "series_id": c["series_id"],
                "compound": c["compound"],
                "cell_line": c["cell_line"],
                "time_point": c["time_point"],
                "model": f.get("model_selected"),
                "selection_reason": f.get("selection_reason"),
                "converged": f.get("converged"),
                "bottom": f.get("bottom"),
                "top": f.get("top"),
                "hill_slope": f.get("hill_slope"),
                "asymmetry": f.get("asymmetry"),
                "r_squared": f.get("r_squared"),
                "adj_r_squared": f.get("adj_r_squared"),
                "rmse": f.get("rmse"),
                "aic": f.get("aic"),
                "aicc": f.get("aicc"),
                "bic": f.get("bic"),
                "shapiro_p": f.get("shapiro_p"),
                "durbin_watson": f.get("durbin_watson"),
                "flags": "; ".join(c.get("flags", [])),
            }
        )
        for rf in c.get("biological_replicates", {}).get("individual_fits", []):
            rep_rows.append(
                {
                    "series_id": c["series_id"],
                    "compound": c["compound"],
                    "cell_line": c["cell_line"],
                    "biological_replicate": rf["replicate_id"],
                    "n_wells": rf["n_wells"],
                    "converged": rf["converged"],
                    "relative_potency": rf["relative_potency"]["display_text"],
                    "p_metric": rf["relative_potency"].get("p_metric"),
                    "hill_slope": rf["hill_slope"],
                    "r_squared": rf["r_squared"],
                }
            )

    qc_rows = []
    for p in results.get("qc_summary", {}).get("plates", []):
        qc_rows.append(
            {
                "plate_id": p["plate_id"],
                "plate_format": p["plate_format"],
                "qc_status": p["qc_status"],
                "z_prime": p["z_prime"],
                "robust_z_prime": p["robust_z_prime"],
                "ssmd": p["ssmd"],
                "cv_vehicle_pct": p["cv_vehicle_pct"],
                "cv_positive_pct": p["cv_positive_pct"],
                "signal_to_background": p["signal_to_background"],
                "signal_to_blank": p["signal_to_blank"],
                "edge_effect_detected": p["edge_effect"].get("detected"),
                "edge_diff_pct": p["edge_effect"].get("percent_difference"),
                "edge_p_value": p["edge_effect"].get("p_value"),
                "flags": "; ".join(p.get("flags", [])),
            }
        )

    excl_df = pd.DataFrame(run_meta.get("excluded_observations", []))
    methods_df = pd.DataFrame(
        [{"metric": k, "mathematical_definition": v} for k, v in results.get("metric_definitions", {}).items()]
    )
    summary_df = pd.DataFrame(
        [
            {"field": "Software", "value": __release_name__},
            {"field": "Designation", "value": "Research Use Only (Not GxP Validated)"},
            {"field": "Analysis Run ID", "value": run_meta.get("id", "")},
            {"field": "Run Name", "value": run_meta.get("name", "")},
            {"field": "Created At (UTC)", "value": run_meta.get("created_at", "")},
            {"field": "Normalization", "value": results.get("config", {}).get("normalization_method", "")},
            {"field": "Model Selection", "value": results.get("config", {}).get("model_type", "")},
            {"field": "Input SHA-256", "value": json.dumps(run_meta.get("input_checksums", {}))},
            {"field": "Overall QC Status", "value": results.get("qc_summary", {}).get("overall_status", "")},
            {"field": "Warnings", "value": "; ".join(results.get("warnings", []))},
        ]
    )

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        ranking_df.to_excel(writer, sheet_name="Metrics", index=False)
        pd.DataFrame(fit_rows).to_excel(writer, sheet_name="Fit_Parameters", index=False)
        if rep_rows:
            pd.DataFrame(rep_rows).to_excel(writer, sheet_name="Replicate_Fits", index=False)
        pd.DataFrame(qc_rows).to_excel(writer, sheet_name="QC_Report", index=False)
        norm_df.to_excel(writer, sheet_name="Normalized_Data", index=False)
        raw_df.to_excel(writer, sheet_name="Raw_Data", index=False)
        (excl_df if not excl_df.empty else pd.DataFrame([{"note": "No user-approved exclusions."}])).to_excel(
            writer, sheet_name="Excluded_Observations", index=False
        )
        methods_df.to_excel(writer, sheet_name="Methods_and_Formulas", index=False)
    return output_path


def export_metrics_csv(results: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(results.get("ranking_table", [])).to_csv(output_path, index=False)
    return output_path


def export_normalized_parquet(results: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(results.get("normalized_records", []))
    pl.from_pandas(df).write_parquet(output_path, compression="zstd")
    return output_path


def export_reproducible_config_json(
    run_meta: dict[str, Any],
    results: dict[str, Any],
    output_path: Path,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "software_version": __version__,
        "release_name": __release_name__,
        "research_use_only": True,
        "run_id": run_meta.get("id"),
        "project_id": run_meta.get("project_id"),
        "experiment_id": run_meta.get("experiment_id"),
        "input_dataset_id": run_meta.get("input_dataset_id"),
        "input_checksums": run_meta.get("input_checksums", {}),
        "created_at": run_meta.get("created_at"),
        "parameters": results.get("config", {}),
        "excluded_observations": run_meta.get("excluded_observations", []),
        "warnings": results.get("warnings", []),
        "ranking_table": results.get("ranking_table", []),
    }
    output_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return output_path


def export_methods_markdown(
    run_meta: dict[str, Any],
    results: dict[str, Any],
    output_path: Path,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cfg = results.get("config", {})
    qc = results.get("qc_summary", {})
    lines = [
        f"# Analysis Methods & Summary — {run_meta.get('name', 'Universal Pharmacology Run')}",
        "",
        f"- **Software**: {__release_name__} (Research Use Only)",
        f"- **Run ID**: `{run_meta.get('id', '')}`",
        f"- **Timestamp (UTC)**: {run_meta.get('created_at', '')}",
        f"- **Input Checksums (SHA-256)**: `{json.dumps(run_meta.get('input_checksums', {}))}`",
        "",
        "## Data Preparation & Normalization",
        f"- Normalization method: `{cfg.get('normalization_method')}`",
        f"- Blank subtraction: `{cfg.get('subtract_blank')}`",
        f"- Plate-specific normalization: `{cfg.get('plate_specific_normalization')}`",
        f"- Control summary statistic: `{cfg.get('control_summary_stat')}`",
        "- Unmodified raw measurements were retained; normalized values were never clipped below 0% or above 100%.",
        "",
        "## Curve Fitting Configuration",
        f"- Model selection: `{cfg.get('model_type')}`",
        f"- Response direction: `{cfg.get('response_direction')}`",
        f"- Weighting: `{cfg.get('weighting')}`",
        f"- Robust regression loss: `{cfg.get('robust_loss')}`",
        f"- Hill slope bounds: `{cfg.get('hill_bounds')}`",
        f"- User-approved excluded observations: `{len(run_meta.get('excluded_observations', []))}`",
        "",
        "## Quality Control Summary",
        f"- Overall QC status: **{qc.get('overall_status', 'unknown').upper()}**",
    ]
    for p in qc.get("plates", []):
        lines.append(
            f"  - Plate `{p['plate_id']}`: Z'={p['z_prime']}, Robust Z'={p['robust_z_prime']}, "
            f"SSMD={p['ssmd']}, Vehicle %CV={p['cv_vehicle_pct']}%, S/B={p['signal_to_background']}, "
            f"Edge effect={p['edge_effect'].get('detected')}"
        )
    lines.extend(["", "## Mathematical Definitions"])
    for k, v in results.get("metric_definitions", {}).items():
        lines.append(f"- **{k}**: {v}")
    lines.extend(["", "## Warnings & Limitations"])
    if results.get("warnings"):
        for w in results["warnings"]:
            lines.append(f"- {w}")
    else:
        lines.append("- No analytical warnings recorded.")
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path


def export_publication_figure(
    results: dict[str, Any],
    output_path: Path,
    *,
    fmt: str = "svg",
    dpi: int = 300,
    title: str = "Dose-Response Curves — OncoLab Studio",
    width_in: float = 8.0,
    height_in: float = 5.2,
    series_ids: list[str] | None = None,
) -> Path:
    """Render publication-quality SVG, PDF, PNG, or TIFF figure via Matplotlib."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    curves = results.get("curves", [])
    if series_ids:
        chosen = [c for c in curves if c["series_id"] in set(series_ids)]
        if chosen:
            curves = chosen
    curves = curves[:12]

    fig, ax = plt.subplots(figsize=(width_in, height_in), dpi=dpi)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    display_unit = results.get("display_unit", "uM")
    norm_method = results.get("config", {}).get("normalization_method", "percent_viability")
    y_label = norm_method.replace("_", " ").title()

    for idx, c in enumerate(curves):
        color = PALETTE[idx % len(PALETTE)]
        rs = c.get("replicate_summaries", [])
        if rs:
            xs = [s["concentration_display"] for s in rs if s["concentration_display"] and s["concentration_display"] > 0]
            ys = [s["mean"] for s in rs if s["concentration_display"] and s["concentration_display"] > 0]
            yerr = [s["sd"] or 0.0 for s in rs if s["concentration_display"] and s["concentration_display"] > 0]
            rel_txt = c["metrics"]["relative_ic50"]["display_text"]
            lbl = f"{c['compound']}" + (f" ({c['cell_line']})" if c.get("cell_line") else "") + f" — {c['potency_label']}: {rel_txt}"
            ax.errorbar(
                xs,
                ys,
                yerr=yerr,
                fmt="o",
                color=color,
                markersize=5,
                capsize=2.5,
                elinewidth=1.0,
                alpha=0.9,
                label=lbl,
            )
        grid = c.get("prediction_grid", [])
        if grid:
            gx = [p["concentration_display"] for p in grid if p["concentration_display"] and p["concentration_display"] > 0]
            gy = [p["predicted"] for p in grid if p["concentration_display"] and p["concentration_display"] > 0]
            ax.plot(gx, gy, "-", color=color, linewidth=1.8)
            ci_lo = [p["ci95_low"] for p in grid if p["concentration_display"] and p["concentration_display"] > 0]
            ci_hi = [p["ci95_high"] for p in grid if p["concentration_display"] and p["concentration_display"] > 0]
            if all(v is not None and math.isfinite(v) for v in ci_lo + ci_hi):
                ax.fill_between(gx, ci_lo, ci_hi, color=color, alpha=0.12)

    ax.set_xscale("log")
    ax.set_xlabel(f"Concentration ({display_unit})", fontsize=10, fontweight="bold", color="#1B2A4A")
    ax.set_ylabel(y_label, fontsize=10, fontweight="bold", color="#1B2A4A")
    ax.set_title(title, fontsize=11.5, fontweight="bold", color="#0F4C5C", pad=12)
    ax.grid(True, which="major", linestyle="--", linewidth=0.5, alpha=0.35, color="#94A3B8")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    if curves:
        ax.legend(fontsize=7.5, frameon=True, facecolor="#F8FAFC", edgecolor="#CBD5E1", loc="best")
    fig.text(
        0.99,
        0.01,
        f"Generated by {__release_name__} · Research Use Only",
        ha="right",
        fontsize=6.5,
        color="#64748B",
    )
    plt.tight_layout(rect=(0, 0.03, 1, 1))
    save_fmt = "tiff" if fmt.lower() in {"tif", "tiff"} else fmt.lower()
    fig.savefig(output_path, format=save_fmt, dpi=dpi)
    plt.close(fig)
    return output_path
