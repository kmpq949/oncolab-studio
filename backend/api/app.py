"""FastAPI local-first application factory and REST API for OncoLab Studio v0.1.0."""

from __future__ import annotations

import json
import logging
import os
import platform
from pathlib import Path
from typing import Any

import polars as pl
import psutil
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import __release_name__, __version__
from backend.ai.provider import get_ai_status
from backend.api.routes_modules import router as modules_router
from backend.api.routes_phase9 import router as phase9_router
from backend.api.routes_phases5_to_8 import router as phases5_to_8_router
from backend.core.config import REPO_ROOT, SettingsStore
from backend.core.logging_utils import configure_logging, get_recent_logs
from backend.core.security import (
    LOCALHOST_ORIGIN_RE,
    LocalSecurityMiddleware,
    validate_safe_path,
    validate_upload_filename,
)
from backend.data_import.engine import (
    INSTRUMENT_ADAPTERS,
    STANDARD_ROLES,
    commit_dataset,
    merge_assay_and_plate_map,
    preview_upload,
    query_dataset_page,
    validate_mapped_dataframe,
)
from backend.jobs.manager import JobContext, JobManager
from backend.modules.pharmacology.exports import (
    export_excel_workbook,
    export_methods_markdown,
    export_metrics_csv,
    export_normalized_parquet,
    export_publication_figure,
    export_reproducible_config_json,
)
from backend.modules.pharmacology.models import ExcludedObservation, PharmacologyConfig
from backend.modules.pharmacology.pipeline import run_pharmacology_analysis
from backend.modules.registry import ModuleRegistry
from backend.projects.database import ProjectRepository, new_id
from examples.generate_example_dataset import generate_example_files

logger = logging.getLogger("oncolab.api")


# --- Request schemas ---
class CreateProjectRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    code: str = ""
    description: str = ""
    lead_scientist: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class CreateStudyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    code: str = ""
    description: str = ""


class CreateExperimentRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    study_id: str | None = None
    code: str = ""
    experiment_date: str = ""
    scientist: str = ""
    cell_line: str = ""
    tissue_origin: str = ""
    genotype: str = ""
    passage_number: str = ""
    assay_type: str = "CellTiter-Glo"
    endpoint: str = "Viability"
    instrument: str = ""
    reagent_lot: str = ""
    notes: str = ""
    custom_metadata: dict[str, Any] = Field(default_factory=dict)


class UpdateMappingRequest(BaseModel):
    mapping: dict[str, str | None]
    default_unit: str = "uM"


class MergePlateMapRequest(BaseModel):
    assay_dataset_id: str
    plate_map_dataset_id: str
    merged_name: str = ""
    default_unit: str = "uM"


class SaveTemplateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    adapter_id: str = "generic_tabular"
    description: str = ""
    column_mapping: dict[str, str | None] = Field(default_factory=dict)
    options: dict[str, Any] = Field(default_factory=dict)


class RunPharmacologyRequest(BaseModel):
    project_id: str
    experiment_id: str | None = None
    dataset_id: str
    run_name: str = "Pharmacology Analysis"
    config: PharmacologyConfig = Field(default_factory=PharmacologyConfig)
    run_async: bool = False
    parent_run_id: str = ""


class ApproveOutliersRequest(BaseModel):
    excluded_observations: list[ExcludedObservation]
    run_name: str = ""


class FigureExportRequest(BaseModel):
    fmt: str = "svg"  # svg | pdf | png | tiff
    dpi: int = Field(default=300, ge=72, le=1200)
    title: str = "Dose-Response Curves — OncoLab Studio"
    width_in: float = Field(default=8.0, ge=3.0, le=20.0)
    height_in: float = Field(default=5.2, ge=2.5, le=16.0)
    series_ids: list[str] | None = None


