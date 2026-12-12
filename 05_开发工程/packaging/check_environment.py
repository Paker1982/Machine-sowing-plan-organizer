"""Fail before freezing an old checkout, even if both trees share a version."""

from __future__ import annotations

import importlib.metadata as metadata
import importlib.util
import platform
import struct
import sys
import tomllib
from pathlib import Path


def check_checkout(root: Path) -> str:
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    packages = [
        f"{project['name']}=={project['version']}",
        *project["dependencies"],
        *project["optional-dependencies"]["build"],
    ]
    for requirement in packages:
        name, expected = requirement.split("==")
        actual = metadata.version(name)
        if actual != expected:
            raise RuntimeError(f"{name}: {actual} installed, expected {expected}. Reinstall this checkout.")
    spec = importlib.util.find_spec("machine_sow")
    source = (root / "src/machine_sow/__init__.py").resolve()
    if not spec or not spec.origin or Path(spec.origin).resolve() != source:
        raise RuntimeError(f"Wrong source tree. Install {root} in editable mode before building.")
    return project["version"]


def main(target):
    if sys.prefix == sys.base_prefix:
        raise RuntimeError("Use an isolated virtual environment.")
    if target == "macos":
        if sys.platform != "darwin" or platform.machine() != "arm64" or sys.version_info < (3, 11):
            raise RuntimeError("Use macOS arm64 Python 3.11+.")
    elif target == "windows":
        if (
            sys.platform != "win32"
            or sys.version_info[:2] != (3, 11)
            or struct.calcsize("P") != 8
            or platform.machine().lower() not in ("amd64", "x86_64")
        ):
            raise RuntimeError("Use Windows x64 Python 3.11.")
    else:
        raise ValueError(target)
    print(check_checkout(Path(__file__).resolve().parents[1]))


if __name__ == "__main__":
    main(sys.argv[1])
