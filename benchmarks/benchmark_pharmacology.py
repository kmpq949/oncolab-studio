"""Synthetic performance benchmark suite for OncoLab Studio v0.1.0.

Measures real ingestion, Parquet caching, DuckDB pagination, and pharmacology fitting timings
across synthetic datasets of increasing size. Never fabricates numbers; prints and optionally saves
actual measured workstation timings.
"""

from __future__ import annotations

import json
import platform
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil

from backend.data_import.engine import commit_dataset, query_dataset_page
from backend.modules.pharmacology.models import PharmacologyConfig
from backend.modules.pharmacology.pipeline import run_pharmacology_analysis
from backend.projects.database import ProjectRepository


def _build_synthetic_dataset(n_rows: int, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n_plates = max(1, n_rows // 96)
    concs = [30.0 / (3.0**i) for i in range(8)]
    rows = []
    for p in range(n_plates):
        pid = f"Plate_{p + 1:04d}"
        cl = "MDA-MB-231" if p % 2 == 0 else "MCF-7"
        bio = f"Rep_{(p % 3) + 1}"
        # 8 vehicle + 8 positive + 80 treatment = 96 wells per plate
        for i in range(8):
            rows.append(
                {
                    "plate_id": pid,
                    "well": f"{chr(65 + i)}01",
                    "compound": "DMSO",
                    "concentration": 0.0,
                    "concentration_unit": "uM",
                    "control_type": "vehicle",
                    "cell_line": cl,
                    "time_point": "72h",
                    "biological_replicate": bio,
                    "response": float(rng.normal(100000.0, 2500.0)),
                }
            )
            rows.append(
                {
                    "plate_id": pid,
                    "well": f"{chr(65 + i)}12",
                    "compound": "Staurosporine",
                    "concentration": 10.0,
                    "concentration_unit": "uM",
                    "control_type": "positive",
                    "cell_line": cl,
                    "time_point": "72h",
                    "biological_replicate": bio,
                    "response": float(rng.normal(2500.0, 300.0)),
                }
            )
        for ci, conc in enumerate(concs):
            for r in range(8):
                comp = f"CMPD_{(r // 2) + 1:02d}"
                ic50 = 0.1 * (2.5 ** (r // 2))
                expected = 5000.0 + 95000.0 / (1.0 + (conc / ic50) ** 1.2)
                rows.append(
                    {
                        "plate_id": pid,
                        "well": f"{chr(65 + r)}{ci + 2:02d}",
                        "compound": comp,
                        "concentration": conc,
                        "concentration_unit": "uM",
                        "control_type": "treatment",
                        "cell_line": cl,
                        "time_point": "72h",
                        "biological_replicate": bio,
                        "response": float(max(100.0, rng.normal(expected, 2500.0))),
                    }
                )
    return pd.DataFrame(rows[:n_rows])


def run_benchmarks(sizes: list[int] | None = None) -> dict:
    sizes = sizes or [960, 4800, 19200]
    proc = psutil.Process()
    results = []
    large_table_results = []

    with tempfile.TemporaryDirectory(prefix="oncolab_bench_") as tmp:
        tmp_path = Path(tmp)
        repo = ProjectRepository(tmp_path / "bench.sqlite3", tmp_path / "projects")
        proj = repo.create_project(name="Benchmark Project", code="BENCH")

        for n in sizes:
            df = _build_synthetic_dataset(n)
            csv_bytes = df.to_csv(index=False).encode("utf-8")

            t0 = time.perf_counter()
            ds = commit_dataset(
                repo,
                project_id=proj["id"],
                experiment_id=None,
                raw_bytes=csv_bytes,
                filename=f"bench_{n}.csv",
                dataset_name=f"Bench {n}",
            )
            ingest_s = time.perf_counter() - t0

            t1 = time.perf_counter()
            page = query_dataset_page(ds["parquet_path"], offset=0, limit=100, search="CMPD_01")
            query_ms = (time.perf_counter() - t1) * 1000.0

            t2 = time.perf_counter()
            pharm = run_pharmacology_analysis(
                df,
                ds["mapping"],
                PharmacologyConfig(
                    normalization_method="percent_viability",
                    subtract_blank=False,
                    bootstrap_n=0,
                    fit_individual_biological_replicates=False,
                ),
            )
            fit_s = time.perf_counter() - t2
            rss_mb = proc.memory_info().rss / (1024 * 1024)

            results.append(
                {
                    "rows": int(len(df)),
                    "plates": int(len(pharm["qc_summary"]["plates"])),
                    "series_fitted": int(len(pharm["curves"])),
                    "csv_size_mb": round(len(csv_bytes) / (1024 * 1024), 2),
                    "parquet_size_mb": round(Path(ds["parquet_path"]).stat().st_size / (1024 * 1024), 2),
                    "ingest_to_parquet_sec": round(ingest_s, 3),
                    "duckdb_search_page_ms": round(query_ms, 2),
                    "matched_rows_sample": page["filtered_rows"],
                    "pharmacology_fit_sec": round(fit_s, 3),
                    "process_rss_mb": round(rss_mb, 1),
                }
            )

        # Large-dataset Polars Parquet + DuckDB server-side pagination benchmark (100k & 500k rows)
        import polars as pl

        rng = np.random.default_rng(7)
        for big_n in (100_000, 500_000):
            pq_path = tmp_path / f"large_{big_n}.parquet"
            t0 = time.perf_counter()
            big_df = pl.DataFrame(
                {
                    "_row_id": np.arange(1, big_n + 1, dtype=np.int64),
                    "plate_id": [f"P{(i % 200) + 1:03d}" for i in range(big_n)],
                    "well": [f"{chr(65 + (i % 8))}{(i % 12) + 1:02d}" for i in range(big_n)],
                    "compound": [f"CMPD_{(i % 50) + 1:02d}" for i in range(big_n)],
                    "concentration": rng.uniform(0.001, 30.0, size=big_n),
                    "response": rng.normal(50000.0, 12000.0, size=big_n),
                }
            )
            big_df.write_parquet(pq_path, compression="zstd")
            write_s = time.perf_counter() - t0

            t1 = time.perf_counter()
            page = query_dataset_page(pq_path, offset=1000, limit=100, search="CMPD_07")
            q_ms = (time.perf_counter() - t1) * 1000.0
            large_table_results.append(
                {
                    "rows": big_n,
                    "parquet_size_mb": round(pq_path.stat().st_size / (1024 * 1024), 2),
                    "parquet_write_sec": round(write_s, 3),
                    "duckdb_search_page_ms": round(q_ms, 2),
                    "matched_rows": page["filtered_rows"],
                    "process_rss_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
                }
            )

    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cpu_count": psutil.cpu_count(logical=True),
        "pharmacology_benchmarks": results,
        "large_parquet_duckdb_benchmarks": large_table_results,
    }


if __name__ == "__main__":
    report = run_benchmarks()
    print(json.dumps(report, indent=2))
