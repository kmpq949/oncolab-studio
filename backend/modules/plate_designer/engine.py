"""Computational engine for Smart Plate Designer: 6-1536 well layouts, dilutions, matrices, randomization, DMSO checks, and liquid-handler worklists."""

from __future__ import annotations

import csv
import io
from typing import Any

import numpy as np

from backend.core.units import PLATE_FORMATS, row_index_to_label, to_molar
from backend.modules.plate_designer.models import (
    CombinationMatrixSpec,
    ControlBlockSpec,
    PlateFormat,
    PlateLayout,
    RandomizeSpec,
    SerialDilutionSpec,
    WellDesign,
)


def create_blank_plate(
    plate_format: PlateFormat = 96,
    plate_id: str = "Plate_1",
    well_volume_uL: float = 100.0,
    target_dmso_pct: float = 0.5,
) -> PlateLayout:
    n_rows, n_cols = PLATE_FORMATS[plate_format]
    wells = [
        WellDesign(
            well=f"{row_index_to_label(r)}{c + 1:02d}",
            row=r,
            col=c,
            control_type="empty",
        )
        for r in range(n_rows)
        for c in range(n_cols)
    ]
    return PlateLayout(
        plate_id=plate_id,
        plate_format=plate_format,
        n_rows=n_rows,
        n_cols=n_cols,
        well_volume_uL=well_volume_uL,
        target_dmso_pct=target_dmso_pct,
        wells=wells,
    )


def _index_wells(layout: PlateLayout) -> dict[tuple[int, int], WellDesign]:
    return {(w.row, w.col): w for w in layout.wells}


def apply_serial_dilution(layout: PlateLayout, spec: SerialDilutionSpec) -> PlateLayout:
    """Populate a horizontal or vertical serial dilution series with technical replicates."""
    grid = _index_wells(layout)
    concs = [round(spec.top_concentration / (spec.fold_dilution**i), 6) for i in range(spec.n_points)]

    for rep_idx in range(spec.n_replicates):
        for pt_idx, conc in enumerate(concs):
            if spec.orientation == "horizontal":
                r = spec.start_row + rep_idx
                c = spec.start_col + pt_idx
            else:
                r = spec.start_row + pt_idx
                c = spec.start_col + rep_idx
            if (r, c) not in grid:
                continue
            w = grid[(r, c)]
            w.compound = spec.compound.strip()
            w.concentration = conc
            w.concentration_unit = spec.concentration_unit
            w.compound_b = ""
            w.concentration_b = None
            w.control_type = "treatment"
            w.cell_line = spec.cell_line or w.cell_line
            w.biological_replicate = spec.biological_replicate
            w.technical_replicate = rep_idx + 1
            w.stock_conc_mM = spec.stock_conc_mM
    return layout


def apply_control_block(layout: PlateLayout, spec: ControlBlockSpec) -> PlateLayout:
    """Place vehicle, positive, blank, time_zero, or edge-buffer controls onto specified rows/cols/wells."""
    default_labels = {
        "vehicle": "DMSO",
        "positive": "Staurosporine",
        "blank": "Media_Blank",
        "time_zero": "Day0_Baseline",
        "buffer_edge": "PBS_Edge",
    }
    label = spec.label.strip() or default_labels[spec.control_type]
    well_set = {w.strip().upper() for w in (spec.wells or [])}
    row_set = set(spec.rows) if spec.rows is not None else None
    col_set = set(spec.cols) if spec.cols is not None else None

    rep_counter = 0
    for w in layout.wells:
        hit = False
        if well_set:
            hit = w.well.upper() in well_set
        elif spec.control_type == "buffer_edge" and row_set is None and col_set is None:
            hit = w.row in {0, layout.n_rows - 1} or w.col in {0, layout.n_cols - 1}
        else:
            r_ok = True if row_set is None else (w.row in row_set)
            c_ok = True if col_set is None else (w.col in col_set)
            hit = r_ok and c_ok and (row_set is not None or col_set is not None)

        if hit:
            rep_counter += 1
            w.compound = label
            w.concentration = spec.concentration
            w.concentration_unit = spec.concentration_unit
            w.compound_b = ""
            w.concentration_b = None
            w.control_type = spec.control_type
            w.cell_line = spec.cell_line or w.cell_line
            w.technical_replicate = rep_counter
            w.stock_conc_mM = spec.stock_conc_mM
    return layout


