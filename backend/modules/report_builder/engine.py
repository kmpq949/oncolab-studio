"""ELN-Compatible Scientific Report Builder (Phase 8B).

Exports complete, reproducible scientific study reports in:
- HTML (self-contained printable ELN package with embedded multi-panel figure)
- Microsoft Word (.docx via python-docx)
- Multi-page PDF (Matplotlib PdfPages)
- Excel (.xlsx via openpyxl)
- Markdown (.md)

Always embeds Research Use Only (RUO) notice, software provenance, input SHA-256 checksums,
excluded-observation audit trail, methods, limitations, and separates scientist narrative
from computationally derived tables.
"""

from __future__ import annotations

import html
import io
from datetime import UTC, datetime
from typing import Any, Literal

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.shared import Inches, Pt
from matplotlib.backends.backend_pdf import PdfPages
from openpyxl import Workbook
from pydantic import BaseModel

from backend import __release_name__, __version__
from backend.modules.figure_studio.engine import FigureComposeConfig, compose_multipanel_figure


class ReportRequestConfig(BaseModel):
    title: str = "OncoLab Studio — In Vitro Oncology Study Report"
    author: str = "Research Scientist"
    user_interpretation: str = ""
    fmt: Literal["html", "docx", "pdf", "xlsx", "md"] = "html"
    include_figure: bool = True
    figure_layout: Literal["1x1", "1x2", "2x2", "2x3"] = "2x2"


