"""Transparent assay data preparation and normalization for Universal Pharmacology Analyzer.

Invariants:
- Always retains unmodified raw_response alongside background_corrected_response and normalized_response.
- Never silently clips negative values or values exceeding 100%.
- Never silently discards excluded observations; marks them with explicit user approval metadata.
- Requires valid T0 and growing vehicle controls before computing NCI-60 % growth or Hafner GR values.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from backend.core.units import (
    canonicalize_unit,
    from_base_concentration,
    normalize_control_type,
    normalize_well,
    parse_concentration_value,
    to_base_concentration,
)
from backend.modules.pharmacology.models import PharmacologyConfig


def _summary_stat(values: list[float], mode: str) -> float | None:
    arr = np.asarray([v for v in values if math.isfinite(v)], dtype=np.float64)
    if arr.size == 0:
        return None
    return float(np.mean(arr)) if mode == "mean" else float(np.median(arr))


def prepare_and_normalize(
    df: pd.DataFrame,
    mapping: dict[str, str | None],
    config: PharmacologyConfig,
) -> dict[str, Any]:
    """Standardize mapped columns, compute plate/global control references, and apply chosen normalization."""
    warnings: list[str] = []
    resp_col = mapping.get("response")
    if not resp_col or resp_col not in df.columns:
        raise ValueError(f"Mapped response column '{resp_col}' not found in dataset.")

    comp_col = mapping.get("compound")
    conc_col = mapping.get("concentration")
    unit_col = mapping.get("concentration_unit")
    plate_col = mapping.get("plate_id")
    well_col = mapping.get("well")
    ctrl_col = mapping.get("control_type")
    cell_col = mapping.get("cell_line")
    time_col = mapping.get("time_point") or mapping.get("treatment_duration")
    bio_col = mapping.get("biological_replicate")
    tech_col = mapping.get("technical_replicate")
    batch_col = mapping.get("batch")
    endpoint_col = mapping.get("endpoint")

    excluded_by_row: dict[int, dict[str, Any]] = {
        int(ex.row_id): ex.model_dump() for ex in config.excluded_observations if ex.approved_by_user
    }

    records: list[dict[str, Any]] = []
    dimensions_seen: set[str] = set()
    display_unit = canonicalize_unit(config.display_unit) or "uM"

    for idx, row in df.iterrows():
        row_id = int(row["_row_id"]) if "_row_id" in df.columns and pd.notna(row["_row_id"]) else int(idx) + 1
        plate_id = (
            str(row[plate_col]).strip()
            if (plate_col and plate_col in df.columns and pd.notna(row[plate_col]) and str(row[plate_col]).strip())
            else "Plate_1"
        )
        well_raw = row[well_col] if (well_col and well_col in df.columns and pd.notna(row[well_col])) else None
        well = normalize_well(well_raw) or (str(well_raw).strip() if well_raw is not None else f"R{row_id:03d}")

        compound = (
            str(row[comp_col]).strip()
            if (comp_col and comp_col in df.columns and pd.notna(row[comp_col]))
            else ""
        )
        raw_ctrl = row[ctrl_col] if (ctrl_col and ctrl_col in df.columns and pd.notna(row[ctrl_col])) else None
        if raw_ctrl is not None and str(raw_ctrl).strip():
            control_type = normalize_control_type(raw_ctrl)
        else:
            # Infer control type transparently from compound label when control_type column is absent
            low_comp = compound.lower()
            if low_comp in {"dmso", "vehicle", "untreated", "neg_ctrl", "negative"}:
                control_type = "vehicle"
            elif low_comp in {"blank", "media", "empty", "background"}:
                control_type = "blank"
            elif low_comp in {"t0", "time_zero", "day0", "day_0"}:
                control_type = "time_zero"
            elif low_comp in {"staurosporine_ctrl", "pos_ctrl", "positive", "positive_control", "kill_ctrl"}:
                control_type = "positive"
            else:
                control_type = "treatment"

        # Parse concentration & unit
        conc_raw = row[conc_col] if (conc_col and conc_col in df.columns and pd.notna(row[conc_col])) else None
        conc_num, inline_u, conc_err = parse_concentration_value(conc_raw)
        unit_raw = row[unit_col] if (unit_col and unit_col in df.columns and pd.notna(row[unit_col])) else None
        unit_canon = inline_u or canonicalize_unit(unit_raw) or display_unit

        conc_base: float | None = None
        conc_dim = "molar"
        if conc_num is not None and conc_err is None:
            conc_base, conc_dim, conv_err = to_base_concentration(conc_num, unit_canon)
            if conv_err:
                conc_err = conv_err
            elif conc_num > 0:
                dimensions_seen.add(conc_dim)

        # Parse raw response
        raw_val_obj = row[resp_col]
        raw_resp: float | None = None
        if pd.notna(raw_val_obj) and str(raw_val_obj).strip() != "":
            try:
                f = float(raw_val_obj)
                if math.isfinite(f):
                    raw_resp = f
            except Exception:
                raw_resp = None

        cell_line = (
            str(row[cell_col]).strip()
            if (cell_col and cell_col in df.columns and pd.notna(row[cell_col]))
            else ""
        )
        time_point = (
            str(row[time_col]).strip()
            if (time_col and time_col in df.columns and pd.notna(row[time_col]))
            else ""
        )
        bio_rep = (
            str(row[bio_col]).strip()
            if (bio_col and bio_col in df.columns and pd.notna(row[bio_col]))
            else ""
        )
        tech_rep = (
            str(row[tech_col]).strip()
            if (tech_col and tech_col in df.columns and pd.notna(row[tech_col]))
            else ""
        )
        batch = (
            str(row[batch_col]).strip()
            if (batch_col and batch_col in df.columns and pd.notna(row[batch_col]))
            else ""
        )
        endpoint = (
            str(row[endpoint_col]).strip()
            if (endpoint_col and endpoint_col in df.columns and pd.notna(row[endpoint_col]))
            else resp_col
        )

        ex_info = excluded_by_row.get(row_id)
        records.append(
            {
                "row_id": row_id,
                "plate_id": plate_id,
                "well": well,
                "compound": compound,
                "control_type": control_type,
                "cell_line": cell_line,
                "time_point": time_point,
                "biological_replicate": bio_rep,
                "technical_replicate": tech_rep,
                "batch": batch,
                "endpoint": endpoint,
                "concentration_raw": conc_num,
                "concentration_unit_raw": unit_canon,
                "concentration_base": conc_base,
                "concentration_dimension": conc_dim,
                "concentration_error": conc_err,
                "log10_conc_base": math.log10(conc_base) if (conc_base is not None and conc_base > 0) else None,
                "raw_response": raw_resp,
                "is_excluded": ex_info is not None,
                "exclusion_reason": ex_info["reason"] if ex_info else "",
            }
        )

    primary_dim = "molar" if ("molar" in dimensions_seen or not dimensions_seen) else sorted(dimensions_seen)[0]
    if primary_dim == "mass" and display_unit not in {"g/L", "mg/mL", "ug/mL", "ng/mL", "pg/mL"}:
        display_unit = "ug/mL"
    elif primary_dim == "percent":
        display_unit = "%"

    for rec in records:
        cb = rec["concentration_base"]
        if cb is not None and rec["concentration_dimension"] == primary_dim:
            rec["concentration_display"] = from_base_concentration(cb, primary_dim, display_unit)
            rec["display_unit"] = display_unit
        else:
            rec["concentration_display"] = rec["concentration_raw"]
            rec["display_unit"] = rec["concentration_unit_raw"]

    # Compute control references per (plate_id, cell_line, time_point) and per plate_id and globally
    def _group_controls(scope_key_fn) -> dict[Any, dict[str, float | None]]:
        buckets: dict[Any, dict[str, list[float]]] = {}
        for r in records:
            if r["is_excluded"] or r["raw_response"] is None:
                continue
            ct = r["control_type"]
            if ct in {"blank", "vehicle", "positive", "time_zero"}:
                k = scope_key_fn(r)
                buckets.setdefault(k, {"blank": [], "vehicle": [], "positive": [], "time_zero": []})[ct].append(
                    float(r["raw_response"])
                )
        out: dict[Any, dict[str, float | None]] = {}
        for k, d in buckets.items():
            out[k] = {ct: _summary_stat(vals, config.control_summary_stat) for ct, vals in d.items()}
        return out

    scope_plate_model = _group_controls(lambda r: (r["plate_id"], r["cell_line"], r["time_point"]))
    scope_plate = _group_controls(lambda r: r["plate_id"])
    scope_model = _group_controls(lambda r: (r["cell_line"], r["time_point"]))
    scope_cell_line = _group_controls(lambda r: r["cell_line"])
    scope_global = _group_controls(lambda _r: "__global__").get(
        "__global__", {"blank": None, "vehicle": None, "positive": None, "time_zero": None}
    )

    fallback_plates: set[str] = set()

    def _resolve_ctrl(r: dict[str, Any], ctrl_name: str) -> float | None:
        if config.plate_specific_normalization:
            val = scope_plate_model.get((r["plate_id"], r["cell_line"], r["time_point"]), {}).get(ctrl_name)
            if val is not None:
                return val
            val = scope_plate.get(r["plate_id"], {}).get(ctrl_name)
            if val is not None:
                return val
            # Fallback to same model/time_point across plates (common when T0 is on a dedicated Day-0 plate!)
            val = scope_model.get((r["cell_line"], r["time_point"]), {}).get(ctrl_name)
            if val is not None:
                if ctrl_name != "time_zero":
                    fallback_plates.add(f"{r['plate_id']}:{ctrl_name}")
                return val
            if ctrl_name == "time_zero":
                val = scope_cell_line.get(r["cell_line"], {}).get("time_zero")
                if val is not None:
                    return val
        else:
            val = scope_model.get((r["cell_line"], r["time_point"]), {}).get(ctrl_name)
            if val is not None:
                return val
            if ctrl_name == "time_zero":
                val = scope_cell_line.get(r["cell_line"], {}).get("time_zero")
                if val is not None:
                    return val
        val = scope_global.get(ctrl_name)
        if val is not None and config.plate_specific_normalization and ctrl_name != "time_zero":
            fallback_plates.add(f"{r['plate_id']}:{ctrl_name}")
        return val

    # Apply background subtraction and normalization WITHOUT clipping
    norm_errors = 0
    neg_count = 0
    gt100_count = 0

    for r in records:
        raw_v = r["raw_response"]
        if raw_v is None:
            r["blank_reference"] = None
            r["vehicle_reference"] = None
            r["positive_reference"] = None
            r["t0_reference"] = None
            r["bg_corrected_response"] = None
            r["normalized_response"] = None
            continue

        blank_ref = _resolve_ctrl(r, "blank") if config.subtract_blank else 0.0
        if blank_ref is None:
            blank_ref = 0.0
        veh_ref = _resolve_ctrl(r, "vehicle")
        pos_ref = _resolve_ctrl(r, "positive")
        t0_ref = _resolve_ctrl(r, "time_zero")

        x_corr = raw_v - blank_ref
        veh_corr = (veh_ref - blank_ref) if veh_ref is not None else None
        pos_corr = (pos_ref - blank_ref) if pos_ref is not None else None
        t0_corr = (t0_ref - blank_ref) if t0_ref is not None else None

        r["blank_reference"] = blank_ref
        r["vehicle_reference"] = veh_corr
        r["positive_reference"] = pos_corr
        r["t0_reference"] = t0_corr
        r["bg_corrected_response"] = x_corr

        m = config.normalization_method
        norm_v: float | None = None
        if m == "raw":
            norm_v = x_corr if config.subtract_blank else raw_v
        elif m == "percent_viability":
            if veh_corr is not None and abs(veh_corr) > 1e-12:
                norm_v = 100.0 * (x_corr / veh_corr)
        elif m == "percent_inhibition":
            if veh_corr is not None and abs(veh_corr) > 1e-12:
                norm_v = 100.0 * (1.0 - x_corr / veh_corr)
        elif m == "pos_neg_control_viability":
            if veh_corr is not None and pos_corr is not None and abs(veh_corr - pos_corr) > 1e-12:
                norm_v = 100.0 * (x_corr - pos_corr) / (veh_corr - pos_corr)
        elif m == "pos_neg_control_inhibition":
            if veh_corr is not None and pos_corr is not None and abs(veh_corr - pos_corr) > 1e-12:
                norm_v = 100.0 * (veh_corr - x_corr) / (veh_corr - pos_corr)
        elif m == "fold_change":
            if veh_corr is not None and abs(veh_corr) > 1e-12:
                norm_v = x_corr / veh_corr
        elif m == "log2_transform":
            if x_corr > 0:
                norm_v = math.log2(x_corr)
        elif m == "log10_transform":
            if x_corr > 0:
                norm_v = math.log10(x_corr)
        elif m == "user_baseline":
            base_v = config.user_baseline_value
            if base_v is not None and abs(base_v) > 1e-12:
                norm_v = 100.0 * (x_corr / base_v)
        elif m == "time_zero_ratio":
            if t0_corr is not None and t0_corr > 1e-12:
                norm_v = x_corr / t0_corr
        elif m == "nci60_percent_growth":
            if t0_corr is not None and veh_corr is not None and t0_corr > 0 and veh_corr > t0_corr * 1.05:
                if x_corr >= t0_corr:
                    norm_v = 100.0 * (x_corr - t0_corr) / (veh_corr - t0_corr)
                else:
                    norm_v = 100.0 * (x_corr - t0_corr) / t0_corr
        elif m == "gr_value":
            if t0_corr is not None and veh_corr is not None and t0_corr > 0 and veh_corr > t0_corr * 1.05:
                if x_corr > 0:
                    denom = math.log2(veh_corr / t0_corr)
                    norm_v = (2.0 ** (math.log2(x_corr / t0_corr) / denom)) - 1.0
                else:
                    norm_v = -1.0

        if norm_v is None:
            norm_errors += 1
        else:
            if norm_v < 0:
                neg_count += 1
            if m in {
                "percent_viability",
                "percent_inhibition",
                "pos_neg_control_viability",
                "pos_neg_control_inhibition",
            } and norm_v > 100.0:
                gt100_count += 1
        r["normalized_response"] = norm_v

    if fallback_plates:
        warnings.append(
            f"Plate-specific controls were missing for {sorted(fallback_plates)}; fell back to model/global controls."
        )
    if norm_errors > 0:
        warnings.append(
            f"{norm_errors} observation(s) could not be normalized under '{config.normalization_method}' "
            "(e.g., missing required vehicle/positive/T0 controls or non-positive values for log transform)."
        )
    if neg_count > 0 or gt100_count > 0:
        warnings.append(
            f"Preserved unclipped normalized values ({neg_count} negative, {gt100_count} >100%) per data-integrity rules."
        )

    return {
        "records": records,
        "primary_dimension": primary_dim,
        "display_unit": display_unit,
        "warnings": warnings,
        "control_references_global": scope_global,
        "unclipped_counts": {"negative": neg_count, "above_100": gt100_count},
    }
