# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for OncoLab Studio v1.0.0 standalone Windows x64 bundle.

Build via:
    pwsh -File packaging/build_windows_standalone.ps1
"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821

a = Analysis(  # noqa: F821
    [str(ROOT / "scripts" / "launch_local.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "frontend" / "dist"), "frontend/dist"),
        (str(ROOT / "examples"), "examples"),
        (str(ROOT / "shared"), "shared"),
    ],
    hiddenimports=[
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.lifespan.on",
        "backend.api.app",
        "backend.api.routes_modules",
        "backend.api.routes_phases5_to_8",
        "backend.api.routes_phase9",
        "scipy.special._ufuncs_cxx",
        "skimage.filters.rank.core_cy_3d",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PyQt5", "PyQt6", "PySide6"],
    noarchive=False,
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="OncoLabStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="OncoLabStudio-v1.0.0-win64",
)
