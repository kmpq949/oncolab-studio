"""Modular FastAPI routes for Phase 2 (Plate Designer, Lab Calculator), Phase 3 (Synergy, Cross-Plate QC), and Phase 4 (Single-Cell Phenotyping)."""

from __future__ import annotations

import io
import json
from typing import Any

import polars as pl
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from backend.core.security import validate_safe_path
from backend.data_import.engine import commit_dataset
from backend.modules.assay_qc.engine import analyze_cross_plate_qc
from backend.modules.lab_calculator.engine import (
    calc_antibody_dilution,
    calc_cell_seeding,
    calc_compound_dispensing,
    calc_doubling_time,
    calc_master_mix,
    calc_molarity,
    calc_serial_dilution,
)
from backend.modules.plate_designer.engine import (
    apply_combination_matrix,
    apply_control_block,
    apply_serial_dilution,
    create_blank_plate,
    export_liquid_handler_worklist,
    export_plate_map_csv_bytes,
    randomize_plate_treatments,
    validate_plate_design,
)
from backend.modules.plate_designer.models import (
    CombinationMatrixSpec,
    ControlBlockSpec,
    PlateFormat,
    PlateLayout,
    PlateValidationRequest,
    RandomizeSpec,
    SavePlateMapToProjectRequest,
    SerialDilutionSpec,
)
from backend.modules.single_cell.engine import (
    SingleCellConfig,
    analyze_single_cell_dataset,
    generate_synthetic_single_cell_dataset,
)
from backend.modules.synergy.engine import analyze_drug_combination, generate_synthetic_synergy_dataset
from backend.modules.synergy.models import SynergyConfig
from backend.projects.database import new_id

router = APIRouter()


# --- Phase 2A: Smart Plate Designer ---
class CreatePlateReq(BaseModel):
    plate_format: PlateFormat = 96
    plate_id: str = "Plate_1"
    well_volume_uL: float = 100.0
    target_dmso_pct: float = 0.5


class ApplyDilutionReq(BaseModel):
    layout: PlateLayout
    spec: SerialDilutionSpec


class ApplyControlReq(BaseModel):
    layout: PlateLayout
    spec: ControlBlockSpec


class ApplyComboReq(BaseModel):
    layout: PlateLayout
    spec: CombinationMatrixSpec


class ApplyRandomizeReq(BaseModel):
    layout: PlateLayout
    spec: RandomizeSpec


class ExportWorklistReq(BaseModel):
    layout: PlateLayout
    adapter: str = "echo_acoustic"  # echo_acoustic | tecan_biomek | plate_map_csv


@router.post("/api/plate-designer/create")
def plate_create(req: CreatePlateReq) -> dict[str, Any]:
    layout = create_blank_plate(
        plate_format=req.plate_format,
        plate_id=req.plate_id,
        well_volume_uL=req.well_volume_uL,
        target_dmso_pct=req.target_dmso_pct,
    )
    return {"layout": layout.model_dump()}


@router.post("/api/plate-designer/serial-dilution")
def plate_serial_dilution(req: ApplyDilutionReq) -> dict[str, Any]:
    updated = apply_serial_dilution(req.layout, req.spec)
    return {"layout": updated.model_dump()}


@router.post("/api/plate-designer/controls")
def plate_controls(req: ApplyControlReq) -> dict[str, Any]:
    updated = apply_control_block(req.layout, req.spec)
    return {"layout": updated.model_dump()}


@router.post("/api/plate-designer/combination-matrix")
def plate_combo_matrix(req: ApplyComboReq) -> dict[str, Any]:
    updated = apply_combination_matrix(req.layout, req.spec)
    return {"layout": updated.model_dump()}


@router.post("/api/plate-designer/randomize")
def plate_randomize(req: ApplyRandomizeReq) -> dict[str, Any]:
    updated = randomize_plate_treatments(req.layout, req.spec)
    return {"layout": updated.model_dump()}


