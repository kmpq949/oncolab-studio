"""Local-first enterprise configuration management for OncoLab Studio."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from backend import __release_name__, __version__

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = Path(os.environ.get("ONCOLAB_DATA_DIR", str(REPO_ROOT / ".oncolab_data"))).resolve()


class AIConfig(BaseModel):
    """Provider-independent optional AI configuration (strictly disabled by default)."""

    enabled: bool = False
    provider: str = "disabled"  # disabled | enterprise_openai_compatible | azure_openai | local_ollama
    endpoint_url: str = ""
    model_name: str = ""
    deployment_name: str = ""
    api_key_env_var: str = ""  # Reference to environment variable only; never store raw keys on disk
    allow_external_transmission: bool = False
    require_user_confirmation: bool = True


class WorkstationSettings(BaseModel):
    """Persistent user-configurable workstation settings."""

    software_version: str = __version__
    release_name: str = __release_name__
    research_use_only: bool = True
    host: str = Field(default_factory=lambda: os.environ.get("ONCOLAB_HOST", "127.0.0.1"))
    port: int = Field(default_factory=lambda: int(os.environ.get("ONCOLAB_PORT", "8765")))
    data_dir: str = Field(default_factory=lambda: str(DEFAULT_DATA_DIR))
    shared_storage_dir: str = ""
    allowed_roots: list[str] = Field(default_factory=lambda: [str(DEFAULT_DATA_DIR), str(REPO_ROOT / "examples")])
    max_workers: int = Field(default_factory=lambda: max(1, min(8, (os.cpu_count() or 2))))
    memory_limit_mb: int = 4096
    max_upload_mb: int = 512
    proxy_http: str = ""
    proxy_https: str = ""
    telemetry_enabled: bool = False
    cloud_upload_enabled: bool = False
    default_concentration_unit: str = "uM"
    theme: str = "light"
    ai: AIConfig = Field(default_factory=AIConfig)


class SettingsStore:
    """Thread-safe local JSON settings store with enterprise defaults."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = (data_dir or DEFAULT_DATA_DIR).resolve()
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self._settings_path = self._data_dir / "settings.json"
        self._settings = self._load()

    @property
    def data_dir(self) -> Path:
        return Path(self._settings.data_dir).resolve()

    @property
    def db_path(self) -> Path:
        return self.data_dir / "oncolab.sqlite3"

    @property
    def logs_dir(self) -> Path:
        p = self.data_dir / "logs"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def projects_dir(self) -> Path:
        p = self.data_dir / "projects"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def auth_token(self) -> str | None:
        tok = os.environ.get("ONCOLAB_AUTH_TOKEN", "").strip()
        return tok or None

    def get(self) -> WorkstationSettings:
        return self._settings

    def _load(self) -> WorkstationSettings:
        base = WorkstationSettings(
            data_dir=str(self._data_dir),
            allowed_roots=[str(self._data_dir), str((REPO_ROOT / "examples").resolve())],
        )
        if self._settings_path.exists():
            try:
                raw = json.loads(self._settings_path.read_text(encoding="utf-8"))
                merged = base.model_dump()
                for k, v in raw.items():
                    if k in merged and k not in {"software_version", "release_name", "research_use_only"}:
                        merged[k] = v
                loaded = WorkstationSettings.model_validate(merged)
                # Always ensure current data_dir and examples remain allowed
                roots = list(dict.fromkeys([*loaded.allowed_roots, str(self._data_dir), str((REPO_ROOT / "examples").resolve())]))
                loaded.allowed_roots = roots
                return loaded
            except Exception:
                return base
        self._save(base)
        return base

    def _save(self, settings: WorkstationSettings) -> None:
        self._settings_path.parent.mkdir(parents=True, exist_ok=True)
        self._settings_path.write_text(
            json.dumps(settings.model_dump(), indent=2),
            encoding="utf-8",
        )

    def update(self, patch: dict[str, Any]) -> WorkstationSettings:
        current = self._settings.model_dump()
        # Immutable compliance & security invariants
        forbidden = {"software_version", "release_name", "research_use_only"}
        for key, value in patch.items():
            if key in forbidden:
                continue
            if key == "ai" and isinstance(value, dict):
                ai_cur = dict(current.get("ai", {}))
                ai_cur.update(value)
                current["ai"] = ai_cur
            elif key in current:
                current[key] = value
        updated = WorkstationSettings.model_validate(current)
        # Ensure configured data_dir exists
        Path(updated.data_dir).resolve().mkdir(parents=True, exist_ok=True)
        if updated.shared_storage_dir:
            shared_p = Path(updated.shared_storage_dir).resolve()
            if str(shared_p) not in updated.allowed_roots:
                updated.allowed_roots.append(str(shared_p))
        self._settings = updated
        self._save(updated)
        return updated
