#!/bin/bash
# Build using a pre-existing isolated environment; all outputs stay in OUTPUT_ROOT.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
SOURCE_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd -P)"
PYTHON_BIN=""
OUTPUT_ROOT=""
usage() {
    printf '%s\n' 'Usage: build.sh --python /absolute/.venv/bin/python --output-root /absolute/mac-output'
}
while (( $# )); do
    case "$1" in
        --python) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; PYTHON_BIN="$2"; shift 2 ;;
        --output-root) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; OUTPUT_ROOT="$2"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done
[[ "$PYTHON_BIN" == /* && -x "$PYTHON_BIN" && "$OUTPUT_ROOT" == /* ]] || { usage >&2; exit 2; }
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH
"$PYTHON_BIN" - "$SOURCE_DIR" <<'PY'
import importlib.metadata as metadata
import platform
from pathlib import Path
import sys
import tomllib

assert sys.platform == "darwin", "This build must run on macOS."
assert platform.machine() == "arm64", "Use an Apple Silicon arm64 Python environment."
assert sys.version_info >= (3, 11), "Python 3.11+ is required."
assert sys.prefix != sys.base_prefix, "Use an isolated virtual environment."
config = tomllib.loads((Path(sys.argv[1]) / "pyproject.toml").read_text(encoding="utf-8"))
expected = config["project"]
assert metadata.version("machine-sow") == expected["version"]
for pinned in expected["dependencies"] + expected["optional-dependencies"]["build"]:
    package, version = pinned.split("==")
    actual = metadata.version(package)
    assert actual == version, (package, actual, version)
print("Verified macOS arm64 environment and project-pinned dependencies.")
PY
mkdir -p -- "$OUTPUT_ROOT"
OUTPUT_ROOT="$(cd -- "$OUTPUT_ROOT" && pwd -P)"
case "$OUTPUT_ROOT/" in
    "$SOURCE_DIR/"*) printf '%s\n' 'Build output must be outside the source tree.' >&2; exit 2 ;;
esac
BUILD_STAMP="$(date +%Y%m%d_%H%M%S)_$$"
BUILD_ROOT="$OUTPUT_ROOT/build/$BUILD_STAMP"
DIST_ROOT="$OUTPUT_ROOT/dist/$BUILD_STAMP"
EVIDENCE_ROOT="$OUTPUT_ROOT/evidence/build-$BUILD_STAMP"
mkdir -p -- "$BUILD_ROOT/tmp" "$DIST_ROOT" "$EVIDENCE_ROOT" "$OUTPUT_ROOT/cache/pyinstaller"
export PYINSTALLER_CONFIG_DIR="$OUTPUT_ROOT/cache/pyinstaller"
export TMPDIR="$BUILD_ROOT/tmp/"
"$PYTHON_BIN" -m pip freeze > "$EVIDENCE_ROOT/environment-freeze.txt"
cd -- "$SOURCE_DIR"
"$PYTHON_BIN" -m PyInstaller --noconfirm --clean \
    --workpath "$BUILD_ROOT" --distpath "$DIST_ROOT" \
    "$SCRIPT_DIR/machine_sow.spec" 2>&1 | tee "$EVIDENCE_ROOT/pyinstaller.log"
"$PYTHON_BIN" - "$DIST_ROOT" "$EVIDENCE_ROOT" "$SOURCE_DIR" <<'PY'
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path
import platform
import subprocess
import sys

root, evidence, source = map(Path, sys.argv[1:])
version = metadata.version("machine-sow")
app = root / f"机播方案整理软件_V{version}_macOS_arm64.app"
exe = app / "Contents" / "MacOS" / "MachineSow"
assert exe.is_file(), exe
# Avoid distributing the local editable-install path in package metadata.
for metadata_file in app.rglob("direct_url.json"):
    metadata_file.unlink()
# Removing metadata invalidates the previous bundle seal; re-sign locally ad hoc.
subprocess.run(["/usr/bin/codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)
subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)], check=True)
acceptance = evidence / "frozen-self-test"
acceptance.mkdir()
with (evidence / "frozen-self-test.log").open("w", encoding="utf-8") as log:
    subprocess.run([str(exe), "--self-test", str(acceptance)], stdout=log, stderr=subprocess.STDOUT,
                   check=True, timeout=180)
acceptance_report = json.loads((acceptance / "self-test.json").read_text(encoding="utf-8"))
assert acceptance_report["result"] == "PASS" and acceptance_report["frozen"], acceptance_report
report = {
    "app": str(app), "executable": str(exe), "source": str(source),
    "version": version, "architecture": platform.machine(),
    "python": sys.version, "pyinstaller": metadata.version("pyinstaller"),
    "codesign": "ad-hoc", "notarized": False,
    "self_test_run": True, "self_test_report": str(acceptance / "self-test.json"),
    "clean_machine_test": False,
    "executable_sha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
}
(evidence / "build.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
PY
