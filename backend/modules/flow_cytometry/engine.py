"""Flow Cytometry Analyzer engine (Phase 9).

Provides:
- Pure-Python binary FCS 2.0 / 3.0 / 3.1 parser (`parse_fcs_bytes`) & FCS 3.0 writer (`write_fcs30_bytes`)
- Exact linear spillover compensation (`X_comp = X_raw @ inv(S)`) preserving raw channels
- Biexponential-equivalent `arcsinh(x / cofactor)` fluorescence transformation
- Sequential hierarchical gating:
    1. Debris exclusion (FSC-A / SSC-A)
    2. Singlet discrimination (FSC-A vs FSC-H ratio)
    3. 2D Quadrant gating (e.g., Annexin V-FITC vs PI: Live Q4, Early Apoptotic Q3, Late Apoptotic Q2, Necrotic Q1)
- Population percentages, Median Fluorescence Intensity (MFI), and 4PL apoptosis EC50 dose-response linkage
"""

from __future__ import annotations

import struct
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from backend.modules.pharmacology.models import PharmacologyConfig
from backend.modules.pharmacology.pipeline import run_pharmacology_analysis


class FlowConfig(BaseModel):
    apply_compensation: bool = True
    cofactor: float = Field(default=150.0, gt=1.0)
    fsc_min: float = 25000.0
    ssc_min: float = 10000.0
    singlet_ratio_tol: float = Field(default=0.25, gt=0.05, le=0.8)
    x_channel: str = "AnnexinV-FITC"
    y_channel: str = "PI-PE"
    x_gate_arcsinh: float = 2.0
    y_gate_arcsinh: float = 2.0


def parse_fcs_bytes(raw_bytes: bytes) -> dict[str, Any]:
    """Parse standard binary FCS 2.0 / 3.0 / 3.1 file bytes into channel names, metadata, spillover matrix, and float64 events."""
    if len(raw_bytes) < 58:
        raise ValueError("File too short to be a valid FCS file (<58-byte header).")
    version = raw_bytes[0:6].decode("ascii", errors="ignore").strip()
    if not version.startswith("FCS"):
        raise ValueError(f"Invalid FCS header signature: '{version}'")

    text_start = int(raw_bytes[10:18].decode("ascii").strip())
    text_end = int(raw_bytes[18:26].decode("ascii").strip())
    data_start = int(raw_bytes[26:34].decode("ascii").strip())
    data_end = int(raw_bytes[34:42].decode("ascii").strip())

    text_seg = raw_bytes[text_start : text_end + 1]
    if not text_seg:
        raise ValueError("Empty FCS TEXT segment.")
    delim = text_seg[0:1]
    parts = text_seg[1:].split(delim)
    meta: dict[str, str] = {}
    for i in range(0, len(parts) - 1, 2):
        k = parts[i].decode("latin-1", errors="ignore").strip().upper()
        v = parts[i + 1].decode("latin-1", errors="ignore").strip()
        if k:
            meta[k] = v

    n_par = int(meta.get("$PAR", "0"))
    n_tot = int(meta.get("$TOT", "0"))
    dtype_code = meta.get("$DATATYPE", "F").upper()
    byteord = meta.get("$BYTEORD", "1,2,3,4")
    endian = "<" if byteord.startswith("1,2") else ">"

    # Respect $BEGINDATA / $ENDDATA overrides in FCS 3.0+
    if int(meta.get("$BEGINDATA", "0") or 0) > 0:
        data_start = int(meta["$BEGINDATA"])
    if int(meta.get("$ENDDATA", "0") or 0) > 0:
        data_end = int(meta["$ENDDATA"])

    channels: list[str] = []
    for p in range(1, n_par + 1):
        name = meta.get(f"$P{p}S") or meta.get(f"$P{p}N") or f"Ch{p}"
        channels.append(name)

    data_bytes = raw_bytes[data_start : data_end + 1]
    if dtype_code == "F":
        arr = np.frombuffer(data_bytes, dtype=np.dtype(f"{endian}f4"), count=n_tot * n_par).astype(np.float64)
    elif dtype_code == "D":
        arr = np.frombuffer(data_bytes, dtype=np.dtype(f"{endian}f8"), count=n_tot * n_par).astype(np.float64)
    elif dtype_code == "I":
        bits = int(meta.get("$P1B", "16"))
        item = "u2" if bits == 16 else "u4"
        arr = np.frombuffer(data_bytes, dtype=np.dtype(f"{endian}{item}"), count=n_tot * n_par).astype(np.float64)
    else:
        raise ValueError(f"Unsupported FCS $DATATYPE: {dtype_code}")

    events = arr.reshape((n_tot, n_par))

    # Optional $SPILL / $SPILLOVER matrix parsing
    spill_channels: list[str] = []
    spill_matrix: np.ndarray | None = None
    spill_str = meta.get("$SPILLOVER") or meta.get("$SPILL") or meta.get("SPILL") or ""
    if spill_str:
        tokens = [t.strip() for t in spill_str.split(",") if t.strip()]
        if tokens:
            m = int(tokens[0])
            if len(tokens) >= 1 + m + m * m:
                spill_channels = tokens[1 : 1 + m]
                vals = [float(x) for x in tokens[1 + m : 1 + m + m * m]]
                spill_matrix = np.array(vals, dtype=np.float64).reshape((m, m))

    return {
        "version": version,
        "channels": channels,
        "n_events": n_tot,
        "metadata": meta,
        "events": events,
        "spill_channels": spill_channels,
        "spill_matrix": spill_matrix,
    }


