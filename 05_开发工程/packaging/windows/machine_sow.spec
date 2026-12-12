# -*- mode: python ; coding: utf-8 -*-
from importlib.metadata import version
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, copy_metadata, collect_data_files
ROOT = Path(SPECPATH).resolve().parents[1]
SRC = ROOT / "src"
a = Analysis(
    [str(SRC / "machine_sow" / "desktop_launcher.py")],
    pathex=[str(SRC)],
    datas=[
        *copy_metadata("machine-sow"),
        (str(SRC / "machine_sow/planning/icons/*.svg"), "machine_sow/planning/icons"),
        *collect_data_files("pyproj"),
        *collect_data_files("rasterio", includes=["proj_data/**/*", "gdal_data/**/*"]),
    ],
    binaries=[],
    hiddenimports=collect_submodules("rasterio") + ["machine_sow.planning.app"],
    hookspath=[], runtime_hooks=[str(Path(SPECPATH) / "native_runtime_hook.py")],
    excludes=["streamlit", "pyarrow", "pytest", "pytestqt", "PyInstaller", "matplotlib", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "IPython", "notebook"],
    noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="机播方案整理软件", debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False, console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=f"机播方案整理软件_V{version('machine-sow')}_Windows_x64")
