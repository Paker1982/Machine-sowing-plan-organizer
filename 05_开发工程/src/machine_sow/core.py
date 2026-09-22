from __future__ import annotations

from typing import Dict, List, Tuple, Union

Corner = Tuple[str, str]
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

FIELD_TRAVERSAL_MODES = {"serpentine", "row_restart"}
PORT_COUNTS = {2, 4}


def normalize_corner(value: str | Corner) -> Corner:
    if isinstance(value, tuple):
        if value in CORNER_DISPLAY:
            return value
        raise ValueError(f"起点位置无法识别：{value!r}。")

    key = str(value).strip().lower().replace("_", "-").replace(" ", "")
    if key not in CORNER_ALIASES:
        allowed = "、".join(["左上", "右上", "左下", "右下"])
        raise ValueError(f"起点位置无法识别：{value!r}。允许值：{allowed}，也支持 TL/TR/BL/BR 或 top-left 等英文写法。")
    return CORNER_ALIASES[key]


def validate_dimensions(length: int, width: int) -> None:
    if int(length) != length or int(width) != width or length <= 0 or width <= 0:
        raise ValueError("length 和 width 必须为正整数。")


def validate_field_traversal_mode(field_traversal_mode: str) -> str:
    mode = str(field_traversal_mode).strip().lower()
    if mode not in FIELD_TRAVERSAL_MODES:
        raise ValueError("field_traversal_mode 必须为 serpentine 或 row_restart。")
    return mode


def validate_port_count(port_count: int) -> int:
    if port_count not in PORT_COUNTS:
        raise ValueError("port_count 只能为 2 或 4。")
    return port_count


def row_sequence(length: int, start_vertical: str, pass_index_zero_based: int = 0) -> List[int]:
    first_down = start_vertical == "top"
    moving_down = first_down if pass_index_zero_based % 2 == 0 else not first_down
    if moving_down:
        return list(range(length))
    return list(range(length - 1, -1, -1))


def generate_field_numbers(
    length: int,
    width: int,
    field_start: str | Corner,
    field_traversal_mode: str = "serpentine",
) -> List[List[int]]:
    validate_dimensions(length, width)
    start_vertical, start_horizontal = normalize_corner(field_start)
    mode = validate_field_traversal_mode(field_traversal_mode)

    matrix = [[0 for _ in range(width)] for _ in range(length)]
    rows = list(range(length)) if start_vertical == "top" else list(range(length - 1, -1, -1))
    first_cols = list(range(width)) if start_horizontal == "left" else list(range(width - 1, -1, -1))
    opposite_cols = list(reversed(first_cols))

    number = 1
    for row_order, row_index in enumerate(rows):
        if mode == "serpentine" and row_order % 2 == 1:
            cols = opposite_cols
        else:
            cols = first_cols
        for col_index in cols:
            matrix[row_index][col_index] = number
            number += 1
    return matrix


def pass_virtual_columns(width: int, start_horizontal: str, pass_number: int, port_count: int = 2) -> List[int]:
    if width <= 0:
        raise ValueError("width 必须为正整数。")
    if pass_number <= 0:
        raise ValueError("pass_number 必须从 1 开始。")
    port_count = validate_port_count(port_count)

    pass_index = pass_number - 1
    if start_horizontal == "right":
        start_col = width - 1 - pass_index * port_count
        return [start_col - offset for offset in range(port_count)]
    if start_horizontal == "left":
        start_col = pass_index * port_count
        return [start_col + offset for offset in range(port_count)]
    raise ValueError("start_horizontal 必须为 left 或 right。")


def _moving_down_for_pass(start_vertical: str, pass_index_zero_based: int, length: int) -> bool:
    if length == 1:
        first_down = start_vertical == "top"
        return first_down if pass_index_zero_based % 2 == 0 else not first_down
    rows = row_sequence(length, start_vertical, pass_index_zero_based)
    return rows[0] < rows[-1]


def generate_machine_numbers(
    length: int,
    width: int,
    machine_start: str | Corner,
    port_count: int = 2,
) -> List[List[str]]:
    validate_dimensions(length, width)
    port_count = validate_port_count(port_count)
    start_vertical, start_horizontal = normalize_corner(machine_start)

    matrix = [["" for _ in range(width)] for _ in range(length)]
    total_passes = (width + port_count - 1) // port_count

    for pass_number in range(1, total_passes + 1):
        pass_index = pass_number - 1
        rows = row_sequence(length, start_vertical, pass_index)
        moving_down = _moving_down_for_pass(start_vertical, pass_index, length)

        virtual_cols = pass_virtual_columns(width, start_horizontal, pass_number, port_count)
        actual_cols = [col for col in virtual_cols if 0 <= col < width]
        if not actual_cols:
            continue

        ordered_cols = sorted(virtual_cols, reverse=moving_down)
        port_by_col = {col: port_index + 1 for port_index, col in enumerate(ordered_cols)}

        for within_pass_id, row_index in enumerate(rows, start=1):
            for col_index in actual_cols:
                port_id = port_by_col[col_index]
                matrix[row_index][col_index] = f"{pass_number}-{port_id}-{within_pass_id}"

    return matrix


def parse_machine_id(machine_id: str) -> Tuple[int, int, int]:
    parts = str(machine_id).split("-")
    if len(parts) != 3:
        raise ValueError(f"机播编号格式错误：{machine_id!r}")
    try:
        pass_id, port_id, within_pass_id = (int(part) for part in parts)
    except ValueError as exc:
        raise ValueError(f"机播编号格式错误：{machine_id!r}") from exc
    return pass_id, port_id, within_pass_id
