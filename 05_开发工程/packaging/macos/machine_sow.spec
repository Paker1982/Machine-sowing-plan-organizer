# -*- mode: python ; coding: utf-8 -*-
"""Build the native Apple Silicon desktop app from the isolated source tree."""
from importlib.metadata import version
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).resolve().parents[1]
SRC = ROOT / "src"
VERSION = version("machine-sow")
RELEASE = f"机播方案整理软件_V{VERSION}_macOS_arm64"

a = Analysis(
    [str(SRC / "machine_sow" / "desktop_launcher.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=[
        *copy_metadata("machine-sow"),
        (str(SRC / "machine_sow/planning/icons/*.svg"), "machine_sow/planning/icons"),
        *collect_data_files("pyproj"),
        *collect_data_files("rasterio", includes=["proj_data/**/*", "gdal_data/**/*"]),
    ],
    hiddenimports=collect_submodules("rasterio") + ["machine_sow.planning.app"],
    hookspath=[],
    runtime_hooks=[str(Path(SPECPATH) / "native_runtime_hook.py")],
    excludes=[
        "streamlit", "pyarrow",
        "pytest", "pytestqt", "PyInstaller", "matplotlib",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml",
        "IPython", "notebook",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="MachineSow",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
    target_arch="arm64",
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=RELEASE)
app = BUNDLE(
    coll,
    name=RELEASE + ".app",
    bundle_identifier="org.machinesow.desktop",
    version=VERSION,
    info_plist={
        "CFBundleDisplayName": "机播方案整理软件",
        "CFBundleShortVersionString": VERSION,
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "MachineSow",
    },
)
