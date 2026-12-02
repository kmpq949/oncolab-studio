"""High-dimensional Single-Cell Phenotyping Engine for OncoLab Studio.

Supports:
- Harmony, IN Carta, CellProfiler, and generic single-cell CSV/Parquet ingestion
- Large-dataset lazy aggregation (exact stats over all cells, deterministic stratified sampling for 2D embeddings)
- Interactive 2D rectangular & quadrant gating
- Vehicle-calibrated cell-cycle classification (Sub-G1, G1, S, G2/M, Polyploid)
- Feature selection, PCA, Diffusion Manifold embedding (Markov potential operator), and K-Means / GMM clustering
- Phenotypic heterogeneity (Shannon entropy & standardized perturbation distance from DMSO)
- Biological-replicate-aware subpopulation pharmacology (strictly aggregating to well/replicate level before 4PL fitting — never treating individual cells as independent replicates)
"""

from __future__ import annotations

import math
from typing import Any, Literal

import numpy as np
import pandas as pd
import polars as pl
from pydantic import BaseModel, Field
from scipy.spatial.distance import cdist
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.mixture import GaussianMixture

from backend.modules.pharmacology.models import PharmacologyConfig
from backend.modules.pharmacology.pipeline import run_pharmacology_analysis


class Gate2D(BaseModel):
    name: str = "Gate_1"
    x_feature: str
    y_feature: str
    x_min: float | None = None
    x_max: float | None = None
    y_min: float | None = None
    y_max: float | None = None


class SingleCellConfig(BaseModel):
    feature_columns: list[str] = Field(default_factory=list)
    dna_feature: str = "dna_integrated_intensity"
    edu_feature: str = "edu_mean_intensity"
    embedding_method: Literal["pca", "diffusion_manifold"] = "pca"
    clustering_method: Literal["kmeans", "gmm"] = "kmeans"
    n_clusters: int = Field(default=4, ge=2, le=12)
    max_embedding_cells: int = Field(default=3000, ge=200, le=15000)
    random_seed: int = 42
    gates: list[Gate2D] = Field(default_factory=list)
    pharmacology_target: Literal["pct_g2m", "pct_sub_g1", "pct_s", "pct_gated_first", "phenotypic_distance"] = "pct_sub_g1"


def detect_single_cell_source_format(columns: list[str]) -> str:
    """Identify Harmony, IN Carta, CellProfiler, or generic single-cell export schema."""
    col_set = {c.lower() for c in columns}
    if any("metadata_well" in c or "intensity_integratedintensity" in c or "areashape_" in c for c in col_set):
        return "cellprofiler"
    if any("nuclei selected" in c or "cell - " in c for c in col_set):
        return "harmony"
    if any("well name" in c and any("nuclei" in x for x in col_set) for c in col_set):
        return "in_carta"
    return "generic_single_cell"


def _standardize_sc_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, str, list[str]]:
    """Map instrument-specific metadata columns while preserving all numeric morphology/intensity features."""
    source_fmt = detect_single_cell_source_format(list(df.columns))
    work = df.copy()
    lower_map = {c.lower(): c for c in work.columns}

    def _pick(aliases: list[str], target: str, default: Any) -> None:
        if target in work.columns:
            return
        for a in aliases:
            if a in lower_map:
                work[target] = work[lower_map[a]]
                return
        work[target] = default

    _pick(["metadata_plate", "plate_id", "plate name", "plate"], "plate_id", "Plate_1")
    _pick(["metadata_well", "well", "well name", "well_id"], "well", "A01")
    _pick(["metadata_compound", "compound", "drug", "treatment"], "compound", "Unknown")
    _pick(["metadata_concentration", "concentration", "conc", "dose"], "concentration", 0.0)
    _pick(["metadata_concentration_unit", "concentration_unit", "unit"], "concentration_unit", "uM")
    _pick(["metadata_control_type", "control_type", "role"], "control_type", "treatment")
    _pick(["metadata_cell_line", "cell_line", "model"], "cell_line", "MDA-MB-231")
    _pick(["metadata_biological_replicate", "biological_replicate", "replicate", "rep"], "biological_replicate", "BioRep_1")

    meta_cols = {
        "_row_id",
        "_norm_well",
        "cell_id",
        "objectnumber",
        "plate_id",
        "well",
        "compound",
        "concentration",
        "concentration_unit",
        "control_type",
        "cell_line",
        "time_point",
        "biological_replicate",
        "technical_replicate",
        "batch",
    }
    numeric_features = [
        c
        for c in work.columns
        if c.lower() not in meta_cols
        and not c.lower().startswith("metadata_")
        and pd.api.types.is_numeric_dtype(work[c])
        and work[c].nunique(dropna=True) > 2
    ]
    return work, source_fmt, numeric_features


