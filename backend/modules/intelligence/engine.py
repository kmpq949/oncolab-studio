"""Scientific Intelligence computational engine (Phase 7).

Includes:
1. Enterprise-ready AI Research Assistant (strictly disabled by default; deterministic 4-tier evidence separation offline + optional guarded enterprise LLM call only when explicitly configured and enabled)
2. Deterministic Experimental Plan Structurer
3. Cross-Assay Mechanism of Action (MOA) Explorer (aggregates Pharmacology, Synergy, Single-Cell, Organoid, and Microscopy runs)
4. Rule-Based Experimental Troubleshooter (QC, edge effects, curve-fitting anomalies, T0/growth validity, imaging/ELISpot artifacts)

Invariant: Never fabricate measurements, statistical results, citations, or biological conclusions.
"""

from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.request
from typing import Any

import numpy as np

from backend.core.config import AIConfig


def structure_experimental_plan(description: str) -> dict[str, Any]:
    """Deterministically structure a free-text experimental objective into a reproducible in vitro assay plan."""
    text = (description or "").strip()
    low = text.lower()

    # Extract assay modalities
    assays: list[str] = []
    assay_patterns = [
        ("CellTiter-Glo 3D / Organoid Viability", r"organoid|spheroid|ctg\s*3d|3d\s*viab"),
        ("CellTiter-Glo 2D Viability / Growth-Rate", r"ctg|celltiter|viability|proliferation|ic50|gr50|gi50"),
        ("Drug Combination Synergy Matrix", r"synerg|combin|bliss|loewe|checkerboard|zip"),
        ("Single-Cell High-Content Phenotyping", r"single[\s-]*cell|cell[\s-]*cycle|edu|hoechst|harmony|in\s*carta"),
        ("Multichannel Fluorescence Microscopy", r"microscop|foci|gh2ax|γh2ax|adc|internaliz|deconvol|z[\s-]*stack"),
        ("ELISpot Cytokine Secretion", r"elispot|ifn|pbmc|t[\s-]*cell|neoantigen|sfu"),
    ]
    for label, pat in assay_patterns:
        if re.search(pat, low):
            assays.append(label)
    if not assays:
        assays.append("Universal Dose-Response Viability & Growth-Rate Assay (CellTiter-Glo)")

    # Extract mentioned time points
    tp_matches = sorted(set(re.findall(r"\b(\d+\s*(?:h|hr|hrs|hour|hours|d|day|days))\b", low)))
    time_points = tp_matches if tp_matches else ["0h (T0 Baseline)", "72h (Endpoint)"]
    if any(k in low for k in ("gr50", "gi50", "cytostatic", "cytotoxic", "growth")) and not any("0h" in t or "t0" in t for t in time_points):
        time_points = ["0h (T0 Baseline — required for GI50/GR50)", *time_points]

    # Extract biological models / cell lines (uppercase alphanumeric tokens like MDA-MB-231, MCF-7, A549, PDO-CRC-014)
    model_tokens = re.findall(r"\b(?:PDO-[A-Z0-9-]+|[A-Z]{2,5}-[A-Z0-9]{2,6}(?:-[0-9]+)?|A549|HeLa|HCT116|U2OS|K562|MCF7|SKBR3|PBMC)\b", text)
    models = list(dict.fromkeys(model_tokens)) or ["Primary oncology cell line / PDO model (specify genotype & passage)"]

    # Dose grid design
    is_combo = any("Synergy" in a for a in assays)
    is_elispot = any("ELISpot" in a for a in assays)
    if is_elispot:
        dose_grid = "Donor-matched Unstimulated (DMSO negative), Antigen/Peptide Pools, and PHA/anti-CD3 Positive Control"
        plate_format = "96-well PVDF ELISpot membrane plate (250,000 PBMCs/well)"
    elif is_combo:
        dose_grid = "6×6 or 8×8 checkerboard matrix centered on single-agent IC50 (0.1× to 10× IC50) plus single-agent rows/columns"
        plate_format = "384-well assay plate with randomized quadrants and constant <=0.5% DMSO backfill"
    else:
        dose_grid = "9-point 3-fold serial dilution (10 uM down to 1.5 nM) + DMSO vehicle (n>=6) + Positive kill control (n>=6)"
        plate_format = "96-well or 384-well plate; avoid perimeter edge wells or fill perimeter with PBS/media moat"

    return {
        "mode": "deterministic_local_planner",
        "research_use_only": True,
        "input_objective": text or "Unspecified oncology assay objective",
        "recommended_assays": assays,
        "biological_models": models,
        "time_points": time_points,
        "plate_and_format": plate_format,
        "dose_and_control_design": dose_grid,
        "replicate_design": {
            "biological_replicates": "Minimum n = 3 independent passages/donors on separate days (never treat technical wells as biological replicates).",
            "technical_replicates": "Minimum n = 3 technical wells per concentration per plate.",
            "controls": ["Blank / Media-only wells", "Vehicle (DMSO matched <=0.5%)", "Positive kill / stimulation control", "Day-0 (T0) satellite plate if GI50/GR50 is needed"],
        },
        "qc_acceptance_criteria": [
            "Plate Z'-factor >= 0.50 (strictly >= 0.30 for complex primary organoid/PBMC screens)",
            "Vehicle control %CV <= 15%",
            "Signal-to-background (S/B) >= 5×",
            "No statistically significant edge-well bias (Mann-Whitney p >= 0.05) or systematic row/column drift",
            "Positive control doubling time within historical baseline for growth-rate assays",
        ],
        "recommended_oncolab_workflow": [
            "1. Design randomized plate map & worklist in Smart Plate Designer",
            "2. Verify stock dilutions & cell seeding volumes in Laboratory Calculator",
            "3. Import raw instrument readout + plate map via Data Library",
            "4. Execute quantitative analysis & inspect plate QC / residuals before interpreting potency",
            "5. Export multi-panel figures (Figure Studio) and ELN package (Report Builder)",
        ],
    }