def write_fcs30_bytes(
    events: np.ndarray,
    channels: list[str],
    *,
    spill_channels: list[str] | None = None,
    spill_matrix: np.ndarray | None = None,
) -> bytes:
    """Serialize float32 events and optional spillover matrix into a standards-compliant binary FCS 3.0 file."""
    arr = np.asarray(events, dtype="<f4")
    n_tot, n_par = arr.shape
    data_bytes = arr.tobytes()

    kv: list[tuple[str, str]] = [
        ("$BEGINANALYSIS", "0"),
        ("$ENDANALYSIS", "0"),
        ("$BEGINSTEXT", "0"),
        ("$ENDSTEXT", "0"),
        ("$BYTEORD", "1,2,3,4"),
        ("$DATATYPE", "F"),
        ("$MODE", "L"),
        ("$NEXTDATA", "0"),
        ("$PAR", str(n_par)),
        ("$TOT", str(n_tot)),
    ]
    for idx, ch in enumerate(channels, start=1):
        kv.extend(
            [
                (f"$P{idx}N", ch),
                (f"$P{idx}S", ch),
                (f"$P{idx}B", "32"),
                (f"$P{idx}E", "0,0"),
                (f"$P{idx}R", "262144"),
            ]
        )
    if spill_channels and spill_matrix is not None:
        m = len(spill_channels)
        flat = ",".join(f"{float(v):.6f}" for v in spill_matrix.ravel())
        kv.append(("$SPILLOVER", f"{m},{','.join(spill_channels)},{flat}"))

    # Build TEXT with placeholder offsets first, then compute exact byte positions
    text_start = 256
    base_text = "/" + "/".join(f"{k}/{v}" for k, v in kv) + "/"
    data_start = text_start + len(base_text.encode("latin-1")) + 64
    data_end = data_start + len(data_bytes) - 1
    full_kv = kv + [("$BEGINDATA", str(data_start)), ("$ENDDATA", str(data_end))]
    text_bytes = ("/" + "/".join(f"{k}/{v}" for k, v in full_kv) + "/").encode("latin-1")
    text_end = text_start + len(text_bytes) - 1
    if text_end >= data_start:
        data_start = text_end + 16
        data_end = data_start + len(data_bytes) - 1
        full_kv = kv + [("$BEGINDATA", str(data_start)), ("$ENDDATA", str(data_end))]
        text_bytes = ("/" + "/".join(f"{k}/{v}" for k, v in full_kv) + "/").encode("latin-1")
        text_end = text_start + len(text_bytes) - 1

    header = (
        f"FCS3.0    "
        f"{text_start:8d}{text_end:8d}"
        f"{data_start:8d}{data_end:8d}"
        f"{0:8d}{0:8d}"
    ).encode("ascii")
    pad1 = b" " * (text_start - len(header))
    pad2 = b" " * (data_start - (text_start + len(text_bytes)))
    return header + pad1 + text_bytes + pad2 + data_bytes