def _classify_cell_cycle(
    dna: np.ndarray,
    edu: np.ndarray | None,
    veh_mask: np.ndarray,
) -> tuple[np.ndarray, dict[str, float]]:
    """Vehicle-calibrated 2N/4N cell-cycle classifier (Sub-G1, G1, S, G2/M, Polyploid)."""
    ref_dna = dna[veh_mask] if int(np.sum(veh_mask)) >= 50 else dna
    ref_dna = ref_dna[np.isfinite(ref_dna) & (ref_dna > 0)]
    if ref_dna.size < 20:
        return np.array(["Unclassified"] * len(dna), dtype=object), {}

    # Estimate 2N G1 peak as mode of lower 70% of vehicle DNA distribution
    lo, hi = np.percentile(ref_dna, [2, 98])
    hist, edges = np.histogram(ref_dna, bins=60, range=(lo, hi))
    # Search first major peak in lower 60% of bins for 2N G1
    peak_idx = int(np.argmax(hist[: max(10, int(0.6 * len(hist)))]))
    g1_2n = float(0.5 * (edges[peak_idx] + edges[peak_idx + 1]))
    sub_g1_cut = 0.65 * g1_2n
    g1_hi_cut = 1.35 * g1_2n
    g2_lo_cut = 1.65 * g1_2n
    poly_cut = 2.45 * g1_2n

    edu_thresh: float | None = None
    if edu is not None:
        ref_edu = edu[veh_mask] if int(np.sum(veh_mask)) >= 50 else edu
        ref_edu = ref_edu[np.isfinite(ref_edu)]
        if ref_edu.size >= 20:
            # S-phase EdU+ threshold above G1 background
            g1_edu = ref_edu[ref_dna <= g1_hi_cut] if ref_dna.size == ref_edu.size else ref_edu
            med_e = float(np.median(g1_edu)) if g1_edu.size else float(np.median(ref_edu))
            mad_e = float(1.4826 * np.median(np.abs(g1_edu - med_e))) if g1_edu.size else 1.0
            edu_thresh = med_e + max(3.5 * mad_e, 0.35 * abs(med_e))

    labels = np.full(len(dna), "G1", dtype=object)
    for i in range(len(dna)):
        d = dna[i]
        if not math.isfinite(d):
            labels[i] = "Unclassified"
        elif d < sub_g1_cut:
            labels[i] = "Sub-G1"
        elif d > poly_cut:
            labels[i] = "Polyploid"
        elif edu_thresh is not None and edu is not None and math.isfinite(edu[i]) and edu[i] > edu_thresh and sub_g1_cut <= d <= poly_cut:
            labels[i] = "S"
        elif d >= g2_lo_cut:
            labels[i] = "G2/M"
        elif d > g1_hi_cut:
            labels[i] = "S"
        else:
            labels[i] = "G1"

    return labels, {
        "g1_2n_peak": round(g1_2n, 3),
        "sub_g1_cutoff": round(sub_g1_cut, 3),
        "g2m_cutoff": round(g2_lo_cut, 3),
        "polyploid_cutoff": round(poly_cut, 3),
        "edu_positive_cutoff": round(edu_thresh, 3) if edu_thresh is not None else 0.0,
    }


def _diffusion_manifold_2d(X: np.ndarray, t_steps: int = 3) -> np.ndarray:
    """Compute 2D Markov diffusion manifold embedding (PHATE-inspired spectral diffusion operator)."""
    n = X.shape[0]
    if n < 10:
        return PCA(n_components=2).fit_transform(X)
    # Use PCA pre-reduction to <=15 dims for noise suppression & fast pairwise distances
    n_pre = min(15, X.shape[1], n - 1)
    X_pre = PCA(n_components=n_pre, random_state=42).fit_transform(X)
    dists = cdist(X_pre, X_pre, metric="euclidean")
    # Adaptive bandwidth sigma = median 10th nearest-neighbor distance
    k_nn = min(10, n - 1)
    kth = np.partition(dists, k_nn, axis=1)[:, k_nn]
    sigma = max(float(np.median(kth)), 1e-6)
    K = np.exp(-((dists / sigma) ** 2))
    row_sums = np.maximum(K.sum(axis=1, keepdims=True), 1e-12)
    P = K / row_sums
    # Diffuse t steps
    Pt = np.linalg.matrix_power(P, t_steps)
    # Log-potential transformation (PHATE potential distance) + 2D PCA
    potential = -np.log(np.maximum(Pt, 1e-12))
    emb = PCA(n_components=2, random_state=42).fit_transform(potential)
    return emb