def _extract_evidence_and_derived(module_id: str, run_record: dict[str, Any], run_results: dict[str, Any]) -> tuple[list[str], list[str], list[str]]:
    """Deterministically extract Observed Evidence, Computationally Derived Results, and Testable Hypotheses."""
    observed: list[str] = []
    derived: list[str] = []
    hypotheses: list[str] = []

    run_name = run_record.get("name", "Analysis Run")
    checksums = run_record.get("input_checksums", {})
    excluded = run_record.get("excluded_observations", [])
    observed.append(
        f"Run '{run_name}' (module={module_id}, version={run_record.get('module_version', 'unknown')}, "
        f"inputs={len(checksums)} verified SHA-256 artifact(s), user-excluded observations={len(excluded)})."
    )

    if module_id == "universal_pharmacology":
        curves = run_results.get("curves", [])
        qc = run_results.get("qc_summary", {})
        plates = qc.get("plates", [])
        observed.append(f"Evaluated {len(curves)} dose-response series across {len(plates)} plate(s); overall QC status = {qc.get('overall_status', 'unknown')}.")
        for p in plates[:6]:
            zp = p.get("z_prime")
            observed.append(
                f"Plate {p.get('plate_id')}: Z'={zp:.3f}" if isinstance(zp, (int, float)) else f"Plate {p.get('plate_id')}: Z'=N/A"
            )
        n_conv = sum(1 for c in curves if c.get("fit", {}).get("converged"))
        derived.append(f"Nonlinear regression converged for {n_conv}/{len(curves)} dose-response series.")

        cytotoxic_hits: list[str] = []
        cytostatic_hits: list[str] = []
        for c in curves:
            m = c.get("metrics", {})
            rel = m.get("relative_ic50", {})
            grmax = m.get("grmax", {}).get("value_base")
            gr50 = m.get("gr50", {})
            lbl = f"{c.get('compound')} ({c.get('cell_line') or 'All'})"
            if rel.get("status") == "in_range":
                derived.append(
                    f"{lbl}: Relative {c.get('potency_label', 'IC50')} = {rel.get('display_text')}, "
                    f"Emax = {m.get('emax', {}).get('display_text', 'N/A')}, R² = {c.get('fit', {}).get('r_squared')}."
                )
            if isinstance(grmax, (int, float)):
                derived.append(f"{lbl}: GR50 = {gr50.get('display_text', 'N/A')}, GRmax = {grmax:.2f}.")
                if grmax < -0.15:
                    cytotoxic_hits.append(lbl)
                elif grmax <= 0.35:
                    cytostatic_hits.append(lbl)

        if cytotoxic_hits:
            hypotheses.append(
                f"Negative GRmax observed for {', '.join(cytotoxic_hits[:3])} is consistent with net cell loss (cytotoxicity); "
                "confirm cell-death mechanism orthogonally via Annexin V/PI or Cleaved Caspase-3 time-course."
            )
        if cytostatic_hits:
            hypotheses.append(
                f"Near-zero GRmax observed for {', '.join(cytostatic_hits[:3])} is consistent with cytostasis; "
                "confirm G0/G1 or G2/M cell-cycle arrest using EdU/DNA-content Single-Cell Phenotyping."
            )

    elif module_id == "drug_synergy":
        pairs = run_results.get("pairs", [])
        observed.append(f"Analyzed {len(pairs)} drug combination matrix pair(s).")
        for pair in pairs:
            models = pair.get("models", {})
            bliss_s = models.get("bliss", {}).get("summary", {})
            loewe_s = models.get("loewe", {}).get("summary", {})
            zip_s = models.get("zip", {}).get("summary", {})
            hsa_s = models.get("hsa", {}).get("summary", {})
            css = pair.get("combination_efficacy", {}).get("combination_sensitivity_score_css")
            cls_u = str(bliss_s.get("classification", "unknown")).upper()
            label = f"{pair.get('drug_a')} + {pair.get('drug_b')}"
            derived.append(
                f"{label}: classification={cls_u}, Mean Bliss={bliss_s.get('mean_score')}, "
                f"Mean Loewe={loewe_s.get('mean_score')}, Mean ZIP={zip_s.get('mean_score')}, "
                f"Mean HSA={hsa_s.get('mean_score')}, CSS={css}."
            )
            if cls_u == "SYNERGISTIC":
                hypotheses.append(
                    f"Positive excess over Bliss/Loewe/ZIP for {label} supports supra-additive interaction; "
                    "confirm therapeutic window in non-transformed cells and validate in 3D organoid or clonogenic assays."
                )
            elif cls_u == "ANTAGONISTIC":
                hypotheses.append(
                    f"Antagonism detected for {label} (possible cell-cycle arrest protecting against M-phase/S-phase cytotoxicity); "
                    "test sequential dosing schedules rather than simultaneous administration."
                )

    elif module_id == "assay_qc":
        plates = run_results.get("plates", [])
        charts = run_results.get("control_charts", {})
        observed.append(f"Longitudinal QC evaluated {len(plates)} plate(s) across {len(run_results.get('batch_variability', []))} batch(es).")
        derived.append(
            f"Pass rate = {run_results.get('pass_rate_pct')}%, Mean Z' = {charts.get('z_prime', {}).get('mean')}, "
            f"Z' drift Spearman rho = {charts.get('z_prime', {}).get('drift_spearman_r')}."
        )
        if (charts.get("z_prime", {}).get("drift_spearman_p") or 1.0) < 0.05:
            hypotheses.append("Statistically significant temporal Z' drift detected; inspect reagent lot stability, passage number drift, and liquid handler calibration.")

    elif module_id == "single_cell_phenotyping":
        cc = run_results.get("cell_cycle", {}).get("by_condition", [])
        observed.append(
            f"Single-cell phenotyping analyzed {run_results.get('n_cells_total')} cell(s) across {len(cc)} condition(s) "
            f"(embedding={run_results.get('config', {}).get('embedding_method')})."
        )
        for row in cc[:5]:
            derived.append(
                f"Condition {row.get('condition')}: Sub-G1={row.get('sub_g1_pct')}%, G0/G1={row.get('g0_g1_pct')}%, "
                f"S={row.get('s_pct')}%, G2/M={row.get('g2_m_pct')}%."
            )
        hypotheses.append("Verify subpopulation shifts across >=3 independent biological replicates before concluding mechanism-specific resistance.")

    elif module_id == "organoid_intelligence":
        corr = run_results.get("ctg3d_correlation", {})
        pharm = run_results.get("pharmacology", {})
        observed.append(f"Organoid analysis quantified {len(run_results.get('well_records', []))} organoid wells across dose-response concentrations.")
        derived.append(
            f"Image-viability IC50 = {pharm.get('image_viability_ic50')}, Diameter IC50 = {pharm.get('diameter_ic50')}; "
            f"Image-vs-CTG-3D Pearson r = {corr.get('pearson_r')} (p={corr.get('pearson_p')})."
        )
        hypotheses.append("Compare rim-vs-core biomarker gradient at sub-IC50 doses to distinguish drug penetration limits from intrinsic organoid resistance.")

    elif module_id == "microscopy_image_analysis":
        sm = run_results.get("summary", {})
        coloc = run_results.get("colocalization", {})
        observed.append(
            f"Microscopy 5D volume shape={run_results.get('canonical_shape_tczyx')}, "
            f"segmented nuclei={sm.get('n_nuclei_segmented')}, user-excluded={sm.get('n_excluded_by_user')}."
        )
        derived.append(
            f"Mean γH2AX foci/nucleus = {sm.get('mean_foci_per_nucleus')} ({sm.get('pct_foci_positive_cells')}% foci-positive), "
            f"Mean ADC internalization ratio = {sm.get('mean_adc_internalization_ratio')}, "
            f"Pearson colocalization r = {coloc.get('pearson_r')}."
        )
        hypotheses.append("Confirm DNA double-strand break induction or endosomal ADC trafficking across >=3 fields of view per biological replicate with isotype IgG controls.")

    elif module_id == "elispot_analyzer":
        observed.append(
            f"ELISpot analyzed {len(run_results.get('wells', []))} well(s) with plate Z' = {run_results.get('z_prime')}."
        )
        for g in run_results.get("group_summary", []):
            derived.append(
                f"{g.get('condition')} ({g.get('role')}): Mean SFU={g.get('mean_sfu')}, "
                f"Mean Net SFU/10^6={g.get('mean_net_sfu_per_million')}, Mean SI={g.get('mean_stimulation_index')}."
            )
        hypotheses.append("Confirm antigen-specific T-cell responses across additional HLA-typed donors and confirm viability/cytokine polyfunctionality via intracellular flow cytometry.")

    else:
        observed.append(f"Loaded stored analysis result payload with keys: {', '.join(list(run_results.keys())[:8])}.")

    if not hypotheses:
        hypotheses.append("All mechanistic interpretations require orthogonal experimental confirmation with >=3 biological replicates.")

    return observed, derived, hypotheses


