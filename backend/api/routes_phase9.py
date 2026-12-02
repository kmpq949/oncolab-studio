"""Modular FastAPI routes for Phase 9 (v1.0.0):
- Experimental Planner (statistical power & protocol timeline)
- Antibody Panel Designer (spectral spillover & host cross-reactivity)
- Time-Course Analyzer (Incucyte kinetic proliferation & GR(t))
- Flow Cytometry Analyzer (FCS 2.0/3.0/3.1 parsing, compensation, biexponential gating, apoptosis EC50)
- Western Blot Analyzer (lane/band densitometry, loading normalization, PROTAC DC50/Dmax)
"""

from __future__ import annotations

import hashlib
import io
import json
from typing import Any

import pandas as pd
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field

from backend.api.routes_phases5_to_8 import _decode_image_bytes, _save_module_run
from backend.core.security import validate_upload_filename
from backend.modules.antibody_panel.engine import PanelDesignRequest, evaluate_antibody_panel
from backend.modules.experimental_planner.engine import (
    PowerAnalysisRequest,
    ProtocolTimelineRequest,
    build_protocol_timeline,
    compute_power_analysis,
)
from backend.modules.flow_cytometry.engine import (
    FlowConfig,
    analyze_fcs_events,
    parse_fcs_bytes,
    run_synthetic_flow_study,
)
from backend.modules.time_course.engine import (
    TimeCourseConfig,
    analyze_time_course_dataframe,
    generate_synthetic_time_course_dataset,
)
from backend.modules.western_blot.engine import (
    WesternBlotConfig,
    analyze_western_blot_image,
    run_synthetic_western_study,
)

router = APIRouter()


# --- Experimental Planner ---
@router.post("/api/experimental-planner/power")
def planner_power(req: PowerAnalysisRequest) -> dict[str, Any]:
    return compute_power_analysis(req)


@router.post("/api/experimental-planner/timeline")
def planner_timeline(req: ProtocolTimelineRequest) -> dict[str, Any]:
    return build_protocol_timeline(req)


# --- Antibody Panel Designer ---
@router.post("/api/antibody-panel/evaluate")
def antibody_panel_evaluate(req: PanelDesignRequest) -> dict[str, Any]:
    return evaluate_antibody_panel(req)


# --- Time-Course Analyzer ---
class TimeCourseSyntheticReq(BaseModel):
    config: TimeCourseConfig = Field(default_factory=TimeCourseConfig)
    seed: int = 2026
    project_id: str | None = None


@router.post("/api/time-course/run-synthetic", status_code=status.HTTP_201_CREATED)
def time_course_run_synthetic(req: TimeCourseSyntheticReq, request: Request) -> dict[str, Any]:
    df = generate_synthetic_time_course_dataset(seed=req.seed)
    results = analyze_time_course_dataframe(df, req.config)
    run_rec = _save_module_run(
        request,
        project_name="96h Incucyte Kinetic Proliferation & Cytotoxicity (Synthetic)",
        project_code="KIN-09",
        project_desc="96-hour live-cell confluence kinetics comparing Cytotoxic ATRi vs Cytostatic CDK4/6i across 3 biological replicates.",
        experiment_name="96h Live-Cell Confluence Kinetics",
        assay_type="Incucyte Live-Cell Imaging",
        endpoint="Confluence %, Doubling Time & Kinetic GR",
        cell_line="MDA-MB-231",
        module_id="time_course",
        module_version="1.0.0",
        run_name="96h Kinetic Proliferation & GR Analysis",
        parameters=req.config.model_dump(),
        results=results,
        summary_metrics={
            "vehicle_doubling_time_h": results["vehicle_summary"]["doubling_time_h"],
            "n_series": len(results["series"]),
        },
        project_id=req.project_id,
    )
    return {"run": run_rec, "results": results}


@router.post("/api/time-course/upload-csv")
async def time_course_upload_csv(file: UploadFile = File(...)) -> dict[str, Any]:
    fname = validate_upload_filename(file.filename or "kinetics.csv")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")
    try:
        df = pd.read_csv(io.BytesIO(raw))
        results = analyze_time_course_dataframe(df)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to analyze time-course CSV: {exc}") from exc
    return {"filename": fname, "sha256": hashlib.sha256(raw).hexdigest(), "results": results}


# --- Flow Cytometry Analyzer ---
class FlowSyntheticReq(BaseModel):
    config: FlowConfig = Field(default_factory=FlowConfig)
    seed: int = 2026
    project_id: str | None = None