def create_app(data_dir: Path | None = None) -> FastAPI:
    """Create configured FastAPI instance with local-first security and full Phase 0 + Phase 1 routes."""
    settings_store = SettingsStore(data_dir=data_dir)
    settings = settings_store.get()
    configure_logging(settings_store.logs_dir)
    repo = ProjectRepository(settings_store.db_path, settings_store.projects_dir)
    job_manager = JobManager(repo, max_workers=settings.max_workers)
    module_registry = ModuleRegistry()

    app = FastAPI(
        title=__release_name__,
        version=__version__,
        description="Local-first quantitative in vitro oncology research platform (Research Use Only).",
    )

    app.state.settings_store = settings_store
    app.state.repo = repo
    app.state.job_manager = job_manager
    app.state.module_registry = module_registry

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=LOCALHOST_ORIGIN_RE.pattern,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(LocalSecurityMiddleware, get_auth_token=lambda: settings_store.auth_token)
    app.include_router(modules_router)
    app.include_router(phases5_to_8_router)
    app.include_router(phase9_router)

    def _execute_pharmacology(
        req: RunPharmacologyRequest,
        ctx: JobContext | None = None,
    ) -> dict[str, Any]:
        ds = repo.get_dataset(req.dataset_id)
        if not ds:
            raise ValueError(f"Dataset not found: {req.dataset_id}")
        validate_safe_path(ds["parquet_path"], settings_store.get().allowed_roots)
        df = pl.read_parquet(ds["parquet_path"]).to_pandas()
        mapping = ds.get("mapping", {})

        def _cb(pct: float, stage: str) -> None:
            if ctx is not None:
                ctx.update(pct, stage)

        results = run_pharmacology_analysis(df, mapping, req.config, progress_cb=_cb)
        run_id = new_id("run")
        run_dir = repo.project_root(req.project_id) / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        results_path = run_dir / "results.json"
        results_path.write_text(json.dumps(results), encoding="utf-8")

        summary_metrics = {
            "n_curves": len(results["curves"]),
            "n_converged": sum(1 for c in results["curves"] if c["fit"]["converged"]),
            "qc_status": results["qc_summary"]["overall_status"],
            "n_plates": len(results["qc_summary"]["plates"]),
            "n_candidate_outliers": len(results["qc_summary"]["candidate_outliers"]),
        }

        run_record = repo.create_analysis_run(
            run_id=run_id,
            project_id=req.project_id,
            experiment_id=req.experiment_id or ds.get("experiment_id"),
            module_id="universal_pharmacology",
            module_version="0.1.0",
            name=req.run_name.strip() or "Pharmacology Analysis",
            status="completed",
            input_dataset_id=ds["id"],
            input_checksums={ds["original_filename"]: ds["sha256_checksum"]},
            parameters=req.config.model_dump(),
            normalization_method=req.config.normalization_method,
            excluded_observations=[e.model_dump() for e in req.config.excluded_observations],
            warnings=results["warnings"],
            summary_metrics=summary_metrics,
            results_path=results_path,
            output_files=[],
            parent_run_id=req.parent_run_id,
        )
        return {"run": run_record, "results": results}

    # --- System & Health ---
    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "release_name": __release_name__,
            "research_use_only": True,
            "ai_enabled": settings_store.get().ai.enabled,
        }

    @app.get("/api/system/info")
    def system_info() -> dict[str, Any]:
        st = settings_store.get()
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(str(settings_store.data_dir))
        return {
            "software_version": __version__,
            "release_name": __release_name__,
            "research_use_only": True,
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "cpu_count": os.cpu_count() or 1,
            "configured_workers": job_manager.max_workers,
            "memory_total_gb": round(mem.total / (1024**3), 2),
            "memory_available_gb": round(mem.available / (1024**3), 2),
            "memory_percent": mem.percent,
            "disk_free_gb": round(disk.free / (1024**3), 2),
            "data_dir": str(settings_store.data_dir),
            "db_path": str(settings_store.db_path),
            "bind_host": st.host,
            "bind_port": st.port,
            "telemetry_enabled": False,
            "cloud_upload_enabled": False,
            "ai_enabled": st.ai.enabled,
        }

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        return settings_store.get().model_dump()

    @app.put("/api/settings")
    def update_settings(patch: dict[str, Any]) -> dict[str, Any]:
        updated = settings_store.update(patch)
        job_manager.reconfigure_workers(updated.max_workers)
        logger.info("Workstation settings updated")
        return updated.model_dump()

    @app.get("/api/logs")
    def list_logs(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
        return {"entries": get_recent_logs(limit=limit)}

    @app.get("/api/ai/status")
    def ai_status() -> dict[str, Any]:
        return get_ai_status(settings_store.get().ai)

    # --- Module Registry ---
    @app.get("/api/modules")
    def list_modules() -> dict[str, Any]:
        return {"modules": module_registry.list_all()}

    @app.get("/api/workspace/summary")
    def workspace_summary() -> dict[str, Any]:
        summary = repo.get_workspace_summary()
        summary["modules"] = module_registry.list_all()
        return summary

    # --- Projects, Studies, Experiments ---
    @app.get("/api/projects")
    def list_projects() -> dict[str, Any]:
        return {"projects": repo.list_projects()}

    @app.post("/api/projects", status_code=status.HTTP_201_CREATED)
    def create_project(req: CreateProjectRequest) -> dict[str, Any]:
        return {"project": repo.create_project(**req.model_dump())}

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: str) -> dict[str, Any]:
        p = repo.get_project(project_id)
        if not p:
            raise HTTPException(status_code=404, detail="Project not found.")
        return {"project": p}

    @app.post("/api/projects/{project_id}/studies", status_code=status.HTTP_201_CREATED)
    def create_study(project_id: str, req: CreateStudyRequest) -> dict[str, Any]:
        if not repo.get_project(project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        return {"study": repo.create_study(project_id=project_id, **req.model_dump())}

    @app.get("/api/projects/{project_id}/experiments")
    def list_project_experiments(project_id: str) -> dict[str, Any]:
        return {"experiments": repo.list_experiments(project_id=project_id)}

    @app.get("/api/experiments")
    def list_all_experiments() -> dict[str, Any]:
        return {"experiments": repo.list_experiments()}

    @app.post("/api/projects/{project_id}/experiments", status_code=status.HTTP_201_CREATED)
    def create_experiment(project_id: str, req: CreateExperimentRequest) -> dict[str, Any]:
        if not repo.get_project(project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        return {"experiment": repo.create_experiment(project_id=project_id, **req.model_dump())}

    @app.get("/api/experiments/{experiment_id}")
    def get_experiment(experiment_id: str) -> dict[str, Any]:
        exp = repo.get_experiment(experiment_id)
        if not exp:
            raise HTTPException(status_code=404, detail="Experiment not found.")
        return {"experiment": exp}

    @app.patch("/api/experiments/{experiment_id}")
    def patch_experiment(experiment_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        exp = repo.update_experiment(experiment_id, patch)
        if not exp:
            raise HTTPException(status_code=404, detail="Experiment not found.")
        return {"experiment": exp}

    @app.get("/api/projects/{project_id}/export")
    def export_project(project_id: str):
        try:
            archive_path = repo.export_project_archive(project_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return FileResponse(
            path=archive_path,
            filename=archive_path.name,
            media_type="application/zip",
        )

    @app.post("/api/projects/import-archive", status_code=status.HTTP_201_CREATED)
    async def import_project_archive(file: UploadFile = File(...)) -> dict[str, Any]:
        validate_upload_filename(file.filename or "project.zip")
        raw_bytes = await file.read()
        try:
            project = repo.import_project_archive(raw_bytes)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"project": project}

    @app.get("/api/audit")
    def list_audit(project_id: str | None = None, limit: int = 200) -> dict[str, Any]:
        return {"events": repo.list_audit_events(project_id=project_id, limit=limit)}

    # --- Universal Data Import Engine ---
    @app.get("/api/import/adapters")
    def list_import_adapters() -> dict[str, Any]:
        return {"adapters": INSTRUMENT_ADAPTERS, "standard_roles": STANDARD_ROLES}

    @app.post("/api/import/preview")
    async def import_preview(
        file: UploadFile = File(...),
        sheet_name: str | None = Form(default=None),
        delimiter: str | None = Form(default=None),
        adapter_id: str = Form(default="generic_tabular"),
        default_unit: str = Form(default="uM"),
    ) -> dict[str, Any]:
        clean_name = validate_upload_filename(file.filename or "upload.csv")
        raw_bytes = await file.read()
        max_bytes = settings_store.get().max_upload_mb * 1024 * 1024
        if len(raw_bytes) > max_bytes:
            raise HTTPException(status_code=413, detail="Uploaded file exceeds configured maximum size.")
        try:
            return preview_upload(
                raw_bytes,
                clean_name,
                sheet_name=sheet_name or None,
                delimiter=delimiter or None,
                adapter_id=adapter_id,
                default_unit=default_unit,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Failed to parse file: {exc}") from exc

    @app.post("/api/import/commit", status_code=status.HTTP_201_CREATED)
    async def import_commit(
        file: UploadFile = File(...),
        project_id: str = Form(...),
        experiment_id: str | None = Form(default=None),
        dataset_name: str = Form(default=""),
        dataset_type: str = Form(default="assay_data"),
        adapter_id: str = Form(default="generic_tabular"),
        sheet_name: str | None = Form(default=None),
        delimiter: str | None = Form(default=None),
        mapping_json: str = Form(default="{}"),
        default_unit: str = Form(default="uM"),
    ) -> dict[str, Any]:
        if not repo.get_project(project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        clean_name = validate_upload_filename(file.filename or "upload.csv")
        raw_bytes = await file.read()
        try:
            mapping_override = json.loads(mapping_json) if mapping_json.strip() else None
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid mapping_json: {exc}") from exc
        try:
            ds = commit_dataset(
                repo,
                project_id=project_id,
                experiment_id=experiment_id or None,
                raw_bytes=raw_bytes,
                filename=clean_name,
                dataset_name=dataset_name,
                dataset_type=dataset_type,
                adapter_id=adapter_id,
                sheet_name=sheet_name or None,
                delimiter=delimiter or None,
                mapping_override=mapping_override,
                default_unit=default_unit,
            )
            return {"dataset": ds}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Import commit failed: {exc}") from exc

    @app.post("/api/import/merge-plate-map", status_code=status.HTTP_201_CREATED)
    def import_merge_plate_map(req: MergePlateMapRequest) -> dict[str, Any]:
        try:
            ds = merge_assay_and_plate_map(
                repo,
                assay_dataset_id=req.assay_dataset_id,
                plate_map_dataset_id=req.plate_map_dataset_id,
                merged_name=req.merged_name,
                default_unit=req.default_unit,
            )
            return {"dataset": ds}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/import/templates")
    def list_templates() -> dict[str, Any]:
        return {"templates": repo.list_import_templates()}

    @app.post("/api/import/templates", status_code=status.HTTP_201_CREATED)
    def save_template(req: SaveTemplateRequest) -> dict[str, Any]:
        return {"template": repo.save_import_template(**req.model_dump())}

    @app.get("/api/datasets")
    def list_datasets(project_id: str | None = None, experiment_id: str | None = None) -> dict[str, Any]:
        return {"datasets": repo.list_datasets(project_id=project_id, experiment_id=experiment_id)}

    @app.get("/api/datasets/{dataset_id}")
    def get_dataset(dataset_id: str) -> dict[str, Any]:
        ds = repo.get_dataset(dataset_id)
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found.")
        return {"dataset": ds}

    @app.put("/api/datasets/{dataset_id}/mapping")
    def update_dataset_mapping(dataset_id: str, req: UpdateMappingRequest) -> dict[str, Any]:
        ds = repo.get_dataset(dataset_id)
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found.")
        validate_safe_path(ds["parquet_path"], settings_store.get().allowed_roots)
        df = pl.read_parquet(ds["parquet_path"]).to_pandas()
        clean_df = df.drop(columns=[c for c in ("_row_id", "_norm_well") if c in df.columns])
        validation = validate_mapped_dataframe(clean_df, req.mapping, default_unit=req.default_unit)
        updated = repo.update_dataset_mapping(dataset_id, req.mapping, validation)
        return {"dataset": updated}

    @app.get("/api/datasets/{dataset_id}/rows")
    def get_dataset_rows(
        dataset_id: str,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=100, ge=1, le=1000),
        search: str = Query(default=""),
        sort_by: str | None = Query(default=None),
        sort_dir: str = Query(default="asc"),
    ) -> dict[str, Any]:
        ds = repo.get_dataset(dataset_id)
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found.")
        validate_safe_path(ds["parquet_path"], settings_store.get().allowed_roots)
        return query_dataset_page(
            ds["parquet_path"],
            offset=offset,
            limit=limit,
            search=search,
            sort_by=sort_by,
            sort_dir=sort_dir,
        )

    # --- Safe local file inspection (demonstrating path traversal boundary) ---
    @app.get("/api/files/inspect")
    def inspect_local_file(path: str = Query(...)) -> dict[str, Any]:
        safe = validate_safe_path(path, settings_store.get().allowed_roots)
        if not safe.exists():
            raise HTTPException(status_code=404, detail="File not found.")
        return {
            "path": str(safe),
            "name": safe.name,
            "is_file": safe.is_file(),
            "size_bytes": safe.stat().st_size if safe.is_file() else 0,
        }

    # --- Module 1: Universal Pharmacology Analyzer ---
    @app.post("/api/pharmacology/load-example", status_code=status.HTTP_201_CREATED)
    def load_example_workflow() -> dict[str, Any]:
        """One-click loader creating a complete synthetic oncology project, experiment, assay + plate map merge, and baseline analysis run."""
        ex_dir = REPO_ROOT / "examples"
        assay_path = ex_dir / "oncology_ctg_assay_data.csv"
        pm_path = ex_dir / "oncology_plate_map.csv"
        if not assay_path.exists() or not pm_path.exists():
            generate_example_files(ex_dir)

        project = repo.create_project(
            name="PARP & DDR Oncology In Vitro Screen (Synthetic Example)",
            code="ONC-EX01",
            description=(
                "Deterministic synthetic 72h CellTiter-Glo oncology screening study comparing MDA-MB-231 (TP53-mut/KRAS-G13D) "
                "and MCF-7 (ER+/PIK3CA-E545K) across 3 biological replicates with T0, Blank, DMSO, and Staurosporine controls."
            ),
            lead_scientist="OncoLab Demo Scientist",
        )
        study = repo.create_study(
            project_id=project["id"],
            code="STD-CTG72",
            name="72h Proliferation & Growth-Rate Profiling",
            description="Multi-model viability and Hafner GR50 / NCI-60 GI50 profiling.",
        )
        experiment = repo.create_experiment(
            project_id=project["id"],
            study_id=study["id"],
            code="EXP-CTG-001",
            name="MDA-MB-231 vs MCF-7 72h CellTiter-Glo Panel",
            experiment_date="2026-11-15",
            scientist="OncoLab Demo Scientist",
            cell_line="MDA-MB-231; MCF-7",
            tissue_origin="Breast Adenocarcinoma",
            genotype="TP53-mut / PIK3CA-E545K",
            passage_number="P14–P18",
            assay_type="CellTiter-Glo",
            endpoint="Luminescence (RLU)",
            instrument="EnVision / PHERAstar (Synthetic)",
            reagent_lot="CTG-SYN-2026A",
            notes="Includes Day-0 T0 baseline controls for valid GI50, TGI, LC50, Gmax, GR50, GRmax, GRinf, and GEC50.",
        )

        assay_ds = commit_dataset(
            repo,
            project_id=project["id"],
            experiment_id=experiment["id"],
            raw_bytes=assay_path.read_bytes(),
            filename=assay_path.name,
            dataset_name="CTG 72h Raw Luminescence (6 Plates)",
            dataset_type="assay_data",
        )
        pm_ds = commit_dataset(
            repo,
            project_id=project["id"],
            experiment_id=experiment["id"],
            raw_bytes=pm_path.read_bytes(),
            filename=pm_path.name,
            dataset_name="96-Well Experimental Plate Map",
            dataset_type="plate_map",
        )
        merged_ds = merge_assay_and_plate_map(
            repo,
            assay_dataset_id=assay_ds["id"],
            plate_map_dataset_id=pm_ds["id"],
            merged_name="CTG 72h Merged Dataset",
        )
        run_req = RunPharmacologyRequest(
            project_id=project["id"],
            experiment_id=experiment["id"],
            dataset_id=merged_ds["id"],
            run_name="Baseline 4PL Viability & GR/GI Analysis",
            config=PharmacologyConfig(
                normalization_method="percent_viability",
                subtract_blank=True,
                plate_specific_normalization=True,
                model_type="4pl",
                display_unit="uM",
                bootstrap_n=60,
            ),
        )
        executed = _execute_pharmacology(run_req)
        return {
            "project": repo.get_project(project["id"]),
            "experiment": repo.get_experiment(experiment["id"]),
            "assay_dataset": assay_ds,
            "plate_map_dataset": pm_ds,
            "merged_dataset": merged_ds,
            "run": executed["run"],
            "results": executed["results"],
        }

    @app.post("/api/pharmacology/run")
    def run_pharmacology(req: RunPharmacologyRequest) -> dict[str, Any]:
        if not repo.get_project(req.project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        ds = repo.get_dataset(req.dataset_id)
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found.")

        if req.run_async:
            cache_key = job_manager.make_cache_key(
                "pharmacology",
                {
                    "sha256": ds["sha256_checksum"],
                    "mapping": ds["mapping"],
                    "config": req.config.model_dump(),
                    "run_name": req.run_name,
                },
            )
            job = job_manager.submit(
                "universal_pharmacology",
                {"project_id": req.project_id, "dataset_id": req.dataset_id, "run_name": req.run_name},
                lambda ctx: _execute_pharmacology(req, ctx=ctx),
                cache_key=cache_key,
            )
            return {"mode": "async", "job": job}

        try:
            executed = _execute_pharmacology(req)
            return {"mode": "sync", **executed}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/pharmacology/runs")
    def list_runs(project_id: str | None = None, experiment_id: str | None = None) -> dict[str, Any]:
        return {"runs": repo.list_analysis_runs(project_id=project_id, experiment_id=experiment_id)}

    @app.get("/api/pharmacology/runs/{run_id}")
    def get_run(run_id: str) -> dict[str, Any]:
        run = repo.get_analysis_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Analysis run not found.")
        results: dict[str, Any] = {}
        rpath = Path(run["results_path"]) if run.get("results_path") else None
        if rpath and rpath.exists():
            validate_safe_path(rpath, settings_store.get().allowed_roots)
            results = json.loads(rpath.read_text(encoding="utf-8"))
        return {"run": run, "results": results}

    @app.post("/api/pharmacology/runs/{run_id}/reproduce")
    def reproduce_run(run_id: str) -> dict[str, Any]:
        orig = repo.get_analysis_run(run_id)
        if not orig:
            raise HTTPException(status_code=404, detail="Original analysis run not found.")
        if not orig.get("input_dataset_id"):
            raise HTTPException(status_code=400, detail="Original run has no linked input dataset.")
        cfg = PharmacologyConfig.model_validate(orig.get("parameters", {}))
        req = RunPharmacologyRequest(
            project_id=orig["project_id"],
            experiment_id=orig.get("experiment_id"),
            dataset_id=orig["input_dataset_id"],
            run_name=f"{orig['name']} (Reproduced)",
            config=cfg,
            parent_run_id=orig["id"],
        )
        executed = _execute_pharmacology(req)
        return {"original_run_id": orig["id"], **executed}

    @app.post("/api/pharmacology/runs/{run_id}/outliers")
    def apply_user_approved_outliers(run_id: str, req: ApproveOutliersRequest) -> dict[str, Any]:
        orig = repo.get_analysis_run(run_id)
        if not orig:
            raise HTTPException(status_code=404, detail="Analysis run not found.")
        if not orig.get("input_dataset_id"):
            raise HTTPException(status_code=400, detail="Run has no input dataset.")
        cfg_dict = dict(orig.get("parameters", {}))
        approved = [e for e in req.excluded_observations if e.approved_by_user]
        cfg_dict["excluded_observations"] = [e.model_dump() for e in approved]
        cfg = PharmacologyConfig.model_validate(cfg_dict)
        new_req = RunPharmacologyRequest(
            project_id=orig["project_id"],
            experiment_id=orig.get("experiment_id"),
            dataset_id=orig["input_dataset_id"],
            run_name=req.run_name.strip() or f"{orig['name']} ({len(approved)} outlier(s) excluded)",
            config=cfg,
            parent_run_id=orig["id"],
        )
        executed = _execute_pharmacology(new_req)
        repo.log_audit(
            "outliers_approved_by_user",
            project_id=orig["project_id"],
            experiment_id=orig.get("experiment_id"),
            analysis_run_id=executed["run"]["id"],
            details={"parent_run_id": orig["id"], "excluded": [e.model_dump() for e in approved]},
        )
        return executed

    @app.get("/api/pharmacology/runs/{run_id}/export/{fmt}")
    def export_run_data(run_id: str, fmt: str):
        run = repo.get_analysis_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Analysis run not found.")
        rpath = Path(run["results_path"])
        validate_safe_path(rpath, settings_store.get().allowed_roots)
        results = json.loads(rpath.read_text(encoding="utf-8"))
        exp_dir = rpath.parent / "exports"
        exp_dir.mkdir(parents=True, exist_ok=True)
        fmt_l = fmt.lower()

        if fmt_l == "xlsx":
            out = export_excel_workbook(run, results, exp_dir / f"{run_id}_pharmacology.xlsx")
            media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        elif fmt_l == "csv":
            out = export_metrics_csv(results, exp_dir / f"{run_id}_metrics.csv")
            media = "text/csv"
        elif fmt_l == "parquet":
            out = export_normalized_parquet(results, exp_dir / f"{run_id}_normalized.parquet")
            media = "application/octet-stream"
        elif fmt_l == "json":
            out = export_reproducible_config_json(run, results, exp_dir / f"{run_id}_manifest.json")
            media = "application/json"
        elif fmt_l == "methods":
            out = export_methods_markdown(run, results, exp_dir / f"{run_id}_methods.md")
            media = "text/markdown"
        elif fmt_l in {"svg", "pdf", "png", "tiff"}:
            out = export_publication_figure(results, exp_dir / f"{run_id}_figure.{fmt_l}", fmt=fmt_l)
            media_map = {
                "svg": "image/svg+xml",
                "pdf": "application/pdf",
                "png": "image/png",
                "tiff": "image/tiff",
            }
            media = media_map[fmt_l]
        else:
            raise HTTPException(
                status_code=400,
                detail="Unsupported export format. Supported: xlsx, csv, parquet, json, methods, svg, pdf, png, tiff.",
            )
        return FileResponse(path=out, filename=out.name, media_type=media)

    @app.post("/api/pharmacology/runs/{run_id}/export-figure")
    def export_custom_figure(run_id: str, req: FigureExportRequest):
        run = repo.get_analysis_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Analysis run not found.")
        rpath = Path(run["results_path"])
        validate_safe_path(rpath, settings_store.get().allowed_roots)
        results = json.loads(rpath.read_text(encoding="utf-8"))
        exp_dir = rpath.parent / "exports"
        fmt_l = req.fmt.lower()
        if fmt_l not in {"svg", "pdf", "png", "tiff"}:
            raise HTTPException(status_code=400, detail="Format must be svg, pdf, png, or tiff.")
        out = export_publication_figure(
            results,
            exp_dir / f"{run_id}_custom_{req.dpi}dpi.{fmt_l}",
            fmt=fmt_l,
            dpi=req.dpi,
            title=req.title,
            width_in=req.width_in,
            height_in=req.height_in,
            series_ids=req.series_ids,
        )
        media_map = {
            "svg": "image/svg+xml",
            "pdf": "application/pdf",
            "png": "image/png",
            "tiff": "image/tiff",
        }
        return FileResponse(path=out, filename=out.name, media_type=media_map[fmt_l])

    # --- Background Jobs ---
    @app.get("/api/jobs")
    def list_jobs(limit: int = 50) -> dict[str, Any]:
        return {"jobs": repo.list_jobs(limit=limit)}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        j = repo.get_job(job_id)
        if not j:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"job": j}

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str) -> dict[str, Any]:
        j = job_manager.cancel(job_id)
        if not j:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"job": j}

    # --- Static Frontend Hosting (for local production launch) ---
    dist_dir = REPO_ROOT / "frontend" / "dist"
    if (dist_dir / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(dist_dir / "assets")), name="assets")

    @app.get("/", include_in_schema=False)
    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str = ""):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        index_html = dist_dir / "index.html"
        if index_html.exists():
            return FileResponse(index_html)
        return HTMLResponse(
            "<h2>OncoLab Studio Backend Active</h2>"
            "<p>Frontend bundle not built yet. Run <code>npm --prefix frontend run build</code> "
            "or start Vite dev server.</p>"
        )

    return app


app = create_app()
