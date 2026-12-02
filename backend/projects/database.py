"""SQLite metadata database & immutable-original project repository for OncoLab Studio.

Large tabular datasets are stored strictly in Parquet files on disk (never as BLOBs inside SQLite).
Original imported files are preserved read-only with SHA-256 checksums.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import uuid
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend import __version__
from backend.core.security import compute_sha256_file


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    lead_scientist TEXT DEFAULT '',
    metadata_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS studies (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS experiments (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    study_id TEXT REFERENCES studies(id) ON DELETE SET NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    experiment_date TEXT DEFAULT '',
    scientist TEXT DEFAULT '',
    cell_line TEXT DEFAULT '',
    tissue_origin TEXT DEFAULT '',
    genotype TEXT DEFAULT '',
    passage_number TEXT DEFAULT '',
    assay_type TEXT DEFAULT 'CellTiter-Glo',
    endpoint TEXT DEFAULT 'Viability',
    instrument TEXT DEFAULT '',
    reagent_lot TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    custom_metadata_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS datasets (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    experiment_id TEXT REFERENCES experiments(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    dataset_type TEXT NOT NULL, -- assay_data | plate_map | merged
    adapter_id TEXT DEFAULT 'generic_tabular',
    original_filename TEXT NOT NULL,
    raw_file_path TEXT NOT NULL,
    parquet_path TEXT NOT NULL,
    sha256_checksum TEXT NOT NULL,
    row_count INTEGER NOT NULL DEFAULT 0,
    col_count INTEGER NOT NULL DEFAULT 0,
    columns_json TEXT DEFAULT '[]',
    mapping_json TEXT DEFAULT '{}',
    validation_report_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_templates (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    adapter_id TEXT NOT NULL DEFAULT 'generic_tabular',
    description TEXT DEFAULT '',
    column_mapping_json TEXT NOT NULL DEFAULT '{}',
    options_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS analysis_runs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    experiment_id TEXT REFERENCES experiments(id) ON DELETE CASCADE,
    module_id TEXT NOT NULL,
    module_version TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL, -- pending | running | completed | failed | cancelled
    software_version TEXT NOT NULL,
    input_dataset_id TEXT REFERENCES datasets(id) ON DELETE SET NULL,
    input_checksums_json TEXT DEFAULT '{}',
    parameters_json TEXT DEFAULT '{}',
    normalization_method TEXT DEFAULT '',
    excluded_observations_json TEXT DEFAULT '[]',
    warnings_json TEXT DEFAULT '[]',
    summary_metrics_json TEXT DEFAULT '{}',
    results_path TEXT DEFAULT '',
    output_files_json TEXT DEFAULT '[]',
    parent_run_id TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    completed_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL, -- queued | running | completed | failed | cancelled | interrupted
    progress REAL NOT NULL DEFAULT 0.0,
    stage TEXT DEFAULT '',
    payload_json TEXT DEFAULT '{}',
    result_json TEXT DEFAULT '{}',
    error TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    project_id TEXT,
    experiment_id TEXT,
    analysis_run_id TEXT,
    actor TEXT NOT NULL DEFAULT 'local_scientist',
    action TEXT NOT NULL,
    details_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_experiments_project ON experiments(project_id);
CREATE INDEX IF NOT EXISTS idx_datasets_experiment ON datasets(experiment_id);
CREATE INDEX IF NOT EXISTS idx_runs_project ON analysis_runs(project_id);
CREATE INDEX IF NOT EXISTS idx_runs_experiment ON analysis_runs(experiment_id);
CREATE INDEX IF NOT EXISTS idx_audit_project ON audit_events(project_id);
"""


