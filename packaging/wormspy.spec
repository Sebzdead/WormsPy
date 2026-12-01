# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec building wormspy.exe and wormspy-review.exe into one shared WormsPy/ folder."""

import importlib.util
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
ICON = str(ROOT / "packaging" / "wormspy.ico")
BUNDLE_PYSPIN = os.environ.get("WORMSPY_BUNDLE_PYSPIN", "0") == "1"

datas = [(str(ROOT / "packaging" / "wormspy.ico"), "assets")]
binaries = []
hiddenimports = []
excludes = [
    "matplotlib",
    "scipy",
    "tkinter",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQml",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
]

# zaber_motion_bindings is a namespace package (__file__ is None); walk its search locations directly.
spec_zb = importlib.util.find_spec("zaber_motion_bindings")
if spec_zb is not None and spec_zb.submodule_search_locations:
    for loc in spec_zb.submodule_search_locations:
        loc_path = Path(loc)
        for dll in loc_path.glob("*.dll"):
            binaries.append((str(dll), "zaber_motion_bindings"))
hiddenimports += collect_submodules("zaber_motion")

for pkg in ("pygame", "cv2", "tifffile", "pandas", "pyqtgraph"):
    binaries += collect_dynamic_libs(pkg)
    datas += collect_data_files(pkg)

if BUNDLE_PYSPIN:
    ps_datas, ps_bins, ps_hidden = collect_all("PySpin")
    datas += ps_datas
    binaries += ps_bins
    hiddenimports += ps_hidden
else:
    excludes.append("PySpin")

main_a = Analysis(
    [str(ROOT / "packaging" / "entry_wormspy.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

review_a = Analysis(
    [str(ROOT / "packaging" / "entry_review.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

MERGE(
    (main_a, "entry_wormspy", "wormspy"),
    (review_a, "entry_review", "wormspy-review"),
)

main_pyz = PYZ(main_a.pure)
review_pyz = PYZ(review_a.pure)

main_exe = EXE(
    main_pyz,
    main_a.scripts,
    [],
    exclude_binaries=True,
    name="wormspy",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON,
)

review_exe = EXE(
    review_pyz,
    review_a.scripts,
    [],
    exclude_binaries=True,
    name="wormspy-review",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON,
)

coll = COLLECT(
    main_exe,
    main_a.binaries,
    main_a.datas,
    review_exe,
    review_a.binaries,
    review_a.datas,
    strip=False,
    upx=False,
    name="WormsPy",
)
