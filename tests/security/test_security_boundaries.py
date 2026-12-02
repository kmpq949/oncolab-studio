"""Enterprise security boundary tests (SV-16)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app


def test_non_localhost_origin_rejected_403(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "sec_data")
    client = TestClient(app)

    ok = client.get("/api/health", headers={"Origin": "http://127.0.0.1:5173"})
    assert ok.status_code == 200

    blocked = client.get("/api/health", headers={"Origin": "https://evil.example.com"})
    assert blocked.status_code == 403


def test_path_traversal_blocked_403(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "sec_data")
    client = TestClient(app)

    r1 = client.get("/api/files/inspect", params={"path": "/etc/passwd"})
    assert r1.status_code == 403

    r2 = client.get("/api/files/inspect", params={"path": f"{tmp_path}/sec_data/../../etc/hosts"})
    assert r2.status_code == 403


def test_optional_auth_token_enforcement(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ONCOLAB_AUTH_TOKEN", "secret-lab-token-123")
    app = create_app(data_dir=tmp_path / "sec_data")
    client = TestClient(app)

    # Read endpoints remain accessible, mutating POST requires X-OncoLab-Token
    assert client.get("/api/health").status_code == 200
    unauth = client.post("/api/projects", json={"name": "Unauthorized Project"})
    assert unauth.status_code == 401

    auth = client.post(
        "/api/projects",
        json={"name": "Authorized Project"},
        headers={"X-OncoLab-Token": "secret-lab-token-123"},
    )
    assert auth.status_code == 201


def test_ai_disabled_by_default_and_ruo_immutable(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "sec_data")
    client = TestClient(app)

    ai = client.get("/api/ai/status").json()
    assert ai["enabled"] is False
    assert ai["provider"] == "disabled"

    # Attempt to disable research_use_only via settings PUT must be ignored
    upd = client.put("/api/settings", json={"research_use_only": False, "max_workers": 2}).json()
    assert upd["research_use_only"] is True
    assert upd["max_workers"] == 2
