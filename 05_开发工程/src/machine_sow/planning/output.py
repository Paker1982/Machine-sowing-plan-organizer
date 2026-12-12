"""Staged file writes and Excel limits shared by both planning workflows."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


@contextmanager
def atomic_output(path: Path):
    """Publish only a complete file. Keep the temporary file on the same volume."""
    with TemporaryDirectory(prefix=".machine-sow-", dir=path.parent) as folder:
        pending = Path(folder) / path.name
        yield pending
        os.replace(pending, path)


def check_sheet_size(title, rows, columns):
    if rows > 1_048_576 or columns > 16_384:
        raise ValueError(f"工作表“{title}”超过 Excel 的行列上限，请分区导出。")


def check_cell(value, title):
    # openpyxl silently cuts long strings at 32,767 characters.
    if isinstance(value, str) and len(value) > 32_767:
        raise ValueError(f"工作表“{title}”有单元格超过 32767 个字符，请缩短材料字段后重试。")
    return value
