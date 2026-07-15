# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata


ROOT = Path(SPECPATH).resolve().parents[1]
SRC = ROOT / "src"

a = Analysis(
    [str(SRC / "machine_sow" / "desktop_launcher.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=[
        (str(SRC / "machine_sow" / "web_app.py"), "machine_sow"),
        *collect_data_files("streamlit", includes=["static/**/*"]),
        *copy_metadata("machine-sow"),
        *copy_metadata("streamlit"),
    ],
    hiddenimports=[
        "machine_sow.web_app",
        "streamlit.runtime.scriptrunner.magic_funcs",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "PyInstaller"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="机播方案整理软件",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="机播方案整理软件_V0.2.0_Windows_x64",
)
