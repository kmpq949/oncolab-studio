"""Pydantic data models for Smart Plate Designer."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

PlateFormat = Literal[6, 12, 24, 48, 96, 384, 1536]


class WellDesign(BaseModel):
    well: str
    row: int
    col: int
    compound: str = ""
    concentration: float | None = None
    concentration_unit: str = "uM"
    compound_b: str = ""
    concentration_b: float | None = None
    concentration_unit_b: str = "uM"
    control_type: str = "empty"  # empty | treatment | vehicle | positive | blank | time_zero | buffer_edge
    cell_line: str = ""
    biological_replicate: str = "BioRep_1"
    technical_replicate: int = 1
    stock_conc_mM: float = 10.0
    notes: str = ""


class PlateLayout(BaseModel):
    plate_id: str = "Plate_1"
    plate_format: PlateFormat = 96
    n_rows: int = 8
    n_cols: int = 12
    well_volume_uL: float = 100.0
    target_dmso_pct: float = 0.5
    stock_solvent_pct: float = 100.0
    wells: list[WellDesign] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SerialDilutionSpec(BaseModel):
    compound: str
    start_row: int = 0
    start_col: int = 2
    orientation: Literal["horizontal", "vertical"] = "horizontal"
    top_concentration: float = 30.0
    concentration_unit: str = "uM"
    fold_dilution: float = Field(default=3.0, gt=1.0)
    n_points: int = Field(default=8, ge=2, le=48)
    n_replicates: int = Field(default=2, ge=1, le=32)
    cell_line: str = ""
    biological_replicate: str = "BioRep_1"
    stock_conc_mM: float = Field(default=10.0, gt=0.0)


class ControlBlockSpec(BaseModel):
    control_type: Literal["vehicle", "positive", "blank", "time_zero", "buffer_edge"]
    label: str = ""
    concentration: float = 0.0
    concentration_unit: str = "uM"
    rows: list[int] | None = None
    cols: list[int] | None = None
    wells: list[str] | None = None
    cell_line: str = ""
    stock_conc_mM: float = 10.0


class CombinationMatrixSpec(BaseModel):
    drug_a: str
    drug_b: str
    start_row: int = 1
    start_col: int = 1
    concs_a: list[float] = Field(default_factory=lambda: [0.0, 0.03, 0.1, 0.3, 1.0, 3.0])
    concs_b: list[float] = Field(default_factory=lambda: [0.0, 0.03, 0.1, 0.3, 1.0, 3.0])
    unit_a: str = "uM"
    unit_b: str = "uM"
    cell_line: str = ""
    biological_replicate: str = "BioRep_1"
    stock_conc_a_mM: float = 10.0
    stock_conc_b_mM: float = 10.0


class RandomizeSpec(BaseModel):
    seed: int = 42
    preserve_controls: bool = True
    avoid_edge_wells: bool = False


class PlateValidationRequest(BaseModel):
    layout: PlateLayout
    cells_per_well: float = 2500.0
    cell_stock_density_per_mL: float = 500000.0
    overage_pct: float = 15.0
    max_dmso_pct: float = 0.5


class SavePlateMapToProjectRequest(BaseModel):
    project_id: str
    experiment_id: str | None = None
    dataset_name: str = ""
    layout: PlateLayout