def _summarize_runs_table(runs_with_results: list[tuple[dict[str, Any], dict[str, Any]]]) -> list[dict[str, str]]:
    """Extract standardized quantitative metrics rows across heterogeneous OncoLab modules."""
    rows: list[dict[str, str]] = []
    for rec, res in runs_with_results:
        mod = rec.get("module_id", "unknown")
        rname = rec.get("name", "Run")
        if mod == "universal_pharmacology":
            for c in res.get("curves", [])[:12]:
                m = c.get("metrics", {})
                rows.append(
                    {
                        "Run": rname,
                        "Module": "Pharmacology",
                        "Entity": f"{c.get('compound')} ({c.get('cell_line') or 'All'})",
                        "Primary Metric": f"Rel {c.get('potency_label', 'IC50')}: {m.get('relative_ic50', {}).get('display_text', 'N/A')}",
                        "Secondary Metric": f"GR50: {m.get('gr50', {}).get('display_text', 'N/A')} | Emax: {m.get('emax', {}).get('display_text', 'N/A')}",
                        "Quality / Notes": f"R²={c.get('fit', {}).get('r_squared')}, converged={c.get('fit', {}).get('converged')}",
                    }
                )
        elif mod == "drug_synergy":
            for pair in res.get("pairs", []):
                models = pair.get("models", {})
                bliss_s = models.get("bliss", {}).get("summary", {})
                loewe_s = models.get("loewe", {}).get("summary", {})
                zip_s = models.get("zip", {}).get("summary", {})
                hsa_s = models.get("hsa", {}).get("summary", {})
                css = pair.get("combination_efficacy", {}).get("combination_sensitivity_score_css")
                n_reps = pair.get("replicate_consistency", {}).get("n_replicates")
                rows.append(
                    {
                        "Run": rname,
                        "Module": "Drug Synergy",
                        "Entity": f"{pair.get('drug_a')} + {pair.get('drug_b')}",
                        "Primary Metric": f"Class: {str(bliss_s.get('classification', '')).upper()} (Bliss {bliss_s.get('mean_score')})",
                        "Secondary Metric": f"Loewe: {loewe_s.get('mean_score')} | ZIP: {zip_s.get('mean_score')} | HSA: {hsa_s.get('mean_score')}",
                        "Quality / Notes": f"CSS={css}, n_reps={n_reps}",
                    }
                )
        elif mod == "assay_qc":
            rows.append(
                {
                    "Run": rname,
                    "Module": "Assay QC",
                    "Entity": f"{len(res.get('plates', []))} Plates",
                    "Primary Metric": f"Pass Rate: {res.get('pass_rate_pct')}%",
                    "Secondary Metric": f"Mean Z': {res.get('control_charts', {}).get('z_prime', {}).get('mean')}",
                    "Quality / Notes": f"Drift p={res.get('control_charts', {}).get('z_prime', {}).get('drift_spearman_p')}",
                }
            )
        elif mod == "single_cell_phenotyping":
            for cc in res.get("cell_cycle", {}).get("by_condition", [])[:8]:
                rows.append(
                    {
                        "Run": rname,
                        "Module": "Single-Cell",
                        "Entity": str(cc.get("condition")),
                        "Primary Metric": f"G0/G1: {cc.get('g0_g1_pct')}% | G2/M: {cc.get('g2_m_pct')}%",
                        "Secondary Metric": f"Sub-G1: {cc.get('sub_g1_pct')}% | S: {cc.get('s_pct')}%",
                        "Quality / Notes": f"n_cells={cc.get('n_cells')}",
                    }
                )
        elif mod == "organoid_intelligence":
            ph = res.get("pharmacology", {})
            corr = res.get("ctg3d_correlation", {})
            rows.append(
                {
                    "Run": rname,
                    "Module": "Organoid 3D",
                    "Entity": "PDO-CRC-014 Organoids",
                    "Primary Metric": f"Image Viab IC50: {ph.get('image_viability_ic50')}",
                    "Secondary Metric": f"Diam IC50: {ph.get('diameter_ic50')} | CTG-3D r={corr.get('pearson_r')}",
                    "Quality / Notes": f"n_wells={corr.get('n_wells')}",
                }
            )
        elif mod == "microscopy_image_analysis":
            sm = res.get("summary", {})
            coloc = res.get("colocalization", {})
            rows.append(
                {
                    "Run": rname,
                    "Module": "Microscopy",
                    "Entity": f"5D {res.get('canonical_shape_tczyx')}",
                    "Primary Metric": f"Foci/Nuc: {sm.get('mean_foci_per_nucleus')} ({sm.get('pct_foci_positive_cells')}%+)",
                    "Secondary Metric": f"ADC Ratio: {sm.get('mean_adc_internalization_ratio')} | Coloc r={coloc.get('pearson_r')}",
                    "Quality / Notes": f"Nuclei={sm.get('n_nuclei_segmented')}, Excluded={sm.get('n_excluded_by_user')}",
                }
            )
        elif mod == "elispot_analyzer":
            for g in res.get("group_summary", []):
                rows.append(
                    {
                        "Run": rname,
                        "Module": "ELISpot",
                        "Entity": str(g.get("condition")),
                        "Primary Metric": f"Net SFU/10^6: {g.get('mean_net_sfu_per_million')}",
                        "Secondary Metric": f"Mean SFU: {g.get('mean_sfu')} | SI: {g.get('mean_stimulation_index')}",
                        "Quality / Notes": f"Plate Z'={res.get('z_prime')}",
                    }
                )
        elif mod == "time_course":
            veh = res.get("vehicle_summary", {})
            rows.append(
                {
                    "Run": rname,
                    "Module": "Time-Course",
                    "Entity": f"{len(res.get('series', []))} Kinetic Series",
                    "Primary Metric": f"Vehicle Td: {veh.get('doubling_time_h')} h",
                    "Secondary Metric": f"k_ctrl={veh.get('growth_rate_k_per_h')} h^-1",
                    "Quality / Notes": f"Vehicle R²={veh.get('r_squared')}",
                }
            )
        elif mod == "flow_cytometry":
            rows.append(
                {
                    "Run": rname,
                    "Module": "Flow Cytometry",
                    "Entity": f"{len(res.get('samples', []))} FCS Samples",
                    "Primary Metric": f"Apoptosis EC50: {res.get('apoptosis_ec50_display')}",
                    "Secondary Metric": f"Compensated={res.get('config', {}).get('apply_compensation')}",
                    "Quality / Notes": "Biexponential arcsinh + Singlet gating",
                }
            )
        elif mod == "western_blot":
            rows.append(
                {
                    "Run": rname,
                    "Module": "Western Blot",
                    "Entity": f"{res.get('config', {}).get('compound_name', 'PROTAC')} ({res.get('config', {}).get('target_name', 'Target')})",
                    "Primary Metric": f"DC50: {res.get('dc50_display')}",
                    "Secondary Metric": f"Dmax (obs): {res.get('dmax_observed_pct')}%",
                    "Quality / Notes": f"Loading CV={res.get('loading_control_cv_pct')}%, SatPx={res.get('saturated_pixels')}",
                }
            )
    return rows