def apply_combination_matrix(layout: PlateLayout, spec: CombinationMatrixSpec) -> PlateLayout:
    """Populate a Drug A × Drug B combination checkerboard matrix compatible with Phase 3 Synergy Analyzer."""
    grid = _index_wells(layout)
    for ri, ca in enumerate(spec.concs_a):
        for ci, cb in enumerate(spec.concs_b):
            r = spec.start_row + ri
            c = spec.start_col + ci
            if (r, c) not in grid:
                continue
            w = grid[(r, c)]
            w.cell_line = spec.cell_line or w.cell_line
            w.biological_replicate = spec.biological_replicate
            w.stock_conc_mM = spec.stock_conc_a_mM
            if ca == 0 and cb == 0:
                w.compound = "DMSO"
                w.concentration = 0.0
                w.concentration_unit = spec.unit_a
                w.compound_b = ""
                w.concentration_b = 0.0
                w.concentration_unit_b = spec.unit_b
                w.control_type = "vehicle"
            else:
                w.compound = spec.drug_a.strip()
                w.concentration = float(ca)
                w.concentration_unit = spec.unit_a
                w.compound_b = spec.drug_b.strip()
                w.concentration_b = float(cb)
                w.concentration_unit_b = spec.unit_b
                w.control_type = "treatment"
    return layout


def randomize_plate_treatments(layout: PlateLayout, spec: RandomizeSpec) -> PlateLayout:
    """Deterministically randomize treatment well assignments (optionally preserving controls and avoiding edges)."""
    rng = np.random.default_rng(int(spec.seed))

    def _is_edge(w: WellDesign) -> bool:
        return w.row in {0, layout.n_rows - 1} or w.col in {0, layout.n_cols - 1}

    eligible_indices = [
        i
        for i, w in enumerate(layout.wells)
        if (not spec.preserve_controls or w.control_type == "treatment")
        and (not spec.avoid_edge_wells or not _is_edge(w))
        and w.control_type != "buffer_edge"
    ]
    if len(eligible_indices) < 2:
        return layout

    payload_fields = [
        "compound",
        "concentration",
        "concentration_unit",
        "compound_b",
        "concentration_b",
        "concentration_unit_b",
        "control_type",
        "cell_line",
        "biological_replicate",
        "technical_replicate",
        "stock_conc_mM",
        "notes",
    ]
    payloads = [{f: getattr(layout.wells[i], f) for f in payload_fields} for i in eligible_indices]
    perm = rng.permutation(len(payloads))
    for slot_idx, perm_idx in zip(eligible_indices, perm, strict=True):
        w = layout.wells[slot_idx]
        for f, val in payloads[int(perm_idx)].items():
            setattr(w, f, val)
    layout.metadata["randomized_seed"] = int(spec.seed)
    return layout


