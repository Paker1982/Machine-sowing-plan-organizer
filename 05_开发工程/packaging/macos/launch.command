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
cd -- "$SOURCE_DIR"
exec "$PYTHON_BIN" -B -s "$SOURCE_DIR/src/machine_sow/desktop_launcher.py" "$@"