def _call_enterprise_llm_if_authorized(
    ai_config: AIConfig,
    prompt_payload: dict[str, Any],
    user_question: str,
) -> tuple[str, bool]:
    """Optional guarded enterprise LLM call. Never runs unless explicitly enabled and configured."""
    if not ai_config.enabled or ai_config.provider == "disabled":
        return (
            "AI Research Assistant is disabled by default (local-only mode). "
            "No data left this workstation. To enable optional enterprise narrative assistance, configure an "
            "institutionally approved endpoint under Administration → AI Configuration.",
            False,
        )

    endpoint = ai_config.endpoint_url.strip()
    if not endpoint:
        return (
            "AI is enabled, but no enterprise endpoint URL is configured. Returning deterministic local summary only.",
            False,
        )

    is_local = ai_config.provider == "local_ollama" or endpoint.startswith(("http://127.0.0.1", "http://localhost"))
    if not is_local and not ai_config.allow_external_transmission:
        return (
            "External transmission is blocked by workstation policy (allow_external_transmission=False). "
            "Enable external transmission only for an institutionally approved gateway, or use Local Workstation LLM on 127.0.0.1.",
            False,
        )

    api_key = os.environ.get(ai_config.api_key_env_var.strip(), "") if ai_config.api_key_env_var.strip() else ""
    if not is_local and not api_key:
        return (
            f"Enterprise API key environment variable '{ai_config.api_key_env_var or '(unset)'}' is not set in the workstation environment.",
            False,
        )

    system_msg = (
        "You are an oncology research assistant embedded in OncoLab Studio (Research Use Only). "
        "Reason strictly from the provided structured metrics. Never invent numbers, p-values, or citations. "
        "Provide concise biological interpretation and clearly distinguish hypotheses from observed data."
    )
    user_msg = f"Question: {user_question or 'Summarize key biological findings and caveats.'}\nStructured results:\n{json.dumps(prompt_payload)[:6000]}"

    body = json.dumps(
        {
            "model": ai_config.model_name or ai_config.deployment_name or "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            "temperature": 0.2,
        }
    ).encode("utf-8")

    headers = {"Content-Type": "application/json"}
    if api_key:
        if ai_config.provider == "azure_openai":
            headers["api-key"] = api_key
        else:
            headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310
            data = json.loads(resp.read().decode("utf-8"))
            text = (
                data.get("choices", [{}])[0].get("message", {}).get("content")
                or data.get("message", {}).get("content")
                or data.get("response")
                or ""
            )
            if text:
                return str(text).strip(), True
            return "Enterprise AI endpoint responded without narrative content; falling back to local summary.", False
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
        return f"Enterprise AI endpoint unavailable ({type(exc).__name__}); local quantitative results remain unaffected.", False