@router.post("/api/flow-cytometry/run-synthetic", status_code=status.HTTP_201_CREATED)
def flow_run_synthetic(req: FlowSyntheticReq, request: Request) -> dict[str, Any]:
    results = run_synthetic_flow_study(config=req.config, seed=req.seed)
    run_rec = _save_module_run(
        request,
        project_name="Annexin V / PI Apoptosis Flow Cytometry (Synthetic)",
        project_code="FLW-09",
        project_desc="6-dose × 3-replicate Annexin V-FITC / PI-PE flow cytometry with 18% spillover compensation, singlet gating, and 4PL apoptosis EC50.",
        experiment_name="48h Annexin V / PI Apoptosis Panel",
        assay_type="Flow Cytometry (FCS 3.0)",
        endpoint="% Apoptotic & Apoptosis EC50",
        cell_line="MDA-MB-231",
        module_id="flow_cytometry",
        module_version="1.0.0",
        run_name=f"Flow Apoptosis Analysis ({'Compensated' if req.config.apply_compensation else 'Uncompensated'})",
        parameters=req.config.model_dump(),
        results=results,
        summary_metrics={
            "apoptosis_ec50": results["apoptosis_ec50_display"],
            "n_samples": len(results["samples"]),
        },
        project_id=req.project_id,
    )
    return {"run": run_rec, "results": results}


@router.post("/api/flow-cytometry/upload-fcs")
async def flow_upload_fcs(
    file: UploadFile = File(...),
    apply_compensation: bool = Form(True),
    cofactor: float = Form(150.0),
    x_gate_arcsinh: float = Form(2.0),
    y_gate_arcsinh: float = Form(2.0),
) -> dict[str, Any]:
    fname = validate_upload_filename(file.filename or "sample.fcs")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded FCS file is empty.")
    try:
        parsed = parse_fcs_bytes(raw)
        cfg = FlowConfig(
            apply_compensation=apply_compensation,
            cofactor=cofactor,
            x_gate_arcsinh=x_gate_arcsinh,
            y_gate_arcsinh=y_gate_arcsinh,
        )
        analysis = analyze_fcs_events(
            parsed["events"],
            parsed["channels"],
            cfg,
            spill_channels=parsed["spill_channels"],
            spill_matrix=parsed["spill_matrix"],
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse/analyze FCS file: {exc}") from exc
    return {
        "filename": fname,
        "fcs_version": parsed["version"],
        "sha256": hashlib.sha256(raw).hexdigest(),
        "analysis": analysis,
    }


# --- Western Blot Analyzer ---
class WesternSyntheticReq(BaseModel):
    config: WesternBlotConfig = Field(default_factory=WesternBlotConfig)
    seed: int = 2026
    project_id: str | None = None


@router.post("/api/western-blot/run-synthetic", status_code=status.HTTP_201_CREATED)
def western_run_synthetic(req: WesternSyntheticReq, request: Request) -> dict[str, Any]:
    results = run_synthetic_western_study(config=req.config, seed=req.seed)
    run_rec = _save_module_run(
        request,
        project_name="PROTAC BRD4 Target Degradation Western Blot (Synthetic)",
        project_code="WBL-09",
        project_desc="3-biological-replicate PROTAC-dBET6 Western blot densitometry normalized to β-Actin with 4PL DC50 & Dmax quantification.",
        experiment_name="6h MV4-11 PROTAC Degradation Blot",
        assay_type="Chemiluminescent Western Blot",
        endpoint="DC50 & Dmax (% Degradation)",
        cell_line="MV4-11 (AML)",
        module_id="western_blot",
        module_version="1.0.0",
        run_name=f"Western Blot Densitometry ({req.config.compound_name})",
        parameters=req.config.model_dump(),
        results=results,
        summary_metrics={
            "dc50": results["dc50_display"],
            "dmax_observed_pct": results["dmax_observed_pct"],
            "loading_control_cv_pct": results["loading_control_cv_pct"],
        },
        project_id=req.project_id,
    )
    return {"run": run_rec, "results": results}


@router.post("/api/western-blot/upload-blot")
async def western_upload_blot(
    file: UploadFile = File(...),
    n_lanes: int = Form(8),
    concentrations_json: str = Form("[0, 0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0]"),
    dark_bands_on_light_bg: bool = Form(True),
) -> dict[str, Any]:
    fname = validate_upload_filename(file.filename or "blot.tif")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded blot image is empty.")
    try:
        arr = _decode_image_bytes(raw, fname)
        concs = [float(x) for x in json.loads(concentrations_json)]
        cfg = WesternBlotConfig(
            n_lanes=n_lanes,
            concentrations_uM=concs,
            dark_bands_on_light_bg=dark_bands_on_light_bg,
        )
        res = analyze_western_blot_image(arr, cfg, render_overlay=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to quantify blot image: {exc}") from exc
    return {"filename": fname, "sha256": hashlib.sha256(raw).hexdigest(), "densitometry": res}
