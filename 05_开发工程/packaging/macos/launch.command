#!/bin/bash
# Development entry point. No installation or global configuration changes.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
SOURCE_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd -P)"
PYTHON_BIN="${MACHINE_SOW_PYTHON:-}"
if [[ -z "$PYTHON_BIN" ]]; then
    SEARCH_DIR="$SOURCE_DIR"
    while [[ "$SEARCH_DIR" != / ]]; do
        if [[ -x "$SEARCH_DIR/.venv/bin/python" ]]; then
            PYTHON_BIN="$SEARCH_DIR/.venv/bin/python"
            break
        fi
        SEARCH_DIR="$(dirname -- "$SEARCH_DIR")"
    done
fi
if [[ -z "$PYTHON_BIN" || ! -x "$PYTHON_BIN" ]]; then
    printf '%s\n' '未找到 Mac Python 环境。请将 MACHINE_SOW_PYTHON 指向已安装本项目依赖的 Python 3.11+。' >&2
    exit 2
fi
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$SOURCE_DIR/src"
"$PYTHON_BIN" -c 'import sys; assert sys.version_info >= (3, 11), "需要 Python 3.11+"; import PySide6, shapely, pyproj, rasterio' || {
    printf '%s\n' 'Mac 依赖尚未齐全；请使用隔离环境的安装步骤，启动器不会自动改动系统。' >&2
    exit 2
}
cd -- "$SOURCE_DIR"
exec "$PYTHON_BIN" -B -s -m machine_sow.desktop_launcher "$@"