@router.post("/api/plate-designer/validate")
def plate_validate(req: PlateValidationRequest) -> dict[str, Any]:
    return validate_plate_design(
        req.layout,
        cells_per_well=req.cells_per_well,
        cell_stock_density_per_mL=req.cell_stock_density_per_mL,
        overage_pct=req.overage_pct,
        max_dmso_pct=req.max_dmso_pct,
    )


@router.post("/api/plate-designer/export")
def plate_export(req: ExportWorklistReq):
    if req.adapter == "plate_map_csv":
        data = export_plate_map_csv_bytes(req.layout)
        fname = f"{req.layout.plate_id}_plate_map.csv"
    else:
        data = export_liquid_handler_worklist(req.layout, adapter=req.adapter)
        fname = f"{req.layout.plate_id}_{req.adapter}_worklist.csv"
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/api/plate-designer/save-to-project", status_code=status.HTTP_201_CREATED)
def plate_save_to_project(req: SavePlateMapToProjectRequest, request: Request) -> dict[str, Any]:
    repo = request.app.state.repo
    if not repo.get_project(req.project_id):
        raise HTTPException(status_code=404, detail="Project not found.")
    csv_bytes = export_plate_map_csv_bytes(req.layout)
    if len(csv_bytes.splitlines()) <= 1:
        raise HTTPException(status_code=400, detail="Plate layout has no assigned wells to save.")
    ds = commit_dataset(
        repo,
        project_id=req.project_id,
        experiment_id=req.experiment_id or None,
        raw_bytes=csv_bytes,
        filename=f"{req.layout.plate_id}_designed_plate_map.csv",
        dataset_name=req.dataset_name.strip() or f"{req.layout.plate_id} Plate Map (Designed)",
        dataset_type="plate_map",
    )
    return {"dataset": ds}


# --- Phase 2B: Laboratory Calculator ---
@router.post("/api/lab-calculator/{calc_type}")
def run_lab_calculator(calc_type: str, body: dict[str, Any]) -> dict[str, Any]:
    try:
        if calc_type == "molarity":
            return calc_molarity(**body)
        if calc_type == "serial_dilution":
            return calc_serial_dilution(**body)
        if calc_type == "cell_seeding":
            return calc_cell_seeding(**body)
        if calc_type == "doubling_time":
            return calc_doubling_time(**body)
        if calc_type == "master_mix":
            return calc_master_mix(**body)
        if calc_type == "antibody_dilution":
            return calc_antibody_dilution(**body)
        if calc_type == "compound_dispensing":
            return calc_compound_dispensing(**body)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise HTTPException(status_code=404, detail=f"Unknown calculator type: {calc_type}")


# --- Phase 3A: Drug Combination and Synergy Analyzer ---
class RunSynergyRequest(BaseModel):
    project_id: str | None = None
    experiment_id: str | None = None
    dataset_id: str
    run_name: str = "Drug Combination Synergy Analysis"
    config: SynergyConfig = Field(default_factory=SynergyConfig)


