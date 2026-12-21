# -*- mode: python ; coding: utf-8 -*-
"""Build the GSTRecon backend as a standalone PyInstaller executable."""

from pathlib import Path

backend_root = Path(SPECPATH).resolve().parents[1] / "backend"

analysis = Analysis(
    [str(backend_root / "app" / "main.py")],
    pathex=[str(backend_root)],
    binaries=[],
    datas=[],
    hiddenimports=[
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
        "sqlalchemy.sql.default_comparator",
        "pymupdf",
        "openpyxl",
        "reportlab",
        "rapidfuzz",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "scipy"],
    noarchive=False,
)

pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="gstrecon-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
