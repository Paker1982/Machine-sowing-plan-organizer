"""Installed fonts shared by the desktop interface and rendered map exports."""
from __future__ import annotations

import sys
from functools import lru_cache

from PySide6.QtGui import QFont, QFontDatabase


@lru_cache(maxsize=1)
def _font_family() -> str:
    preferred = (
        ("PingFang SC", "Hiragino Sans GB", "Heiti SC", "Arial Unicode MS", "Microsoft YaHei")
        if sys.platform == "darwin"
        else ("Microsoft YaHei", "Noto Sans CJK SC", "WenQuanYi Micro Hei")
    )
    available = set(QFontDatabase.families())
    for family in preferred:
        if family in available:
            return family
    return QFontDatabase.systemFont(QFontDatabase.GeneralFont).family()


def ui_font(point_size: int = 10) -> QFont:
    """Prefer an installed Chinese font, retaining the Windows release default."""
    return QFont(_font_family(), point_size)