class ProjectRepository:
    """Thread-safe SQLite metadata repository + structured project storage."""

    def __init__(self, db_path: Path, projects_dir: Path) -> None:
        self.db_path = db_path.resolve()
        self.projects_dir = projects_dir.resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(SCHEMA_SQL)
            # Recover any jobs that were left running during an abrupt shutdown
            conn.execute(
                """
                UPDATE jobs
                SET status = 'interrupted',
                    stage = 'Recovered after previous server restart',
                    updated_at = ?
                WHERE status IN ('queued', 'running')
                """,
                (utc_now(),),
            )

    def project_root(self, project_id: str) -> Path:
        root = self.projects_dir / project_id
        for sub in ("raw", "datasets", "runs", "archives"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        return root

    def log_audit(
        self,
        action: str,
        *,
        project_id: str | None = None,
        experiment_id: str | None = None,
        analysis_run_id: str | None = None,
        actor: str = "local_scientist",
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ev_id = new_id("aud")
        now = utc_now()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO audit_events (id, project_id, experiment_id, analysis_run_id, actor, action, details_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev_id,
                    project_id,
                    experiment_id,
                    analysis_run_id,
                    actor,
                    action,
                    json.dumps(details or {}),
                    now,
                ),
            )
        return {
            "id": ev_id,
            "project_id": project_id,
            "experiment_id": experiment_id,
            "analysis_run_id": analysis_run_id,
            "actor": actor,
            "action": action,
            "details": details or {},
            "created_at": now,
        }

    # --- Dashboard stats ---
    def get_workspace_summary(self) -> dict[str, Any]:
        with self._conn() as conn:
            counts = {
                "projects": conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0],
                "studies": conn.execute("SELECT COUNT(*) FROM studies").fetchone()[0],
                "experiments": conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0],
                "datasets": conn.execute("SELECT COUNT(*) FROM datasets").fetchone()[0],
                "analysis_runs": conn.execute("SELECT COUNT(*) FROM analysis_runs").fetchone()[0],
            }
            recent_projects = [
                self._row_to_project(r)
                for r in conn.execute(
                    "SELECT * FROM projects ORDER BY updated_at DESC LIMIT 6"
                ).fetchall()
            ]
            recent_runs = [
                self._row_to_run(r)
                for r in conn.execute(
                    "SELECT * FROM analysis_runs ORDER BY created_at DESC LIMIT 8"
                ).fetchall()
            ]
        return {
            "counts": counts,
            "recent_projects": recent_projects,
            "recent_runs": recent_runs,
        }

    # --- Projects ---
    def _row_to_project(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
        return d

    def create_project(
        self,
        *,
        name: str,
        code: str = "",
        description: str = "",
        lead_scientist: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        pid = new_id("prj")
        now = utc_now()
        code_clean = code.strip() or f"ONC-{pid[-4:].upper()}"
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO projects (id, code, name, description, lead_scientist, metadata_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    code_clean,
                    name.strip(),
                    description.strip(),
                    lead_scientist.strip(),
                    json.dumps(metadata or {}),
                    now,
                    now,
                ),
            )
        self.project_root(pid)
        self.log_audit("project_created", project_id=pid, details={"name": name, "code": code_clean})
        return self.get_project(pid)  # type: ignore[return-value]

    def list_projects(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
            projects = []
            for r in rows:
                p = self._row_to_project(r)
                p["experiment_count"] = conn.execute(
                    "SELECT COUNT(*) FROM experiments WHERE project_id = ?", (p["id"],)
                ).fetchone()[0]
                p["dataset_count"] = conn.execute(
                    "SELECT COUNT(*) FROM datasets WHERE project_id = ?", (p["id"],)
                ).fetchone()[0]
                p["run_count"] = conn.execute(
                    "SELECT COUNT(*) FROM analysis_runs WHERE project_id = ?", (p["id"],)
                ).fetchone()[0]
                projects.append(p)
            return projects

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                return None
            p = self._row_to_project(row)
            p["studies"] = [
                dict(s)
                for s in conn.execute(
                    "SELECT * FROM studies WHERE project_id = ? ORDER BY created_at DESC",
                    (project_id,),
                ).fetchall()
            ]
            p["experiments"] = [
                self._row_to_experiment(e)
                for e in conn.execute(
                    "SELECT * FROM experiments WHERE project_id = ? ORDER BY updated_at DESC",
                    (project_id,),
                ).fetchall()
            ]
            return p

    def touch_project(self, project_id: str) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (utc_now(), project_id))

    # --- Studies ---
    def create_study(
        self,
        *,
        project_id: str,
        name: str,
        code: str = "",
        description: str = "",
    ) -> dict[str, Any]:
        sid = new_id("std")
        now = utc_now()
        code_clean = code.strip() or f"STD-{sid[-4:].upper()}"
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO studies (id, project_id, code, name, description, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (sid, project_id, code_clean, name.strip(), description.strip(), now),
            )
            row = conn.execute("SELECT * FROM studies WHERE id = ?", (sid,)).fetchone()
        self.touch_project(project_id)
        return dict(row)

    # --- Experiments ---
    def _row_to_experiment(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["custom_metadata"] = json.loads(d.pop("custom_metadata_json") or "{}")
        return d

    def create_experiment(
        self,
        *,
        project_id: str,
        name: str,
        study_id: str | None = None,
        code: str = "",
        experiment_date: str = "",
        scientist: str = "",
        cell_line: str = "",
        tissue_origin: str = "",
        genotype: str = "",
        passage_number: str = "",
        assay_type: str = "CellTiter-Glo",
        endpoint: str = "Viability",
        instrument: str = "",
        reagent_lot: str = "",
        notes: str = "",
        custom_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        eid = new_id("exp")
        now = utc_now()
        code_clean = code.strip() or f"EXP-{eid[-4:].upper()}"
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO experiments (
                    id, project_id, study_id, code, name, experiment_date, scientist, cell_line,
                    tissue_origin, genotype, passage_number, assay_type, endpoint, instrument,
                    reagent_lot, notes, custom_metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eid,
                    project_id,
                    study_id or None,
                    code_clean,
                    name.strip(),
                    experiment_date.strip(),
                    scientist.strip(),
                    cell_line.strip(),
                    tissue_origin.strip(),
                    genotype.strip(),
                    str(passage_number).strip(),
                    assay_type.strip(),
                    endpoint.strip(),
                    instrument.strip(),
                    reagent_lot.strip(),
                    notes.strip(),
                    json.dumps(custom_metadata or {}),
                    now,
                    now,
                ),
            )
        self.touch_project(project_id)
        self.log_audit(
            "experiment_created",
            project_id=project_id,
            experiment_id=eid,
            details={"name": name, "assay_type": assay_type, "cell_line": cell_line},
        )
        return self.get_experiment(eid)  # type: ignore[return-value]

    def list_experiments(self, project_id: str | None = None) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if project_id:
                rows = conn.execute(
                    "SELECT * FROM experiments WHERE project_id = ? ORDER BY updated_at DESC",
                    (project_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM experiments ORDER BY updated_at DESC").fetchall()
            return [self._row_to_experiment(r) for r in rows]

    def get_experiment(self, experiment_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM experiments WHERE id = ?", (experiment_id,)).fetchone()
            if row is None:
                return None
            exp = self._row_to_experiment(row)
            exp["datasets"] = [
                self._row_to_dataset(d)
                for d in conn.execute(
                    "SELECT * FROM datasets WHERE experiment_id = ? ORDER BY created_at DESC",
                    (experiment_id,),
                ).fetchall()
            ]
            exp["analysis_runs"] = [
                self._row_to_run(r)
                for r in conn.execute(
                    "SELECT * FROM analysis_runs WHERE experiment_id = ? ORDER BY created_at DESC",
                    (experiment_id,),
                ).fetchall()
            ]
            return exp

    def update_experiment(self, experiment_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "name",
            "experiment_date",
            "scientist",
            "cell_line",
            "tissue_origin",
            "genotype",
            "passage_number",
            "assay_type",
            "endpoint",
            "instrument",
            "reagent_lot",
            "notes",
            "study_id",
        }
        sets: list[str] = ["updated_at = ?"]
        vals: list[Any] = [utc_now()]
        for k, v in patch.items():
            if k in allowed:
                sets.append(f"{k} = ?")
                vals.append(v)
            elif k == "custom_metadata" and isinstance(v, dict):
                sets.append("custom_metadata_json = ?")
                vals.append(json.dumps(v))
        vals.append(experiment_id)
        with self._conn() as conn:
            conn.execute(f"UPDATE experiments SET {', '.join(sets)} WHERE id = ?", vals)
        return self.get_experiment(experiment_id)

    # --- Datasets ---
    def _row_to_dataset(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["columns"] = json.loads(d.pop("columns_json") or "[]")
        d["mapping"] = json.loads(d.pop("mapping_json") or "{}")
        d["validation_report"] = json.loads(d.pop("validation_report_json") or "{}")
        return d

    def create_dataset(
        self,
        *,
        dataset_id: str,
        project_id: str,
        experiment_id: str | None,
        name: str,
        dataset_type: str,
        adapter_id: str,
        original_filename: str,
        raw_file_path: Path,
        parquet_path: Path,
        sha256_checksum: str,
        row_count: int,
        col_count: int,
        columns: list[dict[str, Any]],
        mapping: dict[str, Any],
        validation_report: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO datasets (
                    id, project_id, experiment_id, name, dataset_type, adapter_id, original_filename,
                    raw_file_path, parquet_path, sha256_checksum, row_count, col_count,
                    columns_json, mapping_json, validation_report_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dataset_id,
                    project_id,
                    experiment_id,
                    name,
                    dataset_type,
                    adapter_id,
                    original_filename,
                    str(raw_file_path),
                    str(parquet_path),
                    sha256_checksum,
                    row_count,
                    col_count,
                    json.dumps(columns),
                    json.dumps(mapping),
                    json.dumps(validation_report),
                    now,
                ),
            )
        self.touch_project(project_id)
        self.log_audit(
            "dataset_imported",
            project_id=project_id,
            experiment_id=experiment_id,
            details={
                "dataset_id": dataset_id,
                "dataset_type": dataset_type,
                "filename": original_filename,
                "sha256": sha256_checksum,
                "row_count": row_count,
            },
        )
        return self.get_dataset(dataset_id)  # type: ignore[return-value]

    def get_dataset(self, dataset_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
            return self._row_to_dataset(row) if row else None

    def list_datasets(
        self, *, project_id: str | None = None, experiment_id: str | None = None
    ) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if experiment_id:
                rows = conn.execute(
                    "SELECT * FROM datasets WHERE experiment_id = ? ORDER BY created_at DESC",
                    (experiment_id,),
                ).fetchall()
            elif project_id:
                rows = conn.execute(
                    "SELECT * FROM datasets WHERE project_id = ? ORDER BY created_at DESC",
                    (project_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM datasets ORDER BY created_at DESC").fetchall()
            return [self._row_to_dataset(r) for r in rows]

    def update_dataset_mapping(
        self,
        dataset_id: str,
        mapping: dict[str, Any],
        validation_report: dict[str, Any],
    ) -> dict[str, Any] | None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE datasets SET mapping_json = ?, validation_report_json = ? WHERE id = ?",
                (json.dumps(mapping), json.dumps(validation_report), dataset_id),
            )
        return self.get_dataset(dataset_id)

    # --- Import templates ---
    def save_import_template(
        self,
        *,
        name: str,
        adapter_id: str,
        description: str,
        column_mapping: dict[str, Any],
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        tid = new_id("tpl")
        now = utc_now()
        with self._conn() as conn:
            existing = conn.execute(
                "SELECT id FROM import_templates WHERE name = ?", (name.strip(),)
            ).fetchone()
            if existing:
                tid = existing["id"]
                conn.execute(
                    """
                    UPDATE import_templates
                    SET adapter_id = ?, description = ?, column_mapping_json = ?, options_json = ?
                    WHERE id = ?
                    """,
                    (
                        adapter_id,
                        description,
                        json.dumps(column_mapping),
                        json.dumps(options or {}),
                        tid,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO import_templates (id, name, adapter_id, description, column_mapping_json, options_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tid,
                        name.strip(),
                        adapter_id,
                        description,
                        json.dumps(column_mapping),
                        json.dumps(options or {}),
                        now,
                    ),
                )
            row = conn.execute("SELECT * FROM import_templates WHERE id = ?", (tid,)).fetchone()
        d = dict(row)
        d["column_mapping"] = json.loads(d.pop("column_mapping_json") or "{}")
        d["options"] = json.loads(d.pop("options_json") or "{}")
        return d

    def list_import_templates(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM import_templates ORDER BY created_at DESC").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["column_mapping"] = json.loads(d.pop("column_mapping_json") or "{}")
                d["options"] = json.loads(d.pop("options_json") or "{}")
                out.append(d)
            return out

    # --- Analysis Runs ---
    def _row_to_run(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["input_checksums"] = json.loads(d.pop("input_checksums_json") or "{}")
        d["parameters"] = json.loads(d.pop("parameters_json") or "{}")
        d["excluded_observations"] = json.loads(d.pop("excluded_observations_json") or "[]")
        d["warnings"] = json.loads(d.pop("warnings_json") or "[]")
        d["summary_metrics"] = json.loads(d.pop("summary_metrics_json") or "{}")
        d["output_files"] = json.loads(d.pop("output_files_json") or "[]")
        return d

    def create_analysis_run(
        self,
        *,
        run_id: str,
        project_id: str,
        experiment_id: str | None,
        module_id: str,
        module_version: str,
        name: str,
        status: str,
        input_dataset_id: str | None,
        input_checksums: dict[str, str],
        parameters: dict[str, Any],
        normalization_method: str,
        excluded_observations: list[dict[str, Any]],
        warnings: list[str],
        summary_metrics: dict[str, Any],
        results_path: Path,
        output_files: list[str],
        parent_run_id: str = "",
    ) -> dict[str, Any]:
        now = utc_now()
        completed_at = now if status == "completed" else ""
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO analysis_runs (
                    id, project_id, experiment_id, module_id, module_version, name, status,
                    software_version, input_dataset_id, input_checksums_json, parameters_json,
                    normalization_method, excluded_observations_json, warnings_json,
                    summary_metrics_json, results_path, output_files_json, parent_run_id,
                    created_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    project_id,
                    experiment_id,
                    module_id,
                    module_version,
                    name,
                    status,
                    __version__,
                    input_dataset_id,
                    json.dumps(input_checksums),
                    json.dumps(parameters),
                    normalization_method,
                    json.dumps(excluded_observations),
                    json.dumps(warnings),
                    json.dumps(summary_metrics),
                    str(results_path),
                    json.dumps(output_files),
                    parent_run_id,
                    now,
                    completed_at,
                ),
            )
        self.touch_project(project_id)
        self.log_audit(
            "analysis_run_recorded",
            project_id=project_id,
            experiment_id=experiment_id,
            analysis_run_id=run_id,
            details={
                "module_id": module_id,
                "normalization_method": normalization_method,
                "n_excluded": len(excluded_observations),
                "parent_run_id": parent_run_id,
            },
        )
        return self.get_analysis_run(run_id)  # type: ignore[return-value]

    def get_analysis_run(self, run_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM analysis_runs WHERE id = ?", (run_id,)).fetchone()
            return self._row_to_run(row) if row else None

    def list_analysis_runs(
        self, *, project_id: str | None = None, experiment_id: str | None = None
    ) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if experiment_id:
                rows = conn.execute(
                    "SELECT * FROM analysis_runs WHERE experiment_id = ? ORDER BY created_at DESC",
                    (experiment_id,),
                ).fetchall()
            elif project_id:
                rows = conn.execute(
                    "SELECT * FROM analysis_runs WHERE project_id = ? ORDER BY created_at DESC",
                    (project_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM analysis_runs ORDER BY created_at DESC").fetchall()
            return [self._row_to_run(r) for r in rows]

    def list_audit_events(self, project_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if project_id:
                rows = conn.execute(
                    "SELECT * FROM audit_events WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
                    (project_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM audit_events ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["details"] = json.loads(d.pop("details_json") or "{}")
                out.append(d)
            return out

    # --- Jobs table ---
    def upsert_job(
        self,
        *,
        job_id: str,
        job_type: str,
        status: str,
        progress: float,
        stage: str,
        payload: dict[str, Any] | None = None,
        result: dict[str, Any] | None = None,
        error: str = "",
    ) -> dict[str, Any]:
        now = utc_now()
        with self._conn() as conn:
            exists = conn.execute("SELECT id FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if exists:
                conn.execute(
                    """
                    UPDATE jobs SET status = ?, progress = ?, stage = ?, result_json = ?, error = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (status, progress, stage, json.dumps(result or {}), error, now, job_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO jobs (id, job_type, status, progress, stage, payload_json, result_json, error, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        job_type,
                        status,
                        progress,
                        stage,
                        json.dumps(payload or {}),
                        json.dumps(result or {}),
                        error,
                        now,
                        now,
                    ),
                )
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        d = dict(row)
        d["payload"] = json.loads(d.pop("payload_json") or "{}")
        d["result"] = json.loads(d.pop("result_json") or "{}")
        return d

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            d = dict(row)
            d["payload"] = json.loads(d.pop("payload_json") or "{}")
            d["result"] = json.loads(d.pop("result_json") or "{}")
            return d

    def list_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["payload"] = json.loads(d.pop("payload_json") or "{}")
                d["result"] = json.loads(d.pop("result_json") or "{}")
                out.append(d)
            return out

    # --- Self-contained project archive export & reopen ---
    def export_project_archive(self, project_id: str) -> Path:
        project = self.get_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")
        p_root = self.project_root(project_id)
        archive_path = p_root / "archives" / f"{project['code']}_{project_id}.oncolab.zip"

        with self._conn() as conn:
            studies = [
                dict(r)
                for r in conn.execute("SELECT * FROM studies WHERE project_id = ?", (project_id,)).fetchall()
            ]
            experiments = [
                dict(r)
                for r in conn.execute("SELECT * FROM experiments WHERE project_id = ?", (project_id,)).fetchall()
            ]
            datasets = [
                dict(r)
                for r in conn.execute("SELECT * FROM datasets WHERE project_id = ?", (project_id,)).fetchall()
            ]
            runs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM analysis_runs WHERE project_id = ?", (project_id,)
                ).fetchall()
            ]
            audits = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM audit_events WHERE project_id = ?", (project_id,)
                ).fetchall()
            ]

        file_checksums: dict[str, str] = {}
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for folder in ("raw", "datasets", "runs"):
                base = p_root / folder
                if not base.exists():
                    continue
                for fpath in sorted(base.rglob("*")):
                    if fpath.is_file():
                        rel = fpath.relative_to(p_root).as_posix()
                        zf.write(fpath, arcname=f"files/{rel}")
                        file_checksums[rel] = compute_sha256_file(fpath)

            # Rewrite absolute paths inside manifest to relative paths for portable reopen
            norm_datasets = []
            for ds in datasets:
                ds_copy = dict(ds)
                for k in ("raw_file_path", "parquet_path"):
                    if ds_copy.get(k):
                        try:
                            ds_copy[k] = Path(ds_copy[k]).resolve().relative_to(p_root).as_posix()
                        except ValueError:
                            pass
                norm_datasets.append(ds_copy)

            norm_runs = []
            for rn in runs:
                rn_copy = dict(rn)
                if rn_copy.get("results_path"):
                    try:
                        rn_copy["results_path"] = (
                            Path(rn_copy["results_path"]).resolve().relative_to(p_root).as_posix()
                        )
                    except ValueError:
                        pass
                norm_runs.append(rn_copy)

            manifest = {
                "format": "oncolab_project_archive_v1",
                "software_version": __version__,
                "exported_at": utc_now(),
                "project": {
                    k: project[k]
                    for k in ("id", "code", "name", "description", "lead_scientist", "created_at", "updated_at")
                },
                "project_metadata": project.get("metadata", {}),
                "studies": studies,
                "experiments": experiments,
                "datasets": norm_datasets,
                "analysis_runs": norm_runs,
                "audit_events": audits,
                "file_checksums": file_checksums,
            }
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))

        self.log_audit(
            "project_exported",
            project_id=project_id,
            details={"archive": archive_path.name, "n_files": len(file_checksums)},
        )
        return archive_path

    def import_project_archive(self, archive_bytes: bytes) -> dict[str, Any]:
        """Import / reopen a self-contained OncoLab project archive with SHA-256 verification."""
        import io

        with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as zf:
            if "manifest.json" not in zf.namelist():
                raise ValueError("Invalid OncoLab archive: manifest.json missing.")
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            if manifest.get("format") != "oncolab_project_archive_v1":
                raise ValueError("Unsupported OncoLab project archive format.")

            orig_proj = manifest["project"]
            new_pid = new_id("prj")
            p_root = self.project_root(new_pid)

            # Extract files safely (prevent zip-slip)
            checksums = manifest.get("file_checksums", {})
            for member in zf.namelist():
                if not member.startswith("files/") or member.endswith("/"):
                    continue
                rel = member[len("files/") :]
                dest = (p_root / rel).resolve()
                dest.relative_to(p_root)  # raises ValueError on zip-slip
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, dest.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                expected = checksums.get(rel)
                if expected and compute_sha256_file(dest) != expected:
                    raise ValueError(f"Archive integrity check failed for {rel}")

        # Remap IDs cleanly so importing an archive never collides with existing rows
        study_map: dict[str, str] = {}
        exp_map: dict[str, str] = {}
        ds_map: dict[str, str] = {}
        run_map: dict[str, str] = {}
        now = utc_now()

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO projects (id, code, name, description, lead_scientist, metadata_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_pid,
                    orig_proj["code"],
                    f"{orig_proj['name']} (Reopened)",
                    orig_proj.get("description", ""),
                    orig_proj.get("lead_scientist", ""),
                    json.dumps(manifest.get("project_metadata", {})),
                    orig_proj.get("created_at", now),
                    now,
                ),
            )
            for st in manifest.get("studies", []):
                nsid = new_id("std")
                study_map[st["id"]] = nsid
                conn.execute(
                    "INSERT INTO studies (id, project_id, code, name, description, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (nsid, new_pid, st["code"], st["name"], st.get("description", ""), st.get("created_at", now)),
                )
            for ex in manifest.get("experiments", []):
                neid = new_id("exp")
                exp_map[ex["id"]] = neid
                conn.execute(
                    """
                    INSERT INTO experiments (
                        id, project_id, study_id, code, name, experiment_date, scientist, cell_line,
                        tissue_origin, genotype, passage_number, assay_type, endpoint, instrument,
                        reagent_lot, notes, custom_metadata_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        neid,
                        new_pid,
                        study_map.get(ex.get("study_id")) if ex.get("study_id") else None,
                        ex["code"],
                        ex["name"],
                        ex.get("experiment_date", ""),
                        ex.get("scientist", ""),
                        ex.get("cell_line", ""),
                        ex.get("tissue_origin", ""),
                        ex.get("genotype", ""),
                        ex.get("passage_number", ""),
                        ex.get("assay_type", ""),
                        ex.get("endpoint", ""),
                        ex.get("instrument", ""),
                        ex.get("reagent_lot", ""),
                        ex.get("notes", ""),
                        ex.get("custom_metadata_json", "{}"),
                        ex.get("created_at", now),
                        now,
                    ),
                )
            for ds in manifest.get("datasets", []):
                ndid = new_id("ds")
                ds_map[ds["id"]] = ndid
                raw_abs = str((p_root / ds["raw_file_path"]).resolve()) if ds.get("raw_file_path") else ""
                pq_abs = str((p_root / ds["parquet_path"]).resolve()) if ds.get("parquet_path") else ""
                conn.execute(
                    """
                    INSERT INTO datasets (
                        id, project_id, experiment_id, name, dataset_type, adapter_id, original_filename,
                        raw_file_path, parquet_path, sha256_checksum, row_count, col_count,
                        columns_json, mapping_json, validation_report_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ndid,
                        new_pid,
                        exp_map.get(ds.get("experiment_id")) if ds.get("experiment_id") else None,
                        ds["name"],
                        ds["dataset_type"],
                        ds.get("adapter_id", "generic_tabular"),
                        ds["original_filename"],
                        raw_abs,
                        pq_abs,
                        ds["sha256_checksum"],
                        ds["row_count"],
                        ds["col_count"],
                        ds.get("columns_json", "[]"),
                        ds.get("mapping_json", "{}"),
                        ds.get("validation_report_json", "{}"),
                        ds.get("created_at", now),
                    ),
                )
            for rn in manifest.get("analysis_runs", []):
                nrid = new_id("run")
                run_map[rn["id"]] = nrid
                res_abs = str((p_root / rn["results_path"]).resolve()) if rn.get("results_path") else ""
                conn.execute(
                    """
                    INSERT INTO analysis_runs (
                        id, project_id, experiment_id, module_id, module_version, name, status,
                        software_version, input_dataset_id, input_checksums_json, parameters_json,
                        normalization_method, excluded_observations_json, warnings_json,
                        summary_metrics_json, results_path, output_files_json, parent_run_id,
                        created_at, completed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        nrid,
                        new_pid,
                        exp_map.get(rn.get("experiment_id")) if rn.get("experiment_id") else None,
                        rn["module_id"],
                        rn["module_version"],
                        rn["name"],
                        rn["status"],
                        rn.get("software_version", __version__),
                        ds_map.get(rn.get("input_dataset_id")) if rn.get("input_dataset_id") else None,
                        rn.get("input_checksums_json", "{}"),
                        rn.get("parameters_json", "{}"),
                        rn.get("normalization_method", ""),
                        rn.get("excluded_observations_json", "[]"),
                        rn.get("warnings_json", "[]"),
                        rn.get("summary_metrics_json", "{}"),
                        res_abs,
                        rn.get("output_files_json", "[]"),
                        rn.get("parent_run_id", ""),
                        rn.get("created_at", now),
                        rn.get("completed_at", now),
                    ),
                )
        self.log_audit(
            "project_imported_from_archive",
            project_id=new_pid,
            details={"original_project_id": orig_proj["id"], "n_runs": len(run_map)},
        )
        return self.get_project(new_pid)  # type: ignore[return-value]
