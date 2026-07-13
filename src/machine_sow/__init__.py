"""Machine sowing plan organizer core package."""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tomllib import load


try:
    __version__ = version("machine-sow")
except PackageNotFoundError:
    with (Path(__file__).resolve().parents[2] / "pyproject.toml").open("rb") as handle:
        __version__ = load(handle)["project"]["version"]
