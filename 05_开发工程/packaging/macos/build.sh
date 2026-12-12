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
VERSION="$("$PYTHON_BIN" -I -B "$SOURCE_DIR/packaging/check_environment.py" macos)"
printf 'Verified macOS arm64 checkout and project dependencies (v%s).\n' "$VERSION"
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
if (acceptance_report["result"] != "PASS" or not acceptance_report["frozen"]
        or acceptance_report["version"] != version):
    raise RuntimeError(acceptance_report)
archive = root / f"Machine-sow-v{version}-macOS-arm64.zip"
subprocess.run(["/usr/bin/ditto", "-c", "-k", "--keepParent", "--norsrc", str(app), str(archive)], check=True)
with archive.open("rb") as stream:
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
report = {
    "archive": archive.name, "sha256": digest,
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