def analyze_single_cell_dataset(
    df: pd.DataFrame,
    config: SingleCellConfig,
) -> dict[str, Any]:
    """Run high-dimensional single-cell phenotyping, gating, cell-cycle & biological-replicate-aware pharmacology."""
    work, source_fmt, detected_features = _standardize_sc_columns(df)
    selected_features = [f for f in config.feature_columns if f in work.columns] or detected_features
    if len(selected_features) < 2:
        raise ValueError("Single-cell phenotyping requires at least 2 numeric cellular feature columns.")

    # Clean numeric feature matrix (median imputation for isolated NaNs, reported transparently)
    X_raw = work[selected_features].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=np.float64)
    nan_count = int(np.isnan(X_raw).sum())
    col_meds = np.nanmedian(X_raw, axis=0)
    inds = np.where(np.isnan(X_raw))
    X_raw[inds] = np.take(col_meds, inds[1])

    # Standardize features relative to vehicle (DMSO) control cells (robust z-score)
    veh_mask = work["control_type"].astype(str).str.lower().isin({"vehicle", "dmso", "negative", "untreated"}).to_numpy()
    if int(np.sum(veh_mask)) < 20:
        veh_mask = (pd.to_numeric(work["concentration"], errors="coerce").fillna(-1) == 0.0).to_numpy()
    ref_X = X_raw[veh_mask] if int(np.sum(veh_mask)) >= 20 else X_raw
    ref_mean = np.mean(ref_X, axis=0)
    ref_sd = np.std(ref_X, axis=0, ddof=1)
    # Feature selection: drop near-zero-variance features
    keep_mask = ref_sd > 1e-9
    kept_features = [f for f, k in zip(selected_features, keep_mask, strict=True) if k]
    X_std = (X_raw[:, keep_mask] - ref_mean[keep_mask]) / ref_sd[keep_mask]
    # Clip extreme standardized values ONLY for embedding/clustering stability (never modifying raw features!)
    X_emb_in = np.clip(X_std, -8.0, 8.0)

    # Phenotypic perturbation distance from DMSO centroid (per cell, Euclidean in vehicle-standardized space)
    pheno_dist = np.linalg.norm(X_emb_in, axis=1) / math.sqrt(max(1, X_emb_in.shape[1]))
    work["_pheno_dist"] = pheno_dist

    # Vehicle-calibrated cell cycle classification
    dna_col = config.dna_feature if config.dna_feature in work.columns else next(
        (c for c in kept_features if "dna" in c.lower() or "dapi" in c.lower() or "hoechst" in c.lower()),
        None,
    )
    edu_col = config.edu_feature if config.edu_feature in work.columns else next(
        (c for c in kept_features if "edu" in c.lower() or "ki67" in c.lower()),
        None,
    )
    cc_thresholds: dict[str, float] = {}
    if dna_col:
        cc_labels, cc_thresholds = _classify_cell_cycle(
            work[dna_col].to_numpy(dtype=np.float64),
            work[edu_col].to_numpy(dtype=np.float64) if edu_col else None,
            veh_mask,
        )
        work["_cell_cycle"] = cc_labels
    else:
        work["_cell_cycle"] = "Unclassified"

    # Interactive 2D Gating evaluated on ALL cells (never only on subsampled visualization points!)
    gate_summaries: list[dict[str, Any]] = []
    first_gate_mask = np.zeros(len(work), dtype=bool)
    for g_idx, gate in enumerate(config.gates):
        if gate.x_feature not in work.columns or gate.y_feature not in work.columns:
            continue
        xv = pd.to_numeric(work[gate.x_feature], errors="coerce").to_numpy(dtype=np.float64)
        yv = pd.to_numeric(work[gate.y_feature], errors="coerce").to_numpy(dtype=np.float64)
        m = np.isfinite(xv) & np.isfinite(yv)
        if gate.x_min is not None:
            m &= xv >= gate.x_min
        if gate.x_max is not None:
            m &= xv <= gate.x_max
        if gate.y_min is not None:
            m &= yv >= gate.y_min
        if gate.y_max is not None:
            m &= yv <= gate.y_max
        if g_idx == 0:
            first_gate_mask = m
        work[f"_gate_{g_idx}"] = m
        gate_summaries.append(
            {
                "name": gate.name,
                "x_feature": gate.x_feature,
                "y_feature": gate.y_feature,
                "n_gated_cells": int(np.sum(m)),
                "pct_gated": round(100.0 * float(np.mean(m)), 2),
            }
        )
    work["_first_gate"] = first_gate_mask

    # Stratified subsample for 2D embedding & clustering if dataset is large
    n_total = len(work)
    rng = np.random.default_rng(config.random_seed)
    if n_total > config.max_embedding_cells:
        sample_idx = np.sort(rng.choice(n_total, size=config.max_embedding_cells, replace=False))
    else:
        sample_idx = np.arange(n_total)

    X_sub = X_emb_in[sample_idx]
    pca = PCA(n_components=min(2, X_sub.shape[1]), random_state=config.random_seed)
    pca_coords = pca.fit_transform(X_sub)
    explained_var = [round(float(v * 100.0), 2) for v in pca.explained_variance_ratio_]

    if config.embedding_method == "diffusion_manifold":
        # Cap diffusion pairwise matrix at 1500 points for interactive speed
        if len(sample_idx) > 1500:
            sub2 = np.sort(rng.choice(len(sample_idx), size=1500, replace=False))
            sample_idx = sample_idx[sub2]
            X_sub = X_emb_in[sample_idx]
            pca_coords = pca.transform(X_sub)
        emb_coords = _diffusion_manifold_2d(X_sub)
    else:
        emb_coords = pca_coords

    k_clust = min(config.n_clusters, max(2, len(X_sub) // 20))
    if config.clustering_method == "gmm":
        clusterer = GaussianMixture(n_components=k_clust, random_state=config.random_seed)
        clusters = clusterer.fit_predict(X_sub)
    else:
        clusterer = KMeans(n_clusters=k_clust, n_init="auto", random_state=config.random_seed)
        clusters = clusterer.fit_predict(X_sub)

    sil = (
        round(float(silhouette_score(X_sub, clusters, sample_size=min(1500, len(X_sub)), random_state=42)), 4)
        if len(np.unique(clusters)) >= 2
        else None
    )

    # Shannon heterogeneity entropy of clusters
    _, counts_c = np.unique(clusters, return_counts=True)
    probs = counts_c / counts_c.sum()
    entropy = float(-np.sum(probs * np.log2(np.maximum(probs, 1e-12))))

    # Build well-level population profiles (preserving biological_replicate — NEVER fitting on individual cells!)
    well_rows = []
    for (pid, well, comp, conc, unit, ctype, cl, bio_rep), grp in work.groupby(
        ["plate_id", "well", "compound", "concentration", "concentration_unit", "control_type", "cell_line", "biological_replicate"],
        dropna=False,
    ):
        n_cells = len(grp)
        cc_vc = grp["_cell_cycle"].value_counts()
        well_rows.append(
            {
                "plate_id": str(pid),
                "well": str(well),
                "compound": str(comp),
                "concentration": float(conc) if pd.notna(conc) else 0.0,
                "concentration_unit": str(unit or "uM"),
                "control_type": str(ctype or "treatment"),
                "cell_line": str(cl or ""),
                "time_point": "Endpoint",
                "biological_replicate": str(bio_rep or "BioRep_1"),
                "technical_replicate": "1",
                "cell_count": n_cells,
                "pct_sub_g1": round(100.0 * float(cc_vc.get("Sub-G1", 0)) / n_cells, 3),
                "pct_g1": round(100.0 * float(cc_vc.get("G1", 0)) / n_cells, 3),
                "pct_s": round(100.0 * float(cc_vc.get("S", 0)) / n_cells, 3),
                "pct_g2m": round(100.0 * float(cc_vc.get("G2/M", 0)) / n_cells, 3),
                "pct_polyploid": round(100.0 * float(cc_vc.get("Polyploid", 0)) / n_cells, 3),
                "pct_gated_first": round(100.0 * float(grp["_first_gate"].mean()), 3),
                "phenotypic_distance": round(float(grp["_pheno_dist"].mean()), 4),
            }
        )
    well_df = pd.DataFrame(well_rows)

    # Biological-replicate-aware subpopulation pharmacology
    target_col = config.pharmacology_target
    pharm_summary = None
    if len(well_df) >= 4 and target_col in well_df.columns:
        sc_map = {
            "plate_id": "plate_id",
            "well": "well",
            "compound": "compound",
            "concentration": "concentration",
            "concentration_unit": "concentration_unit",
            "response": target_col,
            "control_type": "control_type",
            "cell_line": "cell_line",
            "time_point": "time_point",
            "biological_replicate": "biological_replicate",
            "technical_replicate": "technical_replicate",
        }
        pharm_res = run_pharmacology_analysis(
            well_df,
            sc_map,
            PharmacologyConfig(
                normalization_method="raw",
                subtract_blank=False,
                response_direction="increasing" if target_col != "pct_g1" else "decreasing",
                model_type="4pl",
                bootstrap_n=40,
            ),
        )
        pharm_summary = {
            "target_endpoint": target_col,
            "statistical_unit_note": "Fitted on well-level population fractions with biological_replicate-aware statistics; individual cells are never treated as independent replicates.",
            "ranking_table": pharm_res["ranking_table"],
            "curves": [
                {
                    "series_id": c["series_id"],
                    "compound": c["compound"],
                    "cell_line": c["cell_line"],
                    "potency_label": c["potency_label"],
                    "relative_potency_display": c["metrics"]["relative_ic50"]["display_text"],
                    "r_squared": c["fit"]["r_squared"],
                    "replicate_summaries": c["replicate_summaries"],
                    "prediction_grid": c["prediction_grid"],
                }
                for c in pharm_res["curves"]
            ],
        }

    # Global cell-cycle breakdown by condition
    cc_by_condition = (
        well_df.groupby(["compound", "concentration"], as_index=False)[
            ["cell_count", "pct_sub_g1", "pct_g1", "pct_s", "pct_g2m", "pct_polyploid", "phenotypic_distance"]
        ]
        .mean()
        .round(3)
        .to_dict(orient="records")
    )

    # Top PCA loadings
    loadings = []
    if hasattr(pca, "components_") and pca.components_.shape[0] >= 2:
        for feat, l1, l2 in zip(kept_features, pca.components_[0], pca.components_[1], strict=True):
            loadings.append(
                {
                    "feature": feat,
                    "pc1_loading": round(float(l1), 4),
                    "pc2_loading": round(float(l2), 4),
                    "magnitude": round(float(math.hypot(l1, l2)), 4),
                }
            )
        loadings.sort(key=lambda d: d["magnitude"], reverse=True)

    sub_df = work.iloc[sample_idx]
    embedding_points = {
        "x": [round(float(v), 4) for v in emb_coords[:, 0]],
        "y": [round(float(v), 4) for v in emb_coords[:, 1]],
        "cluster": [int(c) for c in clusters],
        "cell_cycle": sub_df["_cell_cycle"].astype(str).tolist(),
        "compound": sub_df["compound"].astype(str).tolist(),
        "concentration": [float(v) if pd.notna(v) else 0.0 for v in sub_df["concentration"].tolist()],
        "phenotypic_distance": [round(float(v), 3) for v in sub_df["_pheno_dist"].tolist()],
        "dna": [round(float(v), 2) for v in sub_df[dna_col].tolist()] if dna_col else [],
        "edu": [round(float(v), 2) for v in sub_df[edu_col].tolist()] if edu_col else [],
    }

    return {
        "module_id": "single_cell_phenotyping",
        "module_version": "0.4.0",
        "source_format_detected": source_fmt,
        "total_cells": n_total,
        "embedded_cells": int(len(sample_idx)),
        "total_wells": int(len(well_df)),
        "features_used": kept_features,
        "imputed_nan_values": nan_count,
        "embedding": {
            "method": config.embedding_method,
            "pca_explained_variance_pct": explained_var,
            "top_loadings": loadings[:12],
            "points": embedding_points,
        },
        "clustering": {
            "method": config.clustering_method,
            "n_clusters": k_clust,
            "silhouette_score": sil,
            "shannon_entropy_bits": round(entropy, 4),
            "cluster_sizes": {f"Cluster_{int(k)}": int(v) for k, v in zip(*np.unique(clusters, return_counts=True), strict=True)},
        },
        "cell_cycle": {
            "dna_feature": dna_col,
            "edu_feature": edu_col,
            "thresholds": cc_thresholds,
            "by_condition": cc_by_condition,
        },
        "gates": gate_summaries,
        "well_profiles": well_rows,
        "population_pharmacology": pharm_summary,
    }


def generate_synthetic_single_cell_dataset(
    n_cells_per_well: int = 250,
    seed: int = 2026,
) -> pl.DataFrame:
    """Generate deterministic multi-replicate synthetic HCI single-cell oncology dataset (3 bio reps × 8 doses + DMSO).

    Models an ATR/CHK1 inhibitor inducing G2/M arrest at intermediate doses (~0.1–0.3 uM) and
    Sub-G1 apoptosis + elevated gamma-H2AX foci at higher doses (>= 1.0 uM).
    """
    rng = np.random.default_rng(seed)
    concs = [0.0, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0]
    rows: list[dict[str, Any]] = []

    for rep in range(1, 4):
        pid = f"HCI_Plate_Rep{rep}"
        for ci, conc in enumerate(concs):
            well = f"{'A' if conc == 0 else 'B'}{ci + 1:02d}"
            # Dose-dependent subpopulation fractions
            if conc == 0:
                p_subg1, p_g1, p_s, p_g2m = 0.03, 0.56, 0.25, 0.16
            else:
                # Sub-G1 rises with EC50 = 0.8 uM; G2/M peaks at mid doses
                p_subg1 = 0.03 + 0.52 / (1.0 + (0.8 / conc) ** 1.4)
                g2m_boost = 0.38 * math.exp(-((math.log10(conc) - math.log10(0.2)) ** 2) / 0.6)
                rem = max(0.05, 1.0 - p_subg1)
                p_g2m = min(rem * 0.75, 0.16 + g2m_boost)
                p_s = max(0.02, (rem - p_g2m) * (0.30 / (1.0 + conc / 0.5)))
                p_g1 = max(0.01, rem - p_g2m - p_s)

            probs = np.array([p_subg1, p_g1, p_s, p_g2m], dtype=np.float64)
            probs /= probs.sum()
            states = rng.choice(["Sub-G1", "G1", "S", "G2/M"], size=n_cells_per_well, p=probs)

            for st in states:
                if st == "Sub-G1":
                    dna = rng.normal(420.0, 75.0)
                    edu = rng.normal(110.0, 22.0)
                    area = rng.normal(95.0, 18.0)
                    gh2ax = rng.normal(920.0, 150.0)
                    circ = rng.normal(0.68, 0.08)
                elif st == "G1":
                    dna = rng.normal(1000.0, 85.0)
                    edu = rng.normal(125.0, 25.0)
                    area = rng.normal(165.0, 24.0)
                    gh2ax = rng.normal(150.0 + 180.0 * (conc / (conc + 0.5)), 40.0)
                    circ = rng.normal(0.86, 0.04)
                elif st == "S":
                    dna = rng.uniform(1180.0, 1820.0)
                    edu = rng.normal(640.0, 110.0)
                    area = rng.normal(195.0, 26.0)
                    gh2ax = rng.normal(240.0 + 420.0 * (conc / (conc + 0.25)), 65.0)
                    circ = rng.normal(0.84, 0.05)
                else:  # G2/M
                    dna = rng.normal(2000.0, 120.0)
                    edu = rng.normal(145.0, 30.0)
                    area = rng.normal(240.0, 32.0)
                    gh2ax = rng.normal(320.0 + 350.0 * (conc / (conc + 0.3)), 75.0)
                    circ = rng.normal(0.89, 0.04)

                rows.append(
                    {
                        "plate_id": pid,
                        "well": well,
                        "compound": "DMSO" if conc == 0 else "ONC-101_ATRi",
                        "concentration": conc,
                        "concentration_unit": "uM",
                        "control_type": "vehicle" if conc == 0 else "treatment",
                        "cell_line": "MDA-MB-231",
                        "biological_replicate": f"BioRep_{rep}",
                        "dna_integrated_intensity": round(max(80.0, float(dna)), 2),
                        "edu_mean_intensity": round(max(20.0, float(edu)), 2),
                        "nuclear_area_um2": round(max(30.0, float(area)), 2),
                        "gamma_h2ax_intensity": round(max(20.0, float(gh2ax)), 2),
                        "nuclear_circularity": round(float(np.clip(circ, 0.2, 1.0)), 4),
                    }
                )
    return pl.DataFrame(rows)
