from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_PACKAGE = ROOT / "src" / "machine_sow"


def test_runtime_is_moved_to_src_layout() -> None:
    assert SRC_PACKAGE.is_dir()
    assert (SRC_PACKAGE / "web_app.py").is_file()
    assert (SRC_PACKAGE / "desktop_launcher.py").is_file()
    assert (SRC_PACKAGE / "__main__.py").is_file()
    assert not (ROOT / "machine_sow").exists()
    assert not (ROOT / "app_streamlit.py").exists()


def test_legacy_release_helpers_are_removed_or_archived() -> None:
    for name in (
        "requirements.txt",
        "requirements-runtime.txt",
        "requirements-build.txt",
        "start_windows.bat",
        "start_mac.command",
        "发布包使用说明.txt",
    ):
        assert not (ROOT / name).exists(), name

    assert (
        ROOT.parent
        / "99_历史归档"
        / "历史项目文档"
        / "user-guide"
        / "V0.1.2_旧版低成本发布包使用说明.txt"
    ).is_file()


def test_pyproject_is_the_single_release_configuration() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    assert project["version"] == "0.4.0"
    assert project["requires-python"] == ">=3.11"
    assert project["dependencies"] == [
        "pandas==2.3.2",
        "openpyxl==3.1.5",
        "PySide6==6.8.3",
        "shapely==2.1.2",
        "pyproj==3.7.2",
        "rasterio==1.4.3",
        "affine==2.4.0",
    ]
    assert data["project"]["optional-dependencies"] == {
        "dev": ["pytest==9.1.1", "pytest-qt==4.5.0"],
        "build": ["pyinstaller==6.21.0"],
        "legacy-web": ["streamlit==1.58.0"],
    }
    assert project["scripts"] == {
        "machine-sow": "machine_sow.cli:main",
        "machine-sow-desktop": "machine_sow.desktop_launcher:main",
    }
    assert data["tool"]["setuptools"]["package-dir"] == {"": "src"}
    assert data["tool"]["pytest"]["ini_options"]["pythonpath"] == ["src"]


def test_version_literal_only_exists_in_pyproject_runtime_metadata() -> None:
    version_sources: list[Path] = []
    for path in [*SRC_PACKAGE.glob("*.py"), ROOT / "machine_sowing_plan_generator.py"]:
        if path.is_file() and re.search(r"(?<![\d.])0\.2\.0(?![\d.])", path.read_text(encoding="utf-8")):
            version_sources.append(path)
    assert version_sources == []

    init_tree = ast.parse((SRC_PACKAGE / "__init__.py").read_text(encoding="utf-8"))
    imports = {
        node.module
        for node in ast.walk(init_tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert "importlib.metadata" in imports
    assert "tomllib" in imports