def validate_plate_design(
    layout: PlateLayout,
    *,
    cells_per_well: float = 2500.0,
    cell_stock_density_per_mL: float = 500000.0,
    overage_pct: float = 15.0,
    max_dmso_pct: float = 0.5,
) -> dict[str, Any]:
    """Compute solvent/DMSO checks, backfill dispense plan, cell seeding & master mix volumes."""
    well_vol_nL = layout.well_volume_uL * 1000.0
    dmso_alerts: list[dict[str, Any]] = []
    dispense_rows: list[dict[str, Any]] = []

    counts_by_type: dict[str, int] = {}
    seeded_wells = 0
    max_observed_dmso_pct = 0.0

    for w in layout.wells:
        counts_by_type[w.control_type] = counts_by_type.get(w.control_type, 0) + 1
        if w.control_type in {"treatment", "vehicle", "positive", "time_zero"}:
            seeded_wells += 1

        drug_nL = 0.0
        if w.concentration and w.concentration > 0 and w.stock_conc_mM > 0:
            molar_c, err = to_molar(w.concentration, w.concentration_unit)
            if err is None and molar_c is not None:
                stock_molar = w.stock_conc_mM * 1e-3
                drug_nL += well_vol_nL * (molar_c / stock_molar)

        if w.concentration_b and w.concentration_b > 0 and w.stock_conc_mM > 0:
            molar_b, err_b = to_molar(w.concentration_b, w.concentration_unit_b)
            if err_b is None and molar_b is not None:
                stock_molar = w.stock_conc_mM * 1e-3
                drug_nL += well_vol_nL * (molar_b / stock_molar)

        dmso_from_drug_nL = drug_nL * (layout.stock_solvent_pct / 100.0)
        final_dmso_pct = 100.0 * (dmso_from_drug_nL / well_vol_nL) if well_vol_nL > 0 else 0.0
        max_observed_dmso_pct = max(max_observed_dmso_pct, final_dmso_pct)

        target_dmso_nL = well_vol_nL * (max_dmso_pct / 100.0)
        backfill_dmso_nL = (
            max(0.0, target_dmso_nL - dmso_from_drug_nL)
            if w.control_type in {"treatment", "vehicle", "positive"}
            else 0.0
        )

        if final_dmso_pct > max_dmso_pct + 1e-6:
            dmso_alerts.append(
                {
                    "well": w.well,
                    "compound": w.compound,
                    "concentration": f"{w.concentration} {w.concentration_unit}",
                    "stock_conc_mM": w.stock_conc_mM,
                    "final_dmso_pct": round(final_dmso_pct, 4),
                    "limit_pct": max_dmso_pct,
                    "recommendation": "Increase stock concentration or lower top assay concentration to stay within DMSO tolerance.",
                }
            )

        if drug_nL > 0 or backfill_dmso_nL > 0:
            dispense_rows.append(
                {
                    "plate_id": layout.plate_id,
                    "well": w.well,
                    "compound": w.compound,
                    "control_type": w.control_type,
                    "drug_transfer_nL": round(drug_nL, 2),
                    "dmso_backfill_nL": round(backfill_dmso_nL, 2),
                    "final_dmso_pct": round(
                        100.0 * ((dmso_from_drug_nL + backfill_dmso_nL) / well_vol_nL), 4
                    ),
                }
            )

    overage_mult = 1.0 + max(0.0, overage_pct) / 100.0
    total_vol_mL = (seeded_wells * layout.well_volume_uL * overage_mult) / 1000.0
    total_cells_needed = seeded_wells * cells_per_well * overage_mult
    cell_stock_vol_mL = (
        total_cells_needed / cell_stock_density_per_mL if cell_stock_density_per_mL > 0 else 0.0
    )
    media_vol_mL = max(0.0, total_vol_mL - cell_stock_vol_mL)

    warnings: list[str] = []
    if counts_by_type.get("vehicle", 0) < 2:
        warnings.append("Fewer than 2 vehicle (DMSO) control wells placed on plate.")
    if counts_by_type.get("positive", 0) < 2:
        warnings.append("Fewer than 2 positive control wells placed (Z-prime QC will be unavailable).")
    if dmso_alerts:
        warnings.append(
            f"{len(dmso_alerts)} well(s) exceed maximum DMSO limit of {max_dmso_pct}% (max observed: {max_observed_dmso_pct:.3f}%)."
        )
    if cell_stock_vol_mL > total_vol_mL:
        warnings.append(
            "Cell stock density is too dilute to achieve target cells/well in the specified well volume; concentrate cell suspension."
        )

    return {
        "plate_id": layout.plate_id,
        "plate_format": layout.plate_format,
        "counts_by_type": counts_by_type,
        "seeded_wells": seeded_wells,
        "dmso_check": {
            "passed": len(dmso_alerts) == 0,
            "max_allowed_pct": max_dmso_pct,
            "max_observed_pct": round(max_observed_dmso_pct, 4),
            "exceeding_wells": dmso_alerts,
            "total_dispense_wells": len(dispense_rows),
        },
        "seeding_master_mix": {
            "seeded_wells": seeded_wells,
            "overage_pct": overage_pct,
            "well_volume_uL": layout.well_volume_uL,
            "cells_per_well": cells_per_well,
            "target_density_per_mL": round(
                (cells_per_well / layout.well_volume_uL) * 1000.0, 1
            )
            if layout.well_volume_uL > 0
            else 0.0,
            "total_suspension_mL": round(total_vol_mL, 3),
            "total_cells_required": int(round(total_cells_needed)),
            "cell_stock_volume_mL": round(cell_stock_vol_mL, 3),
            "fresh_media_volume_mL": round(media_vol_mL, 3),
        },
        "dispense_preview": dispense_rows[:50],
        "warnings": warnings,
    }