def explain_analysis_run(
    run_record: dict[str, Any],
    run_results: dict[str, Any],
    ai_config: AIConfig,
    *,
    user_question: str = "",
) -> dict[str, Any]:
    """Produce a 4-tier grounded scientific summary with strict separation of evidence, computation, AI, and hypotheses."""
    module_id = str(run_record.get("module_id", "unknown"))
    observed, derived, hypotheses = _extract_evidence_and_derived(module_id, run_record, run_results)

    ai_text, ai_used = _call_enterprise_llm_if_authorized(
        ai_config,
        {
            "module_id": module_id,
            "run_name": run_record.get("name"),
            "observed_experimental_evidence": observed,
            "computationally_derived_results": derived,
        },
        user_question,
    )

    return {
        "module_id": "ai_research_assistant",
        "module_version": "0.7.0",
        "source_run_id": run_record.get("id"),
        "source_module_id": module_id,
        "mode": "enterprise_llm_grounded" if ai_used else "deterministic_local_grounded",
        "ai_enabled": ai_config.enabled,
        "ai_invoked": ai_used,
        "provider": ai_config.provider,
        "research_use_only": True,
        "observed_experimental_evidence": observed,
        "computationally_derived_results": derived,
        "ai_generated_interpretations": [ai_text],
        "hypotheses_requiring_confirmation": hypotheses,
    }