@router.post("/api/synergy/load-example", status_code=status.HTTP_201_CREATED)
def synergy_load_example(request: Request) -> dict[str, Any]:
    repo = request.app.state.repo
    df = generate_synthetic_synergy_dataset()
    csv_bytes = df.to_csv(index=False).encode("utf-8")

    project = repo.create_project(
        name="DDR Drug Combination & Synergy Study (Synthetic)",
        code="SYN-EX01",
        description="Deterministic 3-replicate combination matrices covering Synergistic (Olaparib+ATRi), Additive (Sham), and Antagonistic (CDK4/6i+Paclitaxel) pairs.",
        lead_scientist="OncoLab Demo Scientist",
    )
    exp = repo.create_experiment(
        project_id=project["id"],
        code="EXP-SYN-01",
        name="6×6 Checkerboard Viability Synergy Panel",
        assay_type="CellTiter-Glo Combination Matrix",
        endpoint="Percent Viability",
        cell_line="MDA-MB-231; MCF-7",
    )
    ds = commit_dataset(
        repo,
        project_id=project["id"],
        experiment_id=exp["id"],
        raw_bytes=csv_bytes,
        filename="synthetic_synergy_matrices.csv",
        dataset_name="6×6 Drug Combination Matrices (3 Pairs × 3 Reps)",
        dataset_type="assay_data",
    )
    cfg = SynergyConfig(response_mode="viability_pct")
    results = analyze_drug_combination(df, cfg)
    run_id = new_id("run")
    run_dir = repo.project_root(project["id"]) / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    rpath = run_dir / "results.json"
    rpath.write_text(json.dumps(results), encoding="utf-8")

    run_rec = repo.create_analysis_run(
        run_id=run_id,
        project_id=project["id"],
        experiment_id=exp["id"],
        module_id="drug_synergy",
        module_version="0.3.0",
        name="Baseline HSA / Bliss / Loewe / ZIP Synergy Analysis",
        status="completed",
        input_dataset_id=ds["id"],
        input_checksums={ds["original_filename"]: ds["sha256_checksum"]},
        parameters=cfg.model_dump(),
        normalization_method=cfg.response_mode,
        excluded_observations=[],
        warnings=[],
        summary_metrics={"n_pairs": len(results["pairs"])},
        results_path=rpath,
        output_files=[],
    )
    return {"project": project, "experiment": exp, "dataset": ds, "run": run_rec, "results": results}


