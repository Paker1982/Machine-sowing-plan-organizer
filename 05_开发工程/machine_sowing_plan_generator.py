#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""兼容入口：实际逻辑位于 ``src/machine_sow``。"""

import sys
from pathlib import Path


SRC = Path(__file__).resolve().parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from machine_sow.cli import main


if __name__ == "__main__":
    main()
