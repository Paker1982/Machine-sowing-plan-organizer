"""Machine sowing plan organizer core package."""

from importlib.metadata import version
from pathlib import Path
from tomllib import load


_package_dir = Path(__file__).resolve().parent
_project_file = _package_dir.parent.parent / "pyproject.toml"
if _package_dir.parent.name == "src" and _project_file.is_file():
    with _project_file.open("rb") as handle:
        __version__ = load(handle)["project"]["version"]
else:
    __version__ = version("machine-sow")
