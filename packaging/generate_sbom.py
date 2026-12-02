"""Automated CycloneDX 1.5 SBOM generator for OncoLab Studio v1.0.0.

Reads pinned Python dependencies (packaging/requirements-locked.txt) and frontend dependencies
(frontend/package-lock.json) to emit packaging/sbom-cyclonedx.json for enterprise security auditing.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _parse_python_requirements(path: Path) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    if not path.exists():
        return components
    pat = re.compile(r"^([A-Za-z0-9_.-]+)==([^\s;]+)")
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = pat.match(line)
        if not m:
            continue
        name, ver = m.group(1), m.group(2)
        components.append(
            {
                "type": "library",
                "name": name,
                "version": ver,
                "purl": f"pkg:pypi/{name.lower()}@{ver}",
                "scope": "required",
            }
        )
    return components


def _parse_npm_lock(path: Path) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    if not path.exists():
        return components
    data = json.loads(path.read_text(encoding="utf-8"))
    packages = data.get("packages", {})
    seen: set[tuple[str, str]] = set()
    for pkg_path, meta in packages.items():
        if not pkg_path or not isinstance(meta, dict):
            continue
        if meta.get("dev"):
            continue
        name = pkg_path.split("node_modules/")[-1]
        ver = str(meta.get("version", ""))
        if not name or not ver or (name, ver) in seen:
            continue
        seen.add((name, ver))
        components.append(
            {
                "type": "library",
                "name": name,
                "version": ver,
                "purl": f"pkg:npm/{name}@{ver}",
                "scope": "required",
            }
        )
    return sorted(components, key=lambda c: c["name"])


def generate_sbom(output_path: Path | None = None) -> dict[str, Any]:
    out = output_path or (ROOT / "packaging" / "sbom-cyclonedx.json")
    py_comps = _parse_python_requirements(ROOT / "packaging" / "requirements-locked.txt")
    npm_comps = _parse_npm_lock(ROOT / "frontend" / "package-lock.json")

    sbom: dict[str, Any] = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(UTC).isoformat(),
            "component": {
                "type": "application",
                "name": "oncolab-studio",
                "version": "1.0.0",
                "description": "OncoLab Studio — Local-first In Vitro Oncology Research Suite (Research Use Only)",
            },
        },
        "components": py_comps + npm_comps,
        "summary": {
            "python_runtime_components": len(py_comps),
            "npm_runtime_components": len(npm_comps),
            "total_components": len(py_comps) + len(npm_comps),
        },
    }
    out.write_text(json.dumps(sbom, indent=2), encoding="utf-8")
    return sbom


if __name__ == "__main__":
    doc = generate_sbom()
    print(
        f"Generated CycloneDX 1.5 SBOM: {doc['summary']['python_runtime_components']} Python + "
        f"{doc['summary']['npm_runtime_components']} npm runtime components."
    )