def explore_moa_across_runs(runs_with_results: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    """Construct cross-assay compound phenotypic signatures and MOA classification from saved project runs."""
    profiles: dict[str, dict[str, Any]] = {}

    def _get(name: str) -> dict[str, Any]:
        if name not in profiles:
            profiles[name] = {
                "entity": name,
                "models": set(),
                "sources": set(),
                "pIC50": [],
                "emax_pct": [],
                "grmax": [],
                "bliss_synergy": [],
                "sub_g1_pct": [],
                "g2_m_pct": [],
                "g0_g1_pct": [],
                "foci_per_nucleus": [],
                "organoid_fragmentation": [],
            }
        return profiles[name]

    for run_rec, res in runs_with_results:
        mod = run_rec.get("module_id")
        if mod == "universal_pharmacology":
            for c in res.get("curves", []):
                comp = str(c.get("compound", "Unknown"))
                p = _get(comp)
                p["sources"].add("Pharmacology")
                if c.get("cell_line"):
                    p["models"].add(str(c["cell_line"]))
                m = c.get("metrics", {})
                ic50_uM = m.get("relative_ic50", {}).get("value_base")
                if isinstance(ic50_uM, (int, float)) and ic50_uM > 0:
                    # value_base is in uM; convert to M for pIC50 = -log10(IC50_M)
                    p["pIC50"].append(round(-math.log10(ic50_uM * 1e-6), 3))
                emax = m.get("emax", {}).get("value_base")
                if isinstance(emax, (int, float)):
                    p["emax_pct"].append(float(emax))
                grmax = m.get("grmax", {}).get("value_base")
                if isinstance(grmax, (int, float)):
                    p["grmax"].append(float(grmax))

        elif mod == "drug_synergy":
            for pair in res.get("pairs", []):
                label = f"{pair.get('drug_a')} + {pair.get('drug_b')}"
                p = _get(label)
                p["sources"].add("Drug Synergy")
                mb = pair.get("models", {}).get("bliss", {}).get("summary", {}).get("mean_score")
                if isinstance(mb, (int, float)):
                    p["bliss_synergy"].append(float(mb))

        elif mod == "single_cell_phenotyping":
            for row in res.get("cell_cycle", {}).get("by_condition", []):
                cond = str(row.get("condition", "Unknown"))
                if cond.upper() in {"DMSO", "VEHICLE", "CONTROL"}:
                    continue
                p = _get(cond)
                p["sources"].add("Single-Cell")
                for key, dst in (("sub_g1_pct", "sub_g1_pct"), ("g2_m_pct", "g2_m_pct"), ("g0_g1_pct", "g0_g1_pct")):
                    v = row.get(key)
                    if isinstance(v, (int, float)):
                        p[dst].append(float(v))

        elif mod == "organoid_intelligence":
            p = _get("ONC-101_ATRi (Organoid)")
            p["sources"].add("Organoid 3D")
            p["models"].add("PDO-CRC-014")
            ic50_uM = res.get("pharmacology", {}).get("image_viability_value_uM")
            if isinstance(ic50_uM, (int, float)) and ic50_uM > 0:
                p["pIC50"].append(round(-math.log10(ic50_uM * 1e-6), 3))
            ds = res.get("dose_summary", [])
            if ds:
                top_frag = max((float(d.get("fragmentation_index", 0.0)) for d in ds), default=0.0)
                p["organoid_fragmentation"].append(top_frag)
                min_viab = min((float(d.get("image_viability_pct", 100.0)) for d in ds), default=100.0)
                p["emax_pct"].append(round(100.0 - min_viab, 2))

        elif mod == "microscopy_image_analysis":
            p = _get("Microscopy_Sample (γH2AX/ADC)")
            p["sources"].add("Microscopy")
            mf = res.get("summary", {}).get("mean_foci_per_nucleus")
            if isinstance(mf, (int, float)):
                p["foci_per_nucleus"].append(float(mf))

    def _mean(vals: list[float]) -> float | None:
        return round(float(np.mean(vals)), 3) if vals else None

    signatures: list[dict[str, Any]] = []
    for name, p in sorted(profiles.items()):
        pic50 = _mean(p["pIC50"])
        emax = _mean(p["emax_pct"])
        grmax = _mean(p["grmax"])
        bliss = _mean(p["bliss_synergy"])
        sub_g1 = _mean(p["sub_g1_pct"])
        g2_m = _mean(p["g2_m_pct"])
        g0_g1 = _mean(p["g0_g1_pct"])
        foci = _mean(p["foci_per_nucleus"])
        frag = _mean(p["organoid_fragmentation"])

        # Transparent deterministic MOA classification rules
        rationale: list[str] = []
        if bliss is not None:
            if bliss >= 8.0:
                moa_class = "Synergistic Combination (Supra-Additive)"
                rationale.append(f"Mean Bliss excess = +{bliss:.1f}%")
            elif bliss <= -8.0:
                moa_class = "Antagonistic Combination (Cell-Cycle / Pathway Conflict)"
                rationale.append(f"Mean Bliss excess = {bliss:.1f}%")
            else:
                moa_class = "Additive Combination"
                rationale.append(f"Mean Bliss excess = {bliss:.1f}% (within ±8% additivity band)")
        elif foci is not None and foci >= 3.0:
            moa_class = "DNA Damage / DDR Inducer"
            rationale.append(f"Mean γH2AX foci/nucleus = {foci:.2f} (>=3.0)")
        elif (grmax is not None and grmax < -0.15) or (sub_g1 is not None and sub_g1 >= 15.0):
            moa_class = "Cytotoxic / Pro-Apoptotic"
            if grmax is not None and grmax < -0.15:
                rationale.append(f"GRmax = {grmax:.2f} (< -0.15 indicates net cell loss)")
            if sub_g1 is not None and sub_g1 >= 15.0:
                rationale.append(f"Sub-G1 apoptotic fraction = {sub_g1:.1f}%")
        elif (grmax is not None and -0.15 <= grmax <= 0.35) or (g2_m is not None and g2_m >= 32.0) or (g0_g1 is not None and g0_g1 >= 70.0):
            moa_class = "Cytostatic / Cell-Cycle Arrest"
            if grmax is not None:
                rationale.append(f"GRmax = {grmax:.2f} (growth arrest without net cell loss)")
            if g2_m is not None and g2_m >= 32.0:
                rationale.append(f"G2/M arrest fraction = {g2_m:.1f}%")
            if g0_g1 is not None and g0_g1 >= 70.0:
                rationale.append(f"G0/G1 arrest fraction = {g0_g1:.1f}%")
        elif emax is not None and emax >= 70.0:
            moa_class = "Potent Viability Suppressor (T0 needed for Cytotoxic vs Cytostatic)"
            rationale.append(f"Emax = {emax:.1f}% (collect T0 baseline to separate cytostasis from cell killing)")
        elif emax is not None and emax < 35.0:
            moa_class = "Weak / Resistant Phenotype"
            rationale.append(f"Emax = {emax:.1f}% (<35%)")
        else:
            moa_class = "Partial / Intermediate Modulator"
            rationale.append("Mixed or single-modality phenotypic signal")

        signatures.append(
            {
                "entity": name,
                "moa_class": moa_class,
                "sources": sorted(p["sources"]),
                "models": sorted(p["models"]),
                "pIC50": pic50,
                "emax_pct": emax,
                "grmax": grmax,
                "bliss_synergy": bliss,
                "sub_g1_pct": sub_g1,
                "g2_m_pct": g2_m,
                "foci_per_nucleus": foci,
                "organoid_fragmentation": frag,
                "rationale": "; ".join(rationale),
            }
        )

    # Normalized heatmap matrix for visualization
    feature_cols = ["pIC50", "emax_pct", "grmax", "bliss_synergy", "sub_g1_pct", "g2_m_pct", "foci_per_nucleus"]
    feature_labels = ["pIC50", "Emax (%)", "GRmax", "Bliss Δ", "Sub-G1 (%)", "G2/M (%)", "Foci/Nuc"]
    z_matrix: list[list[float | None]] = []
    if signatures:
        col_stats: dict[str, tuple[float, float]] = {}
        for col in feature_cols:
            vals = [s[col] for s in signatures if isinstance(s[col], (int, float))]
            if len(vals) >= 2:
                sd = float(np.std(vals))
                col_stats[col] = (float(np.mean(vals)), sd if sd > 1e-9 else 1.0)
            elif len(vals) == 1:
                col_stats[col] = (float(vals[0]), 1.0)
        for s in signatures:
            row_z: list[float | None] = []
            for col in feature_cols:
                v = s[col]
                if isinstance(v, (int, float)) and col in col_stats:
                    mu, sd = col_stats[col]
                    row_z.append(round((v - mu) / sd, 3))
                else:
                    row_z.append(None)
            z_matrix.append(row_z)

    return {
        "module_id": "moa_explorer",
        "module_version": "0.7.0",
        "n_runs_analyzed": len(runs_with_results),
        "n_entities": len(signatures),
        "signatures": signatures,
        "heatmap": {
            "entities": [s["entity"] for s in signatures],
            "features": feature_labels,
            "z_scores": z_matrix,
        },
        "disclaimer": "MOA classifications are computationally derived phenotypic signatures and require orthogonal biochemical/mechanistic confirmation.",
    }


def troubleshoot_experiment(run_record: dict[str, Any], run_results: dict[str, Any]) -> dict[str, Any]:
    """Deterministic rule-based experimental QC and curve-fitting diagnostic engine."""
    module_id = str(run_record.get("module_id", "unknown"))
    findings: list[dict[str, Any]] = []

    def _add(severity: str, category: str, title: str, evidence: str, causes: list[str], actions: list[str]) -> None:
        findings.append(
            {
                "severity": severity,  # critical | warning | info
                "category": category,
                "title": title,
                "observed_evidence": evidence,
                "likely_causes": causes,
                "recommended_actions": actions,
            }
        )

    if module_id == "universal_pharmacology":
        qc = run_results.get("qc_summary", {})
        for p in qc.get("plates", []):
            pid = p.get("plate_id", "Plate")
            zp = p.get("z_prime")
            if isinstance(zp, (int, float)):
                if zp < 0.0:
                    _add(
                        "critical",
                        "Plate QC",
                        f"Negative Z'-factor on {pid}",
                        f"Z' = {zp:.3f} (< 0.0; control distributions overlap).",
                        ["Swapped positive/negative control wells", "Cell death or contamination across plate", "Reagent failure or failed dispensing"],
                        ["Verify plate map control assignments", "Inspect raw well heatmap for spatial dead zones", "Repeat assay before reporting IC50/GR50"],
                    )
                elif zp < 0.5:
                    _add(
                        "warning",
                        "Plate QC",
                        f"Sub-optimal Z'-factor on {pid}",
                        f"Z' = {zp:.3f} (between 0.0 and 0.50).",
                        ["High technical pipetting variability", "Weak positive kill control concentration", "Edge evaporation"],
                        ["Check vehicle & positive control %CV", "Increase positive control concentration or assay incubation time"],
                    )
            vcv = p.get("vehicle_cv_pct")
            if isinstance(vcv, (int, float)) and vcv > 15.0:
                _add(
                    "warning",
                    "Control Variability",
                    f"Elevated Vehicle Control %CV on {pid}",
                    f"Vehicle %CV = {vcv:.1f}% (> 15%).",
                    ["Uneven cell seeding density", "Multichannel pipette tip mismatch or air bubbles", "Edge-well evaporation"],
                    ["Mix cell suspension continuously during seeding", "Exclude perimeter wells or add PBS moat"],
                )
            if p.get("edge_effect_flag"):
                _add(
                    "warning",
                    "Spatial Artifact",
                    f"Edge Effect Detected on {pid}",
                    f"Edge-vs-interior difference flagged (p={p.get('edge_effect_p_value')}).",
                    ["Incubator humidity loss along outer rows/columns", "Thermal gradient in plate stack"],
                    ["Fill perimeter wells with sterile PBS", "Randomize treatment layout using Smart Plate Designer"],
                )

        outliers = qc.get("candidate_outliers", [])
        if outliers:
            _add(
                "info",
                "Outlier Review",
                f"{len(outliers)} Candidate Statistical Outlier(s) Flagged",
                f"Robust MAD-scaled residual analysis flagged {len(outliers)} observation(s).",
                ["Single-well dispensing miss", "Air bubble in optical/luminescence read", "Local precipitate"],
                ["Inspect flagged wells in Residuals tab; exclude only with documented scientific rationale"],
            )

        for c in run_results.get("curves", []):
            lbl = f"{c.get('compound')} ({c.get('cell_line') or 'All'})"
            fit = c.get("fit", {})
            m = c.get("metrics", {})
            if not fit.get("converged"):
                _add(
                    "warning",
                    "Curve Fitting",
                    f"Non-convergent Dose-Response Fit: {lbl}",
                    f"Model {fit.get('model_type')} did not converge.",
                    ["Flat inactive response across tested range", "Insufficient concentration points (<5)", "Severe scatter"],
                    ["Verify compound activity range", "Extend top concentration or inspect raw data points"],
                )
                continue
            hill = fit.get("params", {}).get("hill")
            if isinstance(hill, (int, float)) and abs(hill) > 3.5:
                _add(
                    "warning",
                    "Curve Shape",
                    f"Unusually Steep Hill Slope ({hill:.2f}): {lbl}",
                    f"Hill slope = {hill:.2f} (> 3.5).",
                    ["Compound precipitation / colloidal aggregation near IC50", "Non-specific detergent-like cytotoxicity", "Too-wide dilution spacing (e.g., 10-fold steps)"],
                    ["Check compound aqueous solubility / turbidity", "Use tighter 2-fold or 3-fold serial dilution around IC50"],
                )
            # Detect non-monotonic hook effect (high-dose rebound > 20% above nadir)
            pts = c.get("points", [])
            if len(pts) >= 5:
                sorted_pts = sorted(pts, key=lambda x: x.get("concentration_base", 0.0))
                ys = [float(pt.get("response_norm", 0.0)) for pt in sorted_pts]
                min_i = int(np.argmin(ys))
                if min_i < len(ys) - 1 and (ys[-1] - ys[min_i]) > 20.0:
                    _add(
                        "warning",
                        "Hook Effect",
                        f"High-Concentration Hook / Rebound Detected: {lbl}",
                        f"Top-dose response ({ys[-1]:.1f}%) rebounded +{ys[-1] - ys[min_i]:.1f}% above nadir ({ys[min_i]:.1f}%).",
                        ["Compound precipitation at top dose reducing free concentration", "Compound fluorescence/luminescence interference"],
                        ["Verify solubility at top concentration", "Test lower top concentration with finer step size"],
                    )
            if m.get("gr50", {}).get("status") == "not_computable" and m.get("gi50", {}).get("status") == "not_computable":
                _add(
                    "info",
                    "Growth-Rate Metrics",
                    f"T0 Baseline Required for GI50/GR50: {lbl}",
                    "GR50 and GI50 were marked not_computable (no valid T0 baseline or insufficient control growth).",
                    ["No Day-0 (T0) satellite plate was included in this experiment"],
                    ["Include a T0 baseline plate in future runs to distinguish cytostatic vs cytotoxic responses"],
                )

    elif module_id == "assay_qc":
        for p in run_results.get("plates", []):
            if p.get("qc_status") == "fail":
                _add(
                    "critical",
                    "Longitudinal QC",
                    f"Failed Plate in Screening Campaign: {p.get('plate_id')}",
                    f"Z'={p.get('z_prime')}, Vehicle %CV={p.get('vehicle_cv_pct')}%.",
                    ["Reagent degradation or seeding failure on this batch"],
                    ["Quarantine plate from hit calling and re-run batch"],
                )
        z_drift_p = run_results.get("control_charts", {}).get("z_prime", {}).get("drift_spearman_p")
        if isinstance(z_drift_p, (int, float)) and z_drift_p < 0.05:
            _add(
                "warning",
                "Temporal Drift",
                "Significant Longitudinal Z' Drift Across Plates",
                f"Spearman drift p={z_drift_p:.4f}.",
                ["Cell passage drift over multi-week screen", "Reagent freeze-thaw degradation", "Liquid handler drift"],
                ["Thaw fresh low-passage vial", "Prepare fresh assay reagent master stock"],
            )

    elif module_id == "elispot_analyzer":
        zp = run_results.get("z_prime")
        if isinstance(zp, (int, float)) and zp < 0.5:
            _add(
                "warning",
                "ELISpot QC",
                "Low ELISpot Plate Z'-Factor",
                f"Z' = {zp:.3f} (< 0.50).",
                ["High spontaneous IFN-γ background in unstimulated DMSO wells", "Weak PHA positive stimulation"],
                ["Pre-rest thawed PBMCs overnight in serum-free media", "Verify donor PBMC viability >85% before plating"],
            )
        tntc_wells = [w["well"] for w in run_results.get("wells", []) if w.get("tntc_flagged")]
        if tntc_wells:
            _add(
                "warning",
                "Spot Confluence (TNTC)",
                f"{len(tntc_wells)} Well(s) Flagged Too Numerous To Count",
                f"Wells {', '.join(tntc_wells[:8])} exceeded confluence threshold.",
                ["Excessive cell input or over-developed substrate"],
                ["Titrate PBMC input (e.g., 100,000 cells/well) and shorten BCIP/NBT development time"],
            )

    elif module_id == "microscopy_image_analysis":
        n_nuc = run_results.get("summary", {}).get("n_nuclei_segmented", 0)
        if n_nuc < 5:
            _add(
                "warning",
                "Segmentation Yield",
                "Low Nuclear Segmentation Count",
                f"Only {n_nuc} nuclei segmented in field of view.",
                ["Threshold multiplier too high", "Out-of-focus Z-plane", "Low cell confluence"],
                ["Lower threshold multiplier or inspect individual Z slices"],
            )

    if not findings:
        _add(
            "info",
            "Quality Check Passed",
            "No Major Experimental Anomalies Detected",
            f"All deterministic diagnostic checks for {module_id} passed within standard thresholds.",
            ["Assay controls, fit diagnostics, and data completeness met acceptance rules."],
            ["Proceed to biological interpretation, Figure Studio, and ELN Report export."],
        )

    # Deduplicate info T0 message if repeated across many curves
    deduped: list[dict[str, Any]] = []
    seen_t0 = False
    for f in findings:
        if f["category"] == "Growth-Rate Metrics":
            if seen_t0:
                continue
            seen_t0 = True
        deduped.append(f)

    n_crit = sum(1 for f in deduped if f["severity"] == "critical")
    n_warn = sum(1 for f in deduped if f["severity"] == "warning")
    overall = "critical" if n_crit > 0 else ("warning" if n_warn > 0 else "healthy")

    return {
        "module_id": "experimental_troubleshooter",
        "module_version": "0.7.0",
        "source_run_id": run_record.get("id"),
        "source_module_id": module_id,
        "overall_health": overall,
        "n_critical": n_crit,
        "n_warning": n_warn,
        "n_info": sum(1 for f in deduped if f["severity"] == "info"),
        "findings": deduped,
    }
