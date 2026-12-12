import os
import subprocess
import sys
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "machine_sow"


def _subprocess_env():
    env = os.environ.copy()
    env.update(PYTHONPATH=str(ROOT / "src"), PYTHONIOENCODING="utf-8")
    return env


def test_project_uses_src_layout_and_removes_legacy_runtime_files():
    expected_modules = {
        "__init__.py",
        "__main__.py",
        "cli.py",
        "core.py",
        "desktop_launcher.py",
        "excel_io.py",
        "layout.py",
        "materials.py",
        "models.py",
        "plan.py",
    }

    assert {path.name for path in PACKAGE.glob("*.py")} == expected_modules
    for legacy_path in (
        ROOT / "machine_sow",
        ROOT / "app_streamlit.py",
        ROOT / "requirements.txt",
        ROOT / "requirements-runtime.txt",
        ROOT / "start_windows.bat",
        ROOT / "start_mac.command",
        ROOT / "发布包使用说明.txt",
    ):
        assert not legacy_path.exists(), legacy_path
    assert (ROOT.parent / "99_历史归档" / "历史项目文档" / "user-guide" / "V0.1.2_旧版低成本发布包使用说明.txt").is_file()


def test_pyproject_is_the_single_version_and_dependency_configuration():
    with (ROOT / "pyproject.toml").open("rb") as handle:
        config = tomllib.load(handle)

    project = config["project"]
    assert project["version"] == "0.5.0"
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
    assert project["optional-dependencies"] == {
        "dev": ["pytest==9.1.1", "pytest-qt==4.5.0"],
        "build": ["pyinstaller==6.21.0"],
    }
    assert project["scripts"] == {
        "machine-sow": "machine_sow.cli:main",
        "machine-sow-desktop": "machine_sow.desktop_launcher:main",
    }
    assert config["tool"]["setuptools"]["package-dir"] == {"": "src"}
    assert config["tool"]["setuptools"]["packages"]["find"]["where"] == ["src"]
    assert config["tool"]["pytest"]["ini_options"] == {
        "pythonpath": ["src"],
        "testpaths": ["tests"],
    }


def test_source_checkout_version_comes_from_pyproject_without_a_literal_copy():
    init_source = (PACKAGE / "__init__.py").read_text(encoding="utf-8")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert version not in init_source

    completed = subprocess.run(
        [sys.executable, "-c", "import machine_sow; print(machine_sow.__version__)"],
        cwd=ROOT,
        env=_subprocess_env(),
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == version


def test_compatibility_bridge_and_module_entrypoints_show_help():
    commands = [
        [sys.executable, str(ROOT / "machine_sowing_plan_generator.py"), "--help"],
        [sys.executable, "-m", "machine_sow", "--help"],
        [sys.executable, "-m", "machine_sow.desktop_launcher", "--help"],
    ]

    for command in commands:
        completed = subprocess.run(
            command,
            cwd=ROOT,
            env=_subprocess_env(),
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        assert "usage:" in completed.stdout


def test_native_entry_points_defer_rectangular_workbook_dependencies():
    subprocess.run(
        [sys.executable, "-c", """
import sys
from machine_sow import cli
assert "pandas" not in sys.modules and "openpyxl" not in sys.modules
from machine_sow.planning.app import MainWindow
assert "pandas" not in sys.modules
"""],
        cwd=ROOT,
        env=_subprocess_env(),
        check=True,
    )
