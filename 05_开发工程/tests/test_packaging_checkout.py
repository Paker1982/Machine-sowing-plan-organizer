"""Build checks must reject both an old package and a same-version different checkout."""

import runpy
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONFIG = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
SCRIPT = ROOT / "packaging/check_environment.py"


@pytest.mark.parametrize("mismatch", ["machine-sow", "openpyxl", "pyinstaller", "source", None])
def test_build_uses_pinned_environment_and_current_source(monkeypatch, mismatch):
    check = runpy.run_path(str(SCRIPT))["check_checkout"]
    pins = dict(
        requirement.split("==")
        for requirement in CONFIG["dependencies"] + CONFIG["optional-dependencies"]["build"]
    )
    pins[CONFIG["name"]] = CONFIG["version"]
    if mismatch in pins:
        pins[mismatch] = "0.0.1"
    monkeypatch.setattr("importlib.metadata.version", pins.__getitem__)
    source = ROOT / ("other" if mismatch == "source" else "src") / "machine_sow/__init__.py"
    monkeypatch.setattr("importlib.util.find_spec", lambda _: SimpleNamespace(origin=str(source)))
    if mismatch:
        with pytest.raises(RuntimeError, match=mismatch):
            check(ROOT)
    else:
        assert check(ROOT) == CONFIG["version"]


@pytest.mark.parametrize("platform,script", [("windows", "build_release.ps1"), ("macos", "build.sh")])
def test_packaging_uses_checkout_version_and_public_archive_name(platform, script):
    directory = ROOT / "packaging" / platform
    spec = (directory / "machine_sow.spec").read_text(encoding="utf-8")
    builder = (directory / script).read_text(encoding="utf-8-sig")
    assert "check_environment.py" in builder
    assert "Machine-sow-v" in builder and ".sha256" in builder
    assert CONFIG["version"] not in spec and CONFIG["version"] not in builder
    compile(spec, "machine_sow.spec", "exec")