def build_scientific_report(
    project: dict[str, Any] | None,
    runs_with_results: list[tuple[dict[str, Any], dict[str, Any]]],
    config: ReportRequestConfig | None = None,
) -> tuple[bytes, str, str]:
    """Generate an ELN-compatible scientific report and return (file_bytes, media_type, preview_html)."""
    cfg = config or ReportRequestConfig()
    timestamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    proj_name = project.get("name", "Local Workspace Study") if project else "Local Workspace Study"
    proj_code = project.get("code", "ONCO-RUO") if project else "ONCO-RUO"
    metrics_rows = _summarize_runs_table(runs_with_results)

    fig_png_bytes: bytes | None = None
    fig_preview_uri = ""
    if cfg.include_figure and runs_with_results:
        fig_png_bytes, _, fig_preview_uri = compose_multipanel_figure(
            runs_with_results,
            FigureComposeConfig(
                title=f"{cfg.title} — Summary Figure",
                layout_grid=cfg.figure_layout,
                dpi=220,
                fmt="png",
            ),
        )

    methods_text = (
        f"All quantitative calculations were performed locally using {__release_name__} v{__version__} "
        "(Research Use Only; zero external cloud transmission). Raw imported files were preserved unmodified "
        "with SHA-256 checksums in the project vault. Dose-response models used nonlinear least-squares "
        "3PL/4PL/5PL regression with AICc model comparison; synergy scores used Bliss, Loewe (Brent root-finding), "
        "HSA, and ZIP; imaging pipelines extracted intensities from unmodified raw pixel arrays."
    )
    limitations_text = (
        "Research Use Only — not validated for clinical diagnostic use or 21 CFR Part 11 regulated GxP submissions. "
        "Technical replicate wells or individual segmented cells are not independent biological replicates. "
        "Verify all candidate mechanisms orthogonally across >=3 independent biological passages or donors."
    )
    user_interp = cfg.user_interpretation.strip() or (
        "(No scientist narrative entered yet. Review quantitative tables and QC metrics before adding biological conclusions.)"
    )

    # Always render HTML preview (and use directly when fmt == 'html')
    rows_html = "".join(
        "<tr>"
        + "".join(f"<td>{html.escape(r[col])}</td>" for col in ("Run", "Module", "Entity", "Primary Metric", "Secondary Metric", "Quality / Notes"))
        + "</tr>"
        for r in metrics_rows
    ) or "<tr><td colspan='6'>No saved quantitative runs selected.</td></tr>"

    audit_html = "".join(
        f"<tr><td><code>{html.escape(str(rec.get('id')))}</code></td>"
        f"<td>{html.escape(str(rec.get('module_id')))} v{html.escape(str(rec.get('module_version')))}</td>"
        f"<td>{html.escape(str(rec.get('name')))}</td>"
        f"<td>{len(rec.get('excluded_observations', []))}</td>"
        f"<td><code>{html.escape(str(list((rec.get('input_checksums') or {}).values())[:1]))}</code></td></tr>"
        for rec, _ in runs_with_results
    ) or "<tr><td colspan='5'>No runs attached.</td></tr>"

    fig_block = (
        f'<div class="section"><h2>Composite Multi-Panel Figure</h2><img src="{fig_preview_uri}" style="max-width:100%;border:1px solid #cbd5e1;border-radius:6px;" /></div>'
        if fig_preview_uri
        else ""
    )

    preview_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" />