@router.post("/api/synergy/run")
def synergy_run(req: RunSynergyRequest, request: Request) -> dict[str, Any]:
    repo = request.app.state.repo
    settings_store = request.app.state.settings_store
    ds = repo.get_dataset(req.dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    validate_safe_path(ds["parquet_path"], settings_store.get().allowed_roots)
    df = pl.read_parquet(ds["parquet_path"]).to_pandas()
    try:
        results = analyze_drug_combination(df, req.config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    pid = req.project_id or ds["project_id"]
    run_id = new_id("run")
    run_dir = repo.project_root(pid) / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    rpath = run_dir / "results.json"
    rpath.write_text(json.dumps(results), encoding="utf-8")

    run_rec = repo.create_analysis_run(
        run_id=run_id,
        project_id=pid,
        experiment_id=req.experiment_id or ds.get("experiment_id"),
        module_id="drug_synergy",
        module_version="0.3.0",
        name=req.run_name,
        status="completed",
        input_dataset_id=ds["id"],
        input_checksums={ds["original_filename"]: ds["sha256_checksum"]},
        parameters=req.config.model_dump(),
        normalization_method=req.config.response_mode,
        excluded_observations=[],
        warnings=[],
        summary_metrics={"n_pairs": len(results["pairs"])},
        results_path=rpath,
        output_files=[],
    )
    return {"run": run_rec, "results": results}


# --- Phase 3B: Cross-Plate Longitudinal Assay QC ---
class RunAssayQCRequest(BaseModel):
    dataset_id: str
    subtract_blank: bool = True


@router.post("/api/assay-qc/analyze")
def assay_qc_analyze(req: RunAssayQCRequest, request: Request) -> dict[str, Any]:
    repo = request.app.state.repo
    settings_store = request.app.state.settings_store
    ds = repo.get_dataset(req.dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    validate_safe_path(ds["parquet_path"], settings_store.get().allowed_roots)
    df = pl.read_parquet(ds["parquet_path"]).to_pandas()
    try:
        return analyze_cross_plate_qc(df, ds.get("mapping", {}), subtract_blank=req.subtract_blank)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Phase 4: Single-Cell Phenotyping Studio ---
class RunSingleCellRequest(BaseModel):
    project_id: str | None = None
    experiment_id: str | None = None
    dataset_id: str
    run_name: str = "Single-Cell Phenotyping Run"
    config: SingleCellConfig = Field(default_factory=SingleCellConfig)


@router.post("/api/single-cell/load-example", status_code=status.HTTP_201_CREATED)
def single_cell_load_example(request: Request) -> dict[str, Any]:
    repo = request.app.state.repo
    sc_pl = generate_synthetic_single_cell_dataset(n_cells_per_well=220)
    buf = io.BytesIO()
    sc_pl.write_parquet(buf, compression="zstd")

    project = repo.create_project(
        name="HCI Single-Cell Cell-Cycle & DDR Phenotyping (Synthetic)",
        code="HCI-SC01",
        description="Synthetic 5,280-cell high-content imaging dataset (3 bio reps × 8 ATRi doses + DMSO) with DNA content, EdU, γH2AX, and nuclear morphology.",
        lead_scientist="OncoLab Demo Scientist",
    )
    exp = repo.create_experiment(
        project_id=project["id"],
        code="EXP-HCI-01",
        name="MDA-MB-231 ATRi Single-Cell Cell-Cycle & Apoptosis Assay",
        assay_type="High-Content Imaging Single-Cell",
        endpoint="DNA / EdU / γH2AX",
        cell_line="MDA-MB-231",
    )
    ds = commit_dataset(
        repo,
        project_id=project["id"],
        experiment_id=exp["id"],
        raw_bytes=buf.getvalue(),
        filename="synthetic_hci_single_cell.parquet",
        dataset_name="HCI Single-Cell Feature Table (5,280 cells)",
        dataset_type="assay_data",
    )
    cfg = SingleCellConfig(
        embedding_method="pca",
        clustering_method="kmeans",
        n_clusters=4,
        pharmacology_target="pct_sub_g1",
    )
    results = analyze_single_cell_dataset(sc_pl.to_pandas(), cfg)
    run_id = new_id("run")
    run_dir = repo.project_root(project["id"]) / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    rpath = run_dir / "results.json"
    rpath.write_text(json.dumps(results), encoding="utf-8")

    run_rec = repo.create_analysis_run(
        run_id=run_id,
        project_id=project["id"],
        experiment_id=exp["id"],
        module_id="single_cell_phenotyping",
        module_version="0.4.0",
        name="Baseline PCA + Cell-Cycle + Sub-G1 Pharmacology",
        status="completed",
        input_dataset_id=ds["id"],
        input_checksums={ds["original_filename"]: ds["sha256_checksum"]},
        parameters=cfg.model_dump(),
        normalization_method="vehicle_z_score",
        excluded_observations=[],
        warnings=[],
        summary_metrics={
            "total_cells": results["total_cells"],
            "silhouette": results["clustering"]["silhouette_score"],
        },
        results_path=rpath,
        output_files=[],
    )
    return {"project": project, "experiment": exp, "dataset": ds, "run": run_rec, "results": results}


@router.post("/api/single-cell/run")
def single_cell_run(req: RunSingleCellRequest, request: Request) -> dict[str, Any]:
    repo = request.app.state.repo
    settings_store = request.app.state.settings_store
    ds = repo.get_dataset(req.dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    validate_safe_path(ds["parquet_path"], settings_store.get().allowed_roots)
    df = pl.read_parquet(ds["parquet_path"]).to_pandas()
    try:
        results = analyze_single_cell_dataset(df, req.config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    pid = req.project_id or ds["project_id"]
    run_id = new_id("run")
    run_dir = repo.project_root(pid) / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    rpath = run_dir / "results.json"
    rpath.write_text(json.dumps(results), encoding="utf-8")

    run_rec = repo.create_analysis_run(
        run_id=run_id,
        project_id=pid,
        experiment_id=req.experiment_id or ds.get("experiment_id"),
        module_id="single_cell_phenotyping",
        module_version="0.4.0",
        name=req.run_name,
        status="completed",
        input_dataset_id=ds["id"],
        input_checksums={ds["original_filename"]: ds["sha256_checksum"]},
        parameters=req.config.model_dump(),
        normalization_method="vehicle_z_score",
        excluded_observations=[],
        warnings=[],
        summary_metrics={
            "total_cells": results["total_cells"],
            "silhouette": results["clustering"]["silhouette_score"],
        },
        results_path=rpath,
        output_files=[],
    )
    return {"run": run_rec, "results": results}
