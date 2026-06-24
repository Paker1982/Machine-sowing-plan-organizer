#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
机播计划生成器

功能：
1. 根据田间编号起点、机播起点、地块长宽，生成两个矩阵：田间编号、机播编号。
2. 输出：
   - 机播地图 Excel：两个 sheet，分别为“田间编号”和“机播编号”。
   - 田间编号-机播编号对应表 Excel：两列，按田间编号升序排列。

约定：
- length：长，沿田垄方向的材料数，也就是播种机每一趟经过的材料数；对应 Excel 行数。
- width：宽，垂直田垄方向的材料数，也就是总列数；对应 Excel 列数。
- 田间编号：沿“宽”的方向蛇形递增；每行到头后 180° 掉头进入下一行。
- 机播编号：沿“长”的方向蛇形递增；播种机每趟原则上播两列。
- 机播编号格式：趟数-投种口-本趟内材料序号。
- 投种口编号：1 永远表示播种机前进方向下的左侧投种口；2 永远表示右侧投种口。

依赖：openpyxl
安装：pip install openpyxl

示例：
python machine_sowing_plan_generator.py --field-start tr --machine-start tr --length 55 --width 99 --out-prefix S50
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Iterable, List, Tuple, Union

try:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
except ImportError as exc:
    raise SystemExit("缺少依赖 openpyxl。请先运行：pip install openpyxl") from exc


Corner = Tuple[str, str]  # (vertical, horizontal), vertical in {top,bottom}, horizontal in {left,right}
Matrix = List[List[Union[int, str]]]

CORNER_ALIASES: Dict[str, Corner] = {
    "左上": ("top", "left"),
    "上左": ("top", "left"),
    "top-left": ("top", "left"),
    "left-top": ("top", "left"),
    "tl": ("top", "left"),
    "lt": ("top", "left"),
    "右上": ("top", "right"),
    "上右": ("top", "right"),
    "top-right": ("top", "right"),
    "right-top": ("top", "right"),
    "tr": ("top", "right"),
    "rt": ("top", "right"),
    "左下": ("bottom", "left"),
    "下左": ("bottom", "left"),
    "bottom-left": ("bottom", "left"),
    "left-bottom": ("bottom", "left"),
    "bl": ("bottom", "left"),
    "lb": ("bottom", "left"),
    "右下": ("bottom", "right"),
    "下右": ("bottom", "right"),
    "bottom-right": ("bottom", "right"),
    "right-bottom": ("bottom", "right"),
    "br": ("bottom", "right"),
    "rb": ("bottom", "right"),
}

CORNER_DISPLAY = {
    ("top", "left"): "左上",
    ("top", "right"): "右上",
    ("bottom", "left"): "左下",
    ("bottom", "right"): "右下",
}


def normalize_corner(value: str) -> Corner:
    key = value.strip().lower().replace("_", "-").replace(" ", "")
    if key not in CORNER_ALIASES:
        allowed = "、".join(["左上", "右上", "左下", "右下"])
        raise ValueError(f"起点位置无法识别：{value!r}。允许值：{allowed}，也支持 TL/TR/BL/BR 或 top-left 等英文写法。")
    return CORNER_ALIASES[key]


def row_sequence(length: int, start_vertical: str, pass_index_zero_based: int = 0) -> List[int]:
    """Return row indices in travel/order direction for the given pass."""
    first_down = start_vertical == "top"
    moving_down = first_down if pass_index_zero_based % 2 == 0 else not first_down
    if moving_down:
        return list(range(length))
    return list(range(length - 1, -1, -1))


def generate_field_numbers(length: int, width: int, field_start: Corner) -> Matrix:
    """田间编号：沿宽方向蛇形递增。"""
    if length <= 0 or width <= 0:
        raise ValueError("length 和 width 必须为正整数。")

    start_vertical, start_horizontal = field_start
    matrix: Matrix = [["" for _ in range(width)] for _ in range(length)]

    rows = list(range(length)) if start_vertical == "top" else list(range(length - 1, -1, -1))
    first_cols = list(range(width)) if start_horizontal == "left" else list(range(width - 1, -1, -1))
    opposite_cols = list(reversed(first_cols))

    number = 1
    for row_order, r in enumerate(rows):
        cols = first_cols if row_order % 2 == 0 else opposite_cols
        for c in cols:
            matrix[r][c] = number
            number += 1
    return matrix


def pass_virtual_columns(width: int, start_horizontal: str, pass_number: int) -> List[int]:
    """
    Return two virtual columns for a machine pass.

    For odd width, the final pass may include one real column and one virtual out-of-field column.
    Keeping the virtual column is necessary to decide whether the real column uses port 1 or port 2.
    """
    p0 = pass_number - 1
    if start_horizontal == "right":
        return [width - 1 - 2 * p0, width - 2 - 2 * p0]
    return [2 * p0, 2 * p0 + 1]