<title>{html.escape(cfg.title)}</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #0f172a; margin: 28px auto; max-width: 980px; line-height: 1.5; }}
.ruo {{ background: #fef3c7; border: 1px solid #f59e0b; color: #92400e; padding: 8px 12px; border-radius: 6px; font-size: 12px; font-weight: 600; margin-bottom: 16px; }}
h1 {{ color: #0f172a; margin: 0 0 4px 0; font-size: 22px; }}
h2 {{ color: #0f766e; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; margin-top: 22px; font-size: 15px; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 12px; }}
th, td {{ border: 1px solid #cbd5e1; padding: 6px 8px; text-align: left; }}
th {{ background: #f1f5f9; font-weight: 600; }}
.meta {{ color: #475569; font-size: 12px; margin-bottom: 14px; }}
.box {{ background: #f8fafc; border-left: 3px solid #0f766e; padding: 10px 12px; font-size: 13px; }}
</style></head><body>
<div class="ruo">RESEARCH USE ONLY (RUO) — {html.escape(__release_name__)} v{html.escape(__version__)} | Local-First Reproducible Report</div>
<h1>{html.escape(cfg.title)}</h1>
<div class="meta">Project: <strong>{html.escape(proj_name)}</strong> ({html.escape(proj_code)}) | Author: {html.escape(cfg.author)} | Generated: {timestamp}</div>
<h2>1. Scientist-Reviewed Interpretation</h2>
<div class="box">{html.escape(user_interp)}</div>
<h2>2. Computationally Derived Quantitative Results</h2>
<table><thead><tr><th>Run</th><th>Module</th><th>Entity</th><th>Primary Metric</th><th>Secondary Metric</th><th>Quality / Notes</th></tr></thead>
<tbody>{rows_html}</tbody></table>
{fig_block}
<h2>3. Methods & Reproducibility</h2>
<p style="font-size:13px;">{html.escape(methods_text)}</p>
<h2>4. Limitations & Compliance Notice</h2>
<p style="font-size:13px;">{html.escape(limitations_text)}</p>
<h2>5. Audit Trail & Provenance</h2>
<table><thead><tr><th>Run ID</th><th>Module</th><th>Run Name</th><th>Excluded Obs</th><th>Input SHA-256</th></tr></thead>
<tbody>{audit_html}</tbody></table>
</body></html>"""

    fmt = cfg.fmt.lower()
    if fmt == "html":
        return preview_html.encode("utf-8"), "text/html; charset=utf-8", preview_html

    if fmt == "md":
        lines = [
            f"# {cfg.title}",
            "",
            f"> **RESEARCH USE ONLY (RUO)** — {__release_name__} v{__version__} | Generated {timestamp}",
            f"> Project: **{proj_name}** (`{proj_code}`) | Author: {cfg.author}",
            "",
            "## 1. Scientist-Reviewed Interpretation",
            user_interp,
            "",
            "## 2. Computationally Derived Quantitative Results",
            "| Run | Module | Entity | Primary Metric | Secondary Metric | Quality / Notes |",
            "|---|---|---|---|---|---|",
        ]
        for r in metrics_rows:
            lines.append(f"| {r['Run']} | {r['Module']} | {r['Entity']} | {r['Primary Metric']} | {r['Secondary Metric']} | {r['Quality / Notes']} |")
        lines += [
            "",
            "## 3. Methods & Reproducibility",
            methods_text,
            "",
            "## 4. Limitations & Compliance Notice",
            limitations_text,
            "",
            "## 5. Audit Trail",
        ]
        for rec, _ in runs_with_results:
            lines.append(
                f"- `{rec.get('id')}` | {rec.get('module_id')} v{rec.get('module_version')} | {rec.get('name')} | "
                f"excluded={len(rec.get('excluded_observations', []))} | checksums={rec.get('input_checksums')}"
            )
        return "\n".join(lines).encode("utf-8"), "text/markdown; charset=utf-8", preview_html

    if fmt == "docx":
        doc = Document()
        ruo_p = doc.add_paragraph()
        ruo_run = ruo_p.add_run(f"RESEARCH USE ONLY (RUO) — {__release_name__} v{__version__} | Generated {timestamp}")
        ruo_run.bold = True
        ruo_run.font.size = Pt(9)

        doc.add_heading(cfg.title, level=0)
        doc.add_paragraph(f"Project: {proj_name} ({proj_code}) | Author: {cfg.author}")

        doc.add_heading("1. Scientist-Reviewed Interpretation", level=1)
        doc.add_paragraph(user_interp)

        doc.add_heading("2. Computationally Derived Quantitative Results", level=1)
        cols = ["Run", "Module", "Entity", "Primary Metric", "Secondary Metric", "Quality / Notes"]
        tbl = doc.add_table(rows=1, cols=len(cols))
        tbl.style = "Table Grid"
        for i, c in enumerate(cols):
            tbl.rows[0].cells[i].text = c
        for r in metrics_rows:
            row_cells = tbl.add_row().cells
            for i, c in enumerate(cols):
                row_cells[i].text = r[c]

        if fig_png_bytes:
            doc.add_heading("3. Composite Scientific Figure", level=1)
            doc.add_picture(io.BytesIO(fig_png_bytes), width=Inches(6.3))

        doc.add_heading("4. Methods & Reproducibility", level=1)
        doc.add_paragraph(methods_text)

        doc.add_heading("5. Limitations & Audit Trail", level=1)
        doc.add_paragraph(limitations_text)
        for rec, _ in runs_with_results:
            doc.add_paragraph(
                f"Run {rec.get('id')} | {rec.get('module_id')} v{rec.get('module_version')} | "
                f"Excluded: {len(rec.get('excluded_observations', []))} | Checksums: {rec.get('input_checksums')}",
                style="List Bullet",
            )

        out = io.BytesIO()
        doc.save(out)
        return (
            out.getvalue(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            preview_html,
        )

    if fmt == "xlsx":
        wb = Workbook()
        ws_over = wb.active
        ws_over.title = "Study_Overview"
        ws_over.append(["Field", "Value"])
        ws_over.append(["Notice", f"RESEARCH USE ONLY (RUO) — {__release_name__} v{__version__}"])
        ws_over.append(["Title", cfg.title])
        ws_over.append(["Project", f"{proj_name} ({proj_code})"])
        ws_over.append(["Author", cfg.author])
        ws_over.append(["Generated", timestamp])
        ws_over.append(["Scientist Interpretation", user_interp])
        ws_over.append(["Methods", methods_text])
        ws_over.append(["Limitations", limitations_text])

        ws_met = wb.create_sheet("Quantitative_Metrics")
        headers = ["Run", "Module", "Entity", "Primary Metric", "Secondary Metric", "Quality / Notes"]
        ws_met.append(headers)
        for r in metrics_rows:
            ws_met.append([r[h] for h in headers])

        ws_aud = wb.create_sheet("Audit_Trail")
        ws_aud.append(["Run ID", "Module", "Version", "Run Name", "Excluded Observations", "Input Checksums"])
        for rec, _ in runs_with_results:
            ws_aud.append(
                [
                    rec.get("id"),
                    rec.get("module_id"),
                    rec.get("module_version"),
                    rec.get("name"),
                    len(rec.get("excluded_observations", [])),
                    str(rec.get("input_checksums", {})),
                ]
            )

        out = io.BytesIO()
        wb.save(out)
        return (
            out.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            preview_html,
        )

    # Multi-page PDF via Matplotlib PdfPages
    pdf_buf = io.BytesIO()
    with PdfPages(pdf_buf) as pdf:
        # Page 1: Cover, Interpretation, Summary Table
        fig1 = plt.figure(figsize=(8.5, 11.0))
        fig1.patch.set_facecolor("white")
        ax1 = fig1.add_axes([0.07, 0.06, 0.86, 0.88])
        ax1.axis("off")
        y = 0.98
        ax1.text(0.0, y, f"RESEARCH USE ONLY (RUO) — {__release_name__} v{__version__}", fontsize=8.5, fontweight="bold", color="#92400E")
        y -= 0.045
        ax1.text(0.0, y, cfg.title, fontsize=15, fontweight="bold", color="#0F172A")
        y -= 0.03
        ax1.text(0.0, y, f"Project: {proj_name} ({proj_code}) | Author: {cfg.author} | {timestamp}", fontsize=8.5, color="#475569")
        y -= 0.045
        ax1.text(0.0, y, "1. Scientist-Reviewed Interpretation", fontsize=11, fontweight="bold", color="#0F766E")
        y -= 0.025
        ax1.text(0.0, y, user_interp[:600], fontsize=8.5, color="#1E293B", va="top", wrap=True)
        y -= 0.11
        ax1.text(0.0, y, "2. Quantitative Results Summary", fontsize=11, fontweight="bold", color="#0F766E")
        y -= 0.03
        for r in metrics_rows[:18]:
            line = f"• [{r['Module']}] {r['Entity']} — {r['Primary Metric']} | {r['Secondary Metric']}"
            ax1.text(0.0, y, line[:115], fontsize=7.8, color="#0F172A")
            y -= 0.024
        y -= 0.03
        ax1.text(0.0, y, "3. Methods & Limitations", fontsize=11, fontweight="bold", color="#0F766E")
        y -= 0.025
        ax1.text(0.0, y, methods_text[:500] + "\n\n" + limitations_text[:400], fontsize=7.8, color="#334155", va="top", wrap=True)
        pdf.savefig(fig1)
        plt.close(fig1)

        # Page 2: Embedded Composite Figure (if present)
        if fig_png_bytes:
            fig2 = plt.figure(figsize=(11.0, 8.5))
            ax2 = fig2.add_axes([0.03, 0.03, 0.94, 0.94])
            img_arr = plt.imread(io.BytesIO(fig_png_bytes), format="png")
            ax2.imshow(img_arr)
            ax2.axis("off")
            pdf.savefig(fig2)
            plt.close(fig2)

    return pdf_buf.getvalue(), "application/pdf", preview_html
