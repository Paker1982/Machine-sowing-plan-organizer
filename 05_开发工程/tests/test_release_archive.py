"""The distributed English ZIP can contain a Chinese runtime folder."""
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest


@pytest.mark.parametrize("case", ["valid", "legacy", "modified", "missing", "outside"])
def test_release_archive(tmp_path, case):
    runtime = tmp_path / "机播方案整理软件_V0.5.1_Windows_x64"
    runtime.mkdir()
    (runtime / "程序.exe").write_bytes(b"executable")
    archive = tmp_path / ("portable.zip" if case != "legacy" else runtime.name + ".zip")
    report = tmp_path / "check.json"
    with ZipFile(archive, "w") as z:
        z.write(runtime / "程序.exe", runtime.name + "/程序.exe")
        if case == "outside":
            z.writestr("unexpected.txt", "other")
    if case == "modified":
        (runtime / "程序.exe").write_bytes(b"changed")
    if case == "missing":
        (runtime / "missing.txt").write_text("omitted")
    script = Path(__file__).resolve().parents[1] / "tools/verify_release_archive.py"
    command = [sys.executable, "-I", "-O", str(script), str(archive), "--report", str(report)]
    if case != "legacy":
        command += ["--runtime", str(runtime)]
    result = subprocess.run(command, capture_output=True)
    if case in {"valid", "legacy"}:
        assert result.returncode == 0, result.stderr
        assert json.loads(report.read_text(encoding="utf-8"))["files"] == 1
    else:
        assert result.returncode != 0
        assert not report.exists()