def generate_machine_numbers(length: int, width: int, machine_start: Corner) -> Matrix:
    """机播编号：沿长方向蛇形递增，每趟原则上播两列。"""
    if length <= 0 or width <= 0:
        raise ValueError("length 和 width 必须为正整数。")

    start_vertical, start_horizontal = machine_start
    matrix: Matrix = [["" for _ in range(width)] for _ in range(length)]
    total_passes = (width + 1) // 2

    for pass_number in range(1, total_passes + 1):
        pass_idx = pass_number - 1
        rows = row_sequence(length, start_vertical, pass_idx)
        moving_down = rows[0] < rows[-1] if len(rows) > 1 else (start_vertical == "top" if pass_idx % 2 == 0 else start_vertical != "top")

        virtual_cols = pass_virtual_columns(width, start_horizontal, pass_number)
        actual_cols = [c for c in virtual_cols if 0 <= c < width]
        if not actual_cols:
            continue

        # 投种口定义基于播种机前进方向：
        # 向下走时，地图右侧/较大列号是左投种口（1），较小列号是右投种口（2）。
        # 向上走时，地图左侧/较小列号是左投种口（1），较大列号是右投种口（2）。
        left_port_col = max(virtual_cols) if moving_down else min(virtual_cols)
        right_port_col = min(virtual_cols) if moving_down else max(virtual_cols)
        port_by_col = {left_port_col: 1, right_port_col: 2}

        for within_pass_order, r in enumerate(rows, start=1):
            for c in actual_cols:
                port = port_by_col[c]
                matrix[r][c] = f"{pass_number}-{port}-{within_pass_order}"
    return matrix


def build_lookup(field_matrix: Matrix, machine_matrix: Matrix) -> List[Tuple[int, str]]:
    """Build two-column lookup table sorted by field number."""
    pairs: List[Tuple[int, str]] = []
    for r in range(len(field_matrix)):
        for c in range(len(field_matrix[0])):
            pairs.append((int(field_matrix[r][c]), str(machine_matrix[r][c])))
    pairs.sort(key=lambda x: x[0])
    return pairs


def write_matrix_sheet(ws, matrix: Matrix, text_cells: bool = False) -> None:
    for row in matrix:
        ws.append(row)

    font = Font(name="Arial", size=10)
    align = Alignment(horizontal="center", vertical="center")
    thin_gray = Side(style="thin", color="D9D9D9")
    border = Border(left=thin_gray, right=thin_gray, top=thin_gray, bottom=thin_gray)

    for row in ws.iter_rows():
        for cell in row:
            cell.font = font
            cell.alignment = align
            cell.border = border
            if text_cells:
                cell.number_format = "@"

    # 控制列宽，避免过宽。
    max_width = 13 if text_cells else 8
    for col_idx in range(1, ws.max_column + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = max_width
    for row_idx in range(1, ws.max_row + 1):
        ws.row_dimensions[row_idx].height = 18


def save_map_workbook(path: Path, field_matrix: Matrix, machine_matrix: Matrix) -> None:
    wb = Workbook()
    ws_field = wb.active
    ws_field.title = "田间编号"
    write_matrix_sheet(ws_field, field_matrix, text_cells=False)

    ws_machine = wb.create_sheet("机播编号")
    write_matrix_sheet(ws_machine, machine_matrix, text_cells=True)

    wb.save(path)


def save_lookup_workbook(path: Path, lookup_pairs: List[Tuple[int, str]]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "对应表"
    ws.append(["田间编号", "机播编号"])
    for pair in lookup_pairs:
        ws.append(list(pair))

    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(name="Microsoft YaHei", color="FFFFFF", bold=True, size=11)
    body_font = Font(name="Arial", size=10)
    align = Alignment(horizontal="center", vertical="center")
    thin_gray = Side(style="thin", color="D9D9D9")
    border = Border(left=thin_gray, right=thin_gray, top=thin_gray, bottom=thin_gray)

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align
        cell.border = border
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = body_font
            cell.alignment = align
            cell.border = border
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 16
    ws.freeze_panes = "A2"
    wb.save(path)


def generate_files(field_start: str, machine_start: str, length: int, width: int, out_prefix: str) -> Tuple[Path, Path]:
    fs = normalize_corner(field_start)
    ms = normalize_corner(machine_start)
    field_matrix = generate_field_numbers(length, width, fs)
    machine_matrix = generate_machine_numbers(length, width, ms)
    lookup_pairs = build_lookup(field_matrix, machine_matrix)

    prefix = Path(out_prefix)
    map_path = prefix.with_name(prefix.name + "_机播地图.xlsx")
    lookup_path = prefix.with_name(prefix.name + "_田间编号-机播编号对应表.xlsx")

    save_map_workbook(map_path, field_matrix, machine_matrix)
    save_lookup_workbook(lookup_path, lookup_pairs)
    return map_path, lookup_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="根据起点和地块长宽生成田间编号/机播编号对应地图。")
    parser.add_argument("--field-start", required=False, help="田间编号起点：左上、右上、左下、右下。")
    parser.add_argument("--machine-start", required=False, help="机播起点：左上、右上、左下、右下。")
    parser.add_argument("--length", type=int, required=False, help="地块长：沿田垄方向的材料数，即 Excel 行数。")
    parser.add_argument("--width", type=int, required=False, help="地块宽：垂直田垄方向的材料数，即 Excel 列数。")
    parser.add_argument("--out-prefix", default="机播计划", help="输出文件名前缀。")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    field_start = args.field_start or input("田间编号起点（左上/右上/左下/右下）：").strip()
    machine_start = args.machine_start or input("机播起点（左上/右上/左下/右下）：").strip()
    length = args.length or int(input("地块长：沿田垄方向有几个材料：").strip())
    width = args.width or int(input("地块宽：垂直田垄方向有几个材料：").strip())

    map_path, lookup_path = generate_files(field_start, machine_start, length, width, args.out_prefix)

    fs = CORNER_DISPLAY[normalize_corner(field_start)]
    ms = CORNER_DISPLAY[normalize_corner(machine_start)]
    print("生成完成。")
    print(f"参数：田间编号起点={fs}；机播起点={ms}；长={length}；宽={width}")
    print(f"机播地图：{map_path.resolve()}")
    print(f"对应表：{lookup_path.resolve()}")


if __name__ == "__main__":
    main()
