"""Modular FastAPI routes for Phases 5–8:
- Phase 5: Organoid Intelligence
- Phase 6A: Microscopy Image Analysis
- Phase 6B: ELISpot Analyzer (SpotSight EVOS M7000 compatible)
- Phase 7: Scientific Intelligence (AI Assistant, Experimental Plan Structurer, MOA Explorer, Troubleshooter)
- Phase 8A: Scientific Figure Studio (multi-panel SVG/PDF/PNG/TIFF)
- Phase 8B: Report Builder (ELN HTML/DOCX/PDF/XLSX/Markdown)
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import Any

import numpy as np
import tifffile
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel, Field

from backend.core.security import validate_safe_path, validate_upload_filename
from backend.modules.elispot.engine import (
    ELISpotConfig,
    ManualSpotEdit,
    analyze_elispot_well_image,
    parse_elispot_filename_well,
    run_synthetic_elispot_plate,
)
from backend.modules.figure_studio.engine import FigureComposeConfig, compose_multipanel_figure
from backend.modules.intelligence.engine import (
    explain_analysis_run,
    explore_moa_across_runs,
    structure_experimental_plan,
    troubleshoot_experiment,
)
from backend.modules.microscopy.engine import (
    MicroscopyConfig,
    analyze_microscopy_stack,
    generate_synthetic_microscopy_zstack,
    parse_ome_tiff_bytes,
)
from backend.modules.organoid.engine import (
    OrganoidConfig,
    run_synthetic_organoid_study,
    segment_organoid_image,
)
from backend.modules.report_builder.engine import ReportRequestConfig, build_scientific_report
from backend.projects.database import new_id

router = APIRouter()


def _load_run_with_results(request: Request, run_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    repo = request.app.state.repo
    settings_store = request.app.state.settings_store
    rec = repo.get_analysis_run(run_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Analysis run not found: {run_id}")
    rpath = Path(rec["results_path"])
    validate_safe_path(rpath, settings_store.get().allowed_roots)
    if not rpath.exists():
        raise HTTPException(status_code=404, detail="Stored results file is missing on disk.")
    return rec, json.loads(rpath.read_text(encoding="utf-8"))


def _load_runs_collection(
    request: Request,
    *,
    project_id: str | None = None,
    run_ids: list[str] | None = None,
    limit: int = 12,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    repo = request.app.state.repo
    settings_store = request.app.state.settings_store
    if run_ids:
        records = [r for rid in run_ids if (r := repo.get_analysis_run(rid)) is not None]
    else:
        records = repo.list_analysis_runs(project_id=project_id)[:limit]
    loaded: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for rec in records:
        rpath = Path(rec["results_path"])
        try:
            validate_safe_path(rpath, settings_store.get().allowed_roots)
            if rpath.exists():
                loaded.append((rec, json.loads(rpath.read_text(encoding="utf-8"))))
        except Exception:
            continue
    return loaded


def _save_module_run(
    request: Request,
    *,
    project_name: str,
    project_code: str,
    project_desc: str,
    experiment_name: str,
    assay_type: str,
    endpoint: str,
    cell_line: str,
    module_id: str,
    module_version: str,
    run_name: str,
    parameters: dict[str, Any],
    results: dict[str, Any],
    summary_metrics: dict[str, Any],
    checksums: dict[str, str] | None = None,
    excluded_observations: list[dict[str, Any]] | None = None,
    project_id: str | None = None,
) -> dict[str, Any]:
    repo = request.app.state.repo
    if project_id and repo.get_project(project_id):
        pid = project_id
        exp_id = None
    else:
        proj = repo.create_project(
            name=project_name,
            code=project_code,
            description=project_desc,
            lead_scientist="OncoLab Scientist",
        )
        exp = repo.create_experiment(
            project_id=proj["id"],
            name=experiment_name,
            assay_type=assay_type,
            endpoint=endpoint,
            cell_line=cell_line,
        )
        pid = proj["id"]
        exp_id = exp["id"]

    run_id = new_id("run")
    run_dir = repo.project_root(pid) / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    rpath = run_dir / "results.json"
    rpath.write_text(json.dumps(results), encoding="utf-8")

    return repo.create_analysis_run(
        run_id=run_id,
        project_id=pid,
        experiment_id=exp_id,
        module_id=module_id,
        module_version=module_version,
        name=run_name,
        status="completed",
        input_dataset_id=None,
        input_checksums=checksums or {"synthetic_generator": hashlib.sha256(module_id.encode()).hexdigest()[:16]},
        parameters=parameters,
        normalization_method=module_id,
        excluded_observations=excluded_observations or [],
        warnings=[],
        summary_metrics=summary_metrics,
        results_path=rpath,
        output_files=[],
    )


def _decode_image_bytes(raw: bytes, filename: str) -> np.ndarray:
    ext = Path(filename).suffix.lower()
    if ext in {".tif", ".tiff"}:
        with tifffile.TiffFile(io.BytesIO(raw)) as tf:
            return tf.asarray()
    with Image.open(io.BytesIO(raw)) as im:
        return np.asarray(im)


# --- Phase 5: Organoid Intelligence ---
class OrganoidSyntheticReq(BaseModel):
    config: OrganoidConfig = Field(default_factory=OrganoidConfig)
    seed: int = 2026
    project_id: str | None = None


@router.post("/api/organoid/run-synthetic", status_code=status.HTTP_201_CREATED)
def organoid_run_synthetic(req: OrganoidSyntheticReq, request: Request) -> dict[str, Any]:
    results = run_synthetic_organoid_study(config=req.config, seed=req.seed)
    run_rec = _save_module_run(
        request,
        project_name="PDO-CRC-014 3D Organoid Pharmacology (Synthetic)",
        project_code="ORG-05",
        project_desc="Multi-dose 3D patient-derived organoid segmentation, lumen/fragmentation morphology, live/dead viability, and CTG-3D correlation.",
        experiment_name="ONC-101 ATRi 120h Organoid Screen",
        assay_type="3D Organoid High-Content Imaging + CTG 3D",
        endpoint="Image Viability & Organoid Diameter",
        cell_line="PDO-CRC-014 (Organoid)",
        module_id="organoid_intelligence",
        module_version="0.5.0",
        run_name="PDO-CRC-014 Organoid Segmentation & CTG-3D Correlation",
        parameters=req.config.model_dump(),
        results=results,
        summary_metrics={
            "image_viability_ic50": results["pharmacology"]["image_viability_ic50"],
            "diameter_ic50": results["pharmacology"]["diameter_ic50"],
            "ctg3d_pearson_r": results["ctg3d_correlation"]["pearson_r"],
        },
        project_id=req.project_id,
    )
    return {"run": run_rec, "results": results}


@router.post("/api/organoid/segment-upload")
async def organoid_segment_upload(
    file: UploadFile = File(...),
    pixel_size_um: float = Form(2.0),
    z_step_um: float = Form(5.0),
    min_organoid_diameter_um: float = Form(35.0),
    threshold_scale: float = Form(1.0),
) -> dict[str, Any]:
    fname = validate_upload_filename(file.filename or "organoid.tif")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
    try:
        arr = _decode_image_bytes(raw, fname)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not decode organoid image: {exc}") from exc

    if arr.ndim == 3 and arr.shape[-1] in {3, 4}:
        gray = np.mean(arr[..., :3], axis=-1)
    else:
        gray = arr

    cfg = OrganoidConfig(
        pixel_size_um=pixel_size_um,
        z_step_um=z_step_um,
        min_organoid_diameter_um=min_organoid_diameter_um,
        threshold_scale=threshold_scale,
    )
    seg = segment_organoid_image(gray, config=cfg, render_overlay=True)
    return {
        "filename": fname,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "image_shape": list(arr.shape),
        "segmentation": seg,
    }


# --- Phase 6A: Microscopy Image Analysis ---
class MicroscopySyntheticReq(BaseModel):
    config: MicroscopyConfig = Field(default_factory=MicroscopyConfig)
    seed: int = 2026
    project_id: str | None = None


@router.post("/api/microscopy/run-synthetic", status_code=status.HTTP_201_CREATED)
def microscopy_run_synthetic(req: MicroscopySyntheticReq, request: Request) -> dict[str, Any]:
    stack, opt_meta = generate_synthetic_microscopy_zstack(seed=req.seed)
    cfg = req.config.model_copy(update={"optical": opt_meta})
    results = analyze_microscopy_stack(stack, cfg, render_overlays=True)
    excluded_audit = [
        {"cell_id": cid, "reason": "Manual microscopy cell exclusion"} for cid in cfg.excluded_cell_ids
    ]
    run_rec = _save_module_run(
        request,
        project_name="Multichannel γH2AX Foci & ADC Internalization (Synthetic)",
        project_code="MIC-06A",
        project_desc="5D (T,C,Z,Y,X) multichannel microscopy Z-stack: DAPI nuclei, γH2AX DNA damage foci, ADC-AF647 cytoplasmic internalization, RL deconvolution.",
        experiment_name="3-Channel Confocal Z-Stack (60x NA 1.2)",
        assay_type="Multichannel Fluorescence Microscopy",
        endpoint="DNA Damage Foci & ADC Internalization Ratio",
        cell_line="SK-BR-3 (HER2+)",
        module_id="microscopy_image_analysis",
        module_version="0.6.0",
        run_name=f"Microscopy 5D Analysis ({'RL Deconv' if cfg.apply_deconvolution else 'Raw+TopHat'})",
        parameters=cfg.model_dump(),
        results=results,
        summary_metrics=results["summary"],
        excluded_observations=excluded_audit,
        project_id=req.project_id,
    )
    return {"run": run_rec, "results": results}


@router.post("/api/microscopy/analyze-upload")
async def microscopy_analyze_upload(
    file: UploadFile = File(...),
    apply_deconvolution: bool = Form(False),
    z_projection: str = Form("max"),
    threshold_multiplier: float = Form(1.0),
    excluded_cell_ids_json: str = Form("[]"),
) -> dict[str, Any]:
    fname = validate_upload_filename(file.filename or "stack.ome.tif")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded microscopy file is empty.")
    try:
        arr5, meta = parse_ome_tiff_bytes(raw)
        excluded_ids = [int(x) for x in json.loads(excluded_cell_ids_json)]
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse TIFF/OME-TIFF: {exc}") from exc

    cfg = MicroscopyConfig(
        optical=meta,
        apply_deconvolution=apply_deconvolution,
        z_projection=z_projection if z_projection in {"max", "mean", "middle"} else "max",  # type: ignore[arg-type]
        threshold_multiplier=threshold_multiplier,
        excluded_cell_ids=excluded_ids,
    )
    results = analyze_microscopy_stack(arr5, cfg, render_overlays=True)
    return {
        "filename": fname,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "results": results,
    }


# --- Phase 6B: ELISpot Analyzer ---
class ELISpotSyntheticReq(BaseModel):
    config: ELISpotConfig = Field(default_factory=ELISpotConfig)
    seed: int = 2026
    project_id: str | None = None


@router.post("/api/elispot/run-synthetic", status_code=status.HTTP_201_CREATED)
def elispot_run_synthetic(req: ELISpotSyntheticReq, request: Request) -> dict[str, Any]:
    results = run_synthetic_elispot_plate(config=req.config, seed=req.seed)
    run_rec = _save_module_run(
        request,
        project_name="PBMC IFN-γ Neoantigen ELISpot Plate (Synthetic)",
        project_code="ELI-06B",
        project_desc="SpotSight EVOS M7000-compatible 24-well PBMC IFN-gamma ELISpot plate across 3 donors, BCIP/NBT OD spot quantification, dust-fiber rejection.",
        experiment_name="3-Donor Neoantigen Pool IFN-γ ELISpot",
        assay_type="IFN-gamma ELISpot (BCIP/NBT)",
        endpoint="Net SFU / 10^6 PBMCs & Stimulation Index",
        cell_line="Human Primary PBMCs (3 Donors)",
        module_id="elispot_analyzer",
        module_version="0.6.0",
        run_name=f"24-Well PBMC IFN-γ ELISpot ({req.config.stain})",
        parameters=req.config.model_dump(),
        results=results,
        summary_metrics={
            "z_prime": results["z_prime"],
            "n_wells": len(results["wells"]),
        },
        project_id=req.project_id,
    )
    return {"run": run_rec, "results": results}


@router.post("/api/elispot/analyze-upload")
async def elispot_analyze_upload(
    file: UploadFile = File(...),
    stain: str = Form("BCIP_NBT"),
    od_threshold: float = Form(0.14),
    cells_plated_per_well: int = Form(250000),
    manual_edits_json: str = Form("[]"),
) -> dict[str, Any]:
    fname = validate_upload_filename(file.filename or "Plate1_A01f00d0.png")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded ELISpot well image is empty.")
    try:
        arr = _decode_image_bytes(raw, fname)
        edits = [ManualSpotEdit.model_validate(e) for e in json.loads(manual_edits_json)]
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse ELISpot image or edits: {exc}") from exc

    cfg = ELISpotConfig(
        stain=stain if stain in {"BCIP_NBT", "AEC", "TMB", "Grayscale"} else "BCIP_NBT",  # type: ignore[arg-type]
        od_threshold=od_threshold,
        cells_plated_per_well=cells_plated_per_well,
    )
    res = analyze_elispot_well_image(arr, cfg, manual_edits=edits, render_overlay=True)
    return {
        "filename": fname,
        "parsed_well": parse_elispot_filename_well(fname),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "well_result": res,
    }


# --- Phase 7: Scientific Intelligence ---
class AssistantReq(BaseModel):
    run_id: str | None = None
    question: str = ""


class PlanReq(BaseModel):
    description: str = Field(..., min_length=3, max_length=4000)


class MOAReq(BaseModel):
    project_id: str | None = None
    run_ids: list[str] | None = None


class TroubleshootReq(BaseModel):
    run_id: str | None = None


@router.post("/api/intelligence/assistant")
def intelligence_assistant(req: AssistantReq, request: Request) -> dict[str, Any]:
    ai_cfg = request.app.state.settings_store.get().ai
    if req.run_id:
        rec, res = _load_run_with_results(request, req.run_id)
    else:
        loaded = _load_runs_collection(request, limit=1)
        if not loaded:
            return {
                "module_id": "ai_research_assistant",
                "module_version": "0.7.0",
                "mode": "deterministic_local_grounded",
                "ai_enabled": ai_cfg.enabled,
                "ai_invoked": False,
                "provider": ai_cfg.provider,
                "research_use_only": True,
                "observed_experimental_evidence": ["No saved analysis runs exist in the workspace yet."],
                "computationally_derived_results": ["Run any quantitative module first to ground scientific interpretation in real metrics."],
                "ai_generated_interpretations": [
                    "AI Research Assistant is disabled by default (local-only mode)."
                ],
                "hypotheses_requiring_confirmation": ["Load or run a study before generating biological hypotheses."],
            }
        rec, res = loaded[0]
    return explain_analysis_run(rec, res, ai_cfg, user_question=req.question)


@router.post("/api/intelligence/plan")
def intelligence_plan(req: PlanReq) -> dict[str, Any]:
    return structure_experimental_plan(req.description)


@router.post("/api/intelligence/moa")
def intelligence_moa(req: MOAReq, request: Request) -> dict[str, Any]:
    loaded = _load_runs_collection(request, project_id=req.project_id, run_ids=req.run_ids, limit=25)
    return explore_moa_across_runs(loaded)


@router.post("/api/intelligence/troubleshoot")
def intelligence_troubleshoot(req: TroubleshootReq, request: Request) -> dict[str, Any]:
    if req.run_id:
        rec, res = _load_run_with_results(request, req.run_id)
    else:
        loaded = _load_runs_collection(request, limit=1)
        if not loaded:
            raise HTTPException(status_code=400, detail="No saved analysis runs available to troubleshoot.")
        rec, res = loaded[0]
    return troubleshoot_experiment(rec, res)


# --- Phase 8A: Scientific Figure Studio ---
class ComposeFigureReq(BaseModel):
    project_id: str | None = None
    run_ids: list[str] | None = None
    config: FigureComposeConfig = Field(default_factory=FigureComposeConfig)
    download: bool = False


@router.post("/api/figure-studio/compose")
def figure_studio_compose(req: ComposeFigureReq, request: Request):
    loaded = _load_runs_collection(request, project_id=req.project_id, run_ids=req.run_ids, limit=15)
    raw_bytes, media_type, preview_uri = compose_multipanel_figure(loaded, req.config)
    if req.download:
        ext = req.config.fmt.lower()
        return Response(
            content=raw_bytes,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="oncolab_figure.{ext}"'},
        )
    return {
        "module_id": "scientific_figure_studio",
        "module_version": "0.8.0",
        "n_runs_available": len(loaded),
        "format": req.config.fmt,
        "dpi": req.config.dpi,
        "size_bytes": len(raw_bytes),
        "preview_png": preview_uri,
    }


# --- Phase 8B: Report Builder ---
class GenerateReportReq(BaseModel):
    project_id: str | None = None
    run_ids: list[str] | None = None
    config: ReportRequestConfig = Field(default_factory=ReportRequestConfig)
    download: bool = False


@router.post("/api/reports/generate")
def reports_generate(req: GenerateReportReq, request: Request):
    repo = request.app.state.repo
    project = repo.get_project(req.project_id) if req.project_id else None
    loaded = _load_runs_collection(request, project_id=req.project_id, run_ids=req.run_ids, limit=15)
    if not project and loaded:
        pid = loaded[0][0].get("project_id")
        if pid:
            project = repo.get_project(pid)

    raw_bytes, media_type, preview_html = build_scientific_report(project, loaded, req.config)
    if req.download:
        ext = req.config.fmt.lower()
        return Response(
            content=raw_bytes,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="oncolab_study_report.{ext}"'},
        )
    return {
        "module_id": "report_builder",
        "module_version": "0.8.0",
        "format": req.config.fmt,
        "n_runs_included": len(loaded),
        "size_bytes": len(raw_bytes),
        "preview_html": preview_html,
    }