def analyze_fcs_events(
    events: np.ndarray,
    channels: list[str],
    config: FlowConfig | None = None,
    *,
    spill_channels: list[str] | None = None,
    spill_matrix: np.ndarray | None = None,
    max_scatter_points: int = 2500,
) -> dict[str, Any]:
    """Run spillover compensation, biexponential arcsinh transform, hierarchical gating, and MFI statistics."""
    cfg = config or FlowConfig()
    data = np.asarray(events, dtype=np.float64).copy()
    ch_idx = {c: i for i, c in enumerate(channels)}

    compensation_applied = False
    if cfg.apply_compensation and spill_channels and spill_matrix is not None:
        idxs = [ch_idx[c] for c in spill_channels if c in ch_idx]
        if len(idxs) == len(spill_channels) and spill_matrix.shape == (len(idxs), len(idxs)):
            sub = data[:, idxs]
            # Solve S^T * X_comp^T = X_raw^T  <=>  X_comp = X_raw @ inv(S)
            comp_sub = np.linalg.solve(spill_matrix.T, sub.T).T
            data[:, idxs] = comp_sub
            compensation_applied = True

    n_total = data.shape[0]
    # Gate 1: Debris removal (FSC-A / SSC-A)
    if "FSC-A" in ch_idx and "SSC-A" in ch_idx:
        non_debris = (data[:, ch_idx["FSC-A"]] >= cfg.fsc_min) & (data[:, ch_idx["SSC-A"]] >= cfg.ssc_min)
    else:
        non_debris = np.ones(n_total, dtype=bool)

    # Gate 2: Singlet discrimination (FSC-A vs FSC-H ratio within 1 +/- tol)
    if "FSC-A" in ch_idx and "FSC-H" in ch_idx:
        fsc_a = np.maximum(data[:, ch_idx["FSC-A"]], 1.0)
        fsc_h = data[:, ch_idx["FSC-H"]]
        ratio = fsc_h / fsc_a
        singlets = non_debris & (ratio >= 1.0 - cfg.singlet_ratio_tol) & (ratio <= 1.0 + cfg.singlet_ratio_tol)
    else:
        singlets = non_debris

    sing_data = data[singlets]
    n_non_debris = int(np.sum(non_debris))
    n_singlets = int(np.sum(singlets))

    x_name = cfg.x_channel if cfg.x_channel in ch_idx else channels[-2 if len(channels) >= 2 else 0]
    y_name = cfg.y_channel if cfg.y_channel in ch_idx else channels[-1]
    x_raw = sing_data[:, ch_idx[x_name]]
    y_raw = sing_data[:, ch_idx[y_name]]
    x_biexp = np.arcsinh(x_raw / cfg.cofactor)
    y_biexp = np.arcsinh(y_raw / cfg.cofactor)

    x_pos = x_biexp >= cfg.x_gate_arcsinh
    y_pos = y_biexp >= cfg.y_gate_arcsinh

    denom = max(n_singlets, 1)
    q1_nec = float(100.0 * np.sum((~x_pos) & y_pos) / denom)
    q2_late = float(100.0 * np.sum(x_pos & y_pos) / denom)
    q3_early = float(100.0 * np.sum(x_pos & (~y_pos)) / denom)
    q4_live = float(100.0 * np.sum((~x_pos) & (~y_pos)) / denom)
    total_apoptotic = q2_late + q3_early

    # Subsample scatter for responsive Plotly rendering while stats use 100% of events
    step = max(1, n_singlets // max_scatter_points)
    scatter = {
        "x_channel": x_name,
        "y_channel": y_name,
        "x_arcsinh": [round(float(v), 3) for v in x_biexp[::step]],
        "y_arcsinh": [round(float(v), 3) for v in y_biexp[::step]],
    }

    return {
        "n_total_events": n_total,
        "n_non_debris": n_non_debris,
        "n_singlets": n_singlets,
        "singlet_pct": round(100.0 * n_singlets / max(n_non_debris, 1), 2),
        "compensation_applied": compensation_applied,
        "channels": channels,
        "quadrants_pct": {
            "Q1_necrotic": round(q1_nec, 2),
            "Q2_late_apoptotic": round(q2_late, 2),
            "Q3_early_apoptotic": round(q3_early, 2),
            "Q4_live": round(q4_live, 2),
            "total_apoptotic": round(total_apoptotic, 2),
        },
        "mfi": {
            x_name: round(float(np.median(x_raw)), 1) if n_singlets else 0.0,
            y_name: round(float(np.median(y_raw)), 1) if n_singlets else 0.0,
        },
        "scatter_sample": scatter,
    }


def _synthesize_flow_sample(conc_uM: float, rng: np.random.Generator, n_events: int = 4000) -> tuple[np.ndarray, list[str], list[str], np.ndarray]:
    """Generate realistic multi-channel flow events with optical spillover (18% FITC->PE) and apoptosis dose shift."""
    channels = ["FSC-A", "FSC-H", "SSC-A", "AnnexinV-FITC", "PI-PE"]
    spill_channels = ["AnnexinV-FITC", "PI-PE"]
    spill_matrix = np.array([[1.0, 0.18], [0.03, 1.0]], dtype=np.float64)

    eff = 0.0 if conc_uM <= 0 else 1.0 / (1.0 + (0.25 / conc_uM) ** 1.35)
    p_debris = 0.06
    p_doublet = 0.07
    p_apop = 0.04 + 0.78 * eff
    p_late = p_apop * (0.25 + 0.45 * eff)
    p_early = p_apop - p_late
    p_live = max(0.05, 1.0 - p_debris - p_doublet - p_early - p_late)
    probs = np.array([p_debris, p_doublet, p_live, p_early, p_late])
    probs /= probs.sum()
    states = rng.choice(5, size=n_events, p=probs)

    fsc_a = np.where(states == 0, rng.normal(12000, 3000, n_events), rng.normal(95000, 14000, n_events))
    fsc_h = np.where(states == 1, fsc_a * rng.uniform(0.55, 0.68, n_events), fsc_a * rng.normal(0.99, 0.04, n_events))
    ssc_a = np.where(states == 0, rng.normal(6000, 2000, n_events), rng.normal(45000, 9000, n_events))

    # True (pre-spillover) fluorescence intensities
    ann_true = np.where(
        np.isin(states, [3, 4]),
        rng.lognormal(mean=8.1, sigma=0.45, size=n_events),
        rng.normal(60.0, 35.0, n_events),
    )
    pi_true = np.where(
        states == 4,
        rng.lognormal(mean=8.2, sigma=0.45, size=n_events),
        rng.normal(55.0, 30.0, n_events),
    )

    # Apply forward optical spillover: X_measured = X_true @ spill_matrix
    fl_measured = np.column_stack([ann_true, pi_true]) @ spill_matrix
    events = np.column_stack([fsc_a, fsc_h, ssc_a, fl_measured[:, 0], fl_measured[:, 1]])
    return events, channels, spill_channels, spill_matrix


def run_synthetic_flow_study(config: FlowConfig | None = None, seed: int = 2026) -> dict[str, Any]:
    """Run a 6-dose × 3-biological-replicate Annexin V / PI flow cytometry apoptosis study with 4PL EC50 linkage."""
    cfg = config or FlowConfig()
    rng = np.random.default_rng(seed)
    concs = [0.0, 0.03, 0.1, 0.3, 1.0, 3.0]

    sample_rows: list[dict[str, Any]] = []
    scatter_previews: list[dict[str, Any]] = []

    for rep in range(1, 4):
        for ci, conc in enumerate(concs):
            ev, chs, sp_ch, sp_mat = _synthesize_flow_sample(conc, rng, n_events=3200)
            res = analyze_fcs_events(ev, chs, cfg, spill_channels=sp_ch, spill_matrix=sp_mat)
            q = res["quadrants_pct"]
            sample_rows.append(
                {
                    "plate_id": f"FLOW_Rep{rep}",
                    "well": f"A{ci + 1:02d}",
                    "compound": "DMSO" if conc == 0 else "ONC-101_ATRi",
                    "concentration": conc,
                    "concentration_unit": "uM",
                    "control_type": "vehicle" if conc == 0 else "treatment",
                    "cell_line": "MDA-MB-231",
                    "time_point": "48h",
                    "biological_replicate": f"BioRep_{rep}",
                    "technical_replicate": "1",
                    "n_singlets": res["n_singlets"],
                    "singlet_pct": res["singlet_pct"],
                    "live_pct": q["Q4_live"],
                    "early_apoptotic_pct": q["Q3_early_apoptotic"],
                    "late_apoptotic_pct": q["Q2_late_apoptotic"],
                    "total_apoptotic_pct": q["total_apoptotic"],
                    "mfi_annexin": res["mfi"]["AnnexinV-FITC"],
                }
            )
            if rep == 1 and ci in {0, 3, 5}:
                scatter_previews.append(
                    {
                        "label": "DMSO Vehicle" if conc == 0 else f"ONC-101 {conc} uM",
                        "concentration": conc,
                        "quadrants_pct": q,
                        "scatter": res["scatter_sample"],
                    }
                )

    df = pd.DataFrame(sample_rows)
    dose_summary = (
        df.groupby(["compound", "concentration"], as_index=False)[
            ["live_pct", "early_apoptotic_pct", "late_apoptotic_pct", "total_apoptotic_pct", "mfi_annexin"]
        ]
        .mean()
        .round(2)
        .to_dict(orient="records")
    )

    pharm = run_pharmacology_analysis(
        df,
        {
            "plate_id": "plate_id",
            "well": "well",
            "compound": "compound",
            "concentration": "concentration",
            "concentration_unit": "concentration_unit",
            "control_type": "control_type",
            "cell_line": "cell_line",
            "time_point": "time_point",
            "biological_replicate": "biological_replicate",
            "technical_replicate": "technical_replicate",
            "response": "total_apoptotic_pct",
        },
        PharmacologyConfig(
            normalization_method="raw",
            subtract_blank=False,
            response_direction="increasing",
            bootstrap_n=35,
        ),
    )

    return {
        "module_id": "flow_cytometry",
        "module_version": "1.0.0",
        "config": cfg.model_dump(),
        "samples": sample_rows,
        "dose_summary": dose_summary,
        "scatter_previews": scatter_previews,
        "apoptosis_ec50_display": pharm["ranking_table"][0]["relative_potency_display"],
        "apoptosis_ec50_uM": pharm["ranking_table"][0]["relative_potency_value"],
    }


_STRUCT_KEEP = struct.calcsize("<f")