def export_plate_map_csv_bytes(layout: PlateLayout) -> bytes:
    """Export canonical plate map CSV ready for direct Universal Pharmacology or Synergy import."""
    buf = io.StringIO()
    has_combo = any(w.compound_b for w in layout.wells)
    fieldnames = [
        "plate_id",
        "well",
        "compound",
        "concentration",
        "concentration_unit",
        "control_type",
        "cell_line",
        "biological_replicate",
        "technical_replicate",
    ]
    if has_combo:
        fieldnames.extend(["compound_b", "concentration_b", "concentration_unit_b"])

    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for w in layout.wells:
        if w.control_type == "empty":
            continue
        row: dict[str, Any] = {
            "plate_id": layout.plate_id,
            "well": w.well,
            "compound": w.compound,
            "concentration": w.concentration if w.concentration is not None else 0.0,
            "concentration_unit": w.concentration_unit,
            "control_type": w.control_type,
            "cell_line": w.cell_line,
            "biological_replicate": w.biological_replicate,
            "technical_replicate": w.technical_replicate,
        }
        if has_combo:
            row.update(
                {
                    "compound_b": w.compound_b,
                    "concentration_b": w.concentration_b if w.concentration_b is not None else 0.0,
                    "concentration_unit_b": w.concentration_unit_b,
                }
            )
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")


def export_liquid_handler_worklist(
    layout: PlateLayout,
    *,
    adapter: str = "echo_acoustic",
) -> bytes:
    """Export liquid-handling transfer worklist (Echo Acoustic Picklist or Tecan/Biomek Generic CSV)."""
    val = validate_plate_design(layout, max_dmso_pct=layout.target_dmso_pct)
    # Build full dispense table (not truncated preview)
    well_vol_nL = layout.well_volume_uL * 1000.0
    target_dmso_nL = well_vol_nL * (layout.target_dmso_pct / 100.0)
    buf = io.StringIO()

    if adapter == "echo_acoustic":
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Source Plate Name",
                "Source Well",
                "Destination Plate Name",
                "Destination Well",
                "Transfer Volume (nL)",
                "Compound",
                "Final Concentration",
            ]
        )
        src_map: dict[str, str] = {}
        src_idx = 0
        for w in layout.wells:
            if w.control_type in {"empty", "blank", "buffer_edge", "time_zero"}:
                continue
            drug_nL = 0.0
            if w.concentration and w.concentration > 0 and w.stock_conc_mM > 0:
                molar_c, err = to_molar(w.concentration, w.concentration_unit)
                if err is None and molar_c is not None:
                    drug_nL = well_vol_nL * (molar_c / (w.stock_conc_mM * 1e-3))
                    if w.compound not in src_map:
                        src_map[w.compound] = f"{row_index_to_label(src_idx // 24)}{(src_idx % 24) + 1:02d}"
                        src_idx += 1
                    # Echo transfers in 2.5 nL increments
                    quantized = max(2.5, round(drug_nL / 2.5) * 2.5)
                    writer.writerow(
                        [
                            "Source_384PP",
                            src_map[w.compound],
                            layout.plate_id,
                            w.well,
                            f"{quantized:.1f}",
                            w.compound,
                            f"{w.concentration} {w.concentration_unit}",
                        ]
                    )
            backfill = max(0.0, target_dmso_nL - drug_nL * (layout.stock_solvent_pct / 100.0))
            if backfill >= 2.5:
                q_bf = round(backfill / 2.5) * 2.5
                writer.writerow(
                    [
                        "DMSO_Backfill_Source",
                        "A01",
                        layout.plate_id,
                        w.well,
                        f"{q_bf:.1f}",
                        "DMSO_Backfill",
                        f"{layout.target_dmso_pct}%",
                    ]
                )
    else:
        # Generic Biomek / Tecan worklist CSV
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Destination_Plate",
                "Destination_Well",
                "Reagent",
                "Control_Type",
                "Transfer_Volume_uL",
                "DMSO_Backfill_uL",
                "Final_DMSO_Pct",
            ]
        )
        for row in val["dispense_preview"]:
            writer.writerow(
                [
                    row["plate_id"],
                    row["well"],
                    row["compound"],
                    row["control_type"],
                    f"{row['drug_transfer_nL'] / 1000.0:.4f}",
                    f"{row['dmso_backfill_nL'] / 1000.0:.4f}",
                    row["final_dmso_pct"],
                ]
            )
    return buf.getvalue().encode("utf-8")
