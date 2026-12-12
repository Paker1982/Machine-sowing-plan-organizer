from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd

from .models import CheckIssue
from .planning.material_matching import index_targets, match_number, validate_mapping

UNASSIGNED_COLUMNS = [
    "material_original_index",
    "field_id",
    "material_id",
    "material_name",
    "material_group",
    "tester",
    "reason",
    "note",
]


def read_material_file(path: str | Path) -> pd.DataFrame:
    from .planning.materials import read_source

    columns, rows, _ = read_source(path)
    return pd.DataFrame([r["fields"] for r in rows], columns=columns)


def attach_materials_sequential(
    layout_df: pd.DataFrame,
    material_df: pd.DataFrame,
    material_name_col: str,
    empty_label: str = "空位",
) -> tuple[pd.DataFrame, pd.DataFrame, list[CheckIssue]]:
    return _attach_materials(layout_df, material_df, material_name_col, empty_label)


def attach_materials_by_field_id(
    layout_df: pd.DataFrame,
    material_df: pd.DataFrame,
    field_id_col: str,
    material_name_col: str,
    empty_label: str = "空位",
) -> tuple[pd.DataFrame, pd.DataFrame, list[CheckIssue]]:
    if not field_id_col:
        raise ValueError("请指定田间编号列。")
    return _attach_materials(layout_df, material_df, material_name_col, empty_label, field_id_col)


def _attach_materials(
    layout_df: pd.DataFrame,
    material_df: pd.DataFrame,
    name_column: str,
    empty_label: str,
    number_column: str = "",
) -> tuple[pd.DataFrame, pd.DataFrame, list[CheckIssue]]:
    validate_mapping(material_df.columns, name_column, number=number_column)
    targets = index_targets((number, position) for position, number in enumerate(layout_df["field_id"]))
    ordered = [targets[n] for n in sorted(targets)] if not number_column else []
    assigned = {}
    unassigned = []
    counters: Counter[str] = Counter()

    # iterrows() can coerce large integer IDs to floats when another column
    # contains a decimal. Preserve each column's scalar values independently.
    for index, values in enumerate(material_df.itertuples(index=False, name=None)):
        row = dict(zip(material_df.columns, values))
        payload = _material_payload(row, index + 1, name_column)
        if payload["material_name"] is pd.NA:
            raise ValueError(f"第 {index + 1} 条材料缺少材料名称，请明确填写名称或预留标记。")

        raw = pd.NA
        if number_column:
            raw = _clean_value(row[number_column])
            text = "" if raw is pd.NA else str(raw)
            target, reason = match_number(text, targets, assigned, allow_decimal=True)
        elif index < len(ordered):
            target, reason = ordered[index], None
        else:
            target, reason = None, "unassigned_over_capacity"
        if reason:
            counters[reason] += 1
            unassigned.append({**payload, "field_id": raw, "reason": reason})
        else:
            assigned[target] = {**payload, "status": "normal"}

    # Write all material columns in physical row order, including empty plots.
    # This clears obsolete IDs and notes on replacement, even with reused index labels.
    empty = {key: pd.NA for key in UNASSIGNED_COLUMNS if key not in ("field_id", "reason")}
    empty.update(material_name=empty_label, status="empty_no_material")
    updated = layout_df.copy(deep=True)
    records = [assigned.get(i, empty) for i in range(len(updated))]
    for column in empty:
        updated[column] = pd.array([row[column] for row in records], dtype=object)
    counters["empty_no_material"] = len(updated) - len(assigned)
    issues = [_issue_from_count(key, count) for key, count in counters.items() if count]
    return updated, _unassigned_df(unassigned), issues


def build_unassigned_materials(rows: Iterable[dict[str, Any]]) -> pd.DataFrame:
    return _unassigned_df(list(rows))


def _material_payload(row: dict[str, Any], original_index: int, material_name_col: str) -> dict[str, Any]:
    return {
        "material_original_index": original_index,
        "material_id": _first_existing_value(row, ["material_id", "材料编号", "材料ID"]),
        "material_name": _clean_value(row.get(material_name_col)),
        "material_group": _first_existing_value(row, ["material_group", "group", "材料分组", "分组"]),
        "tester": _first_existing_value(row, ["tester", "测交种", "父本"]),
        "note": _first_existing_value(row, ["note", "备注"]),
    }


def _unassigned_df(rows: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=UNASSIGNED_COLUMNS, dtype=object)


def _first_existing_value(row: dict[str, Any], columns: list[str]) -> Any:
    for column in columns:
        if column in row:
            return _clean_value(row.get(column))
    return pd.NA


def _clean_value(value: Any) -> Any:
    if _is_missing(value):
        return pd.NA
    if isinstance(value, str):
        text = value.strip()
        return text if text else pd.NA
    return value


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except TypeError:
        return False


def _issue_from_count(issue_type: str, count: int) -> CheckIssue:
    messages = {
        "empty_no_material": f"有 {count} 个田间位置没有对应材料，已标记为空位。",
        "unassigned_over_capacity": f"有 {count} 条材料超出地块容量，已列入未安排材料。",
        "duplicate_field_id": f"有 {count} 条材料田间编号重复，已保留第一条并将后续重复项列入未安排材料。",
        "field_id_out_of_range": f"有 {count} 条材料田间编号超出地块范围，已列入未安排材料。",
        "missing_field_id": f"有 {count} 条材料缺少田间编号，已列入未安排材料。",
        "invalid_field_id": f"有 {count} 条材料田间编号非法，已列入未安排材料。",
    }
    return CheckIssue(issue_type, count, messages.get(issue_type, f"{issue_type}: {count}"))
