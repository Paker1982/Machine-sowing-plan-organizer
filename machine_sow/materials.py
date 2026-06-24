from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from .models import CheckIssue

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
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix == ".xlsx":
        df = pd.read_excel(file_path)
    elif suffix == ".csv":
        df = pd.read_csv(file_path)
    else:
        raise ValueError("材料清单仅支持 .xlsx 或 .csv 文件。")
    df.columns = [str(column).strip() for column in df.columns]
    return df


def attach_materials_sequential(
    layout_df: pd.DataFrame,
    material_df: pd.DataFrame,
    material_name_col: str,
    empty_label: str = "空位",
) -> tuple[pd.DataFrame, pd.DataFrame, list[CheckIssue]]:
    _ensure_columns(material_df, [material_name_col])

    updated = layout_df.copy(deep=True)
    unassigned_rows: list[dict[str, Any]] = []
    issues: list[CheckIssue] = []
    capacity = len(updated)
    ordered_layout_indexes = updated.sort_values("field_id").index.tolist()

    for material_index, layout_index in enumerate(ordered_layout_indexes[: len(material_df)]):
        if material_index >= capacity:
            break
        payload = _material_payload(material_df.iloc[material_index], material_index + 1, material_name_col)
        _assign_payload(updated, layout_index, payload, "normal")

    empty_count = max(capacity - len(material_df), 0)
    if empty_count:
        for layout_index in ordered_layout_indexes[len(material_df) :]:
            _mark_empty(updated, layout_index, empty_label)
        issues.append(CheckIssue("empty_no_material", empty_count, f"材料数量少于地块容量，产生 {empty_count} 个空位。"))

    extra_count = max(len(material_df) - capacity, 0)
    if extra_count:
        for material_index in range(capacity, len(material_df)):
            unassigned_rows.append(
                _unassigned_row(
                    material_df.iloc[material_index],
                    material_index + 1,
                    material_name_col,
                    raw_field_id=pd.NA,
                    reason="unassigned_over_capacity",
                )
            )
        issues.append(CheckIssue("unassigned_over_capacity", extra_count, f"材料数量超过地块容量，{extra_count} 条未安排。"))

    return updated, _unassigned_df(unassigned_rows), issues


def attach_materials_by_field_id(
    layout_df: pd.DataFrame,
    material_df: pd.DataFrame,
    field_id_col: str,
    material_name_col: str,
    empty_label: str = "空位",
) -> tuple[pd.DataFrame, pd.DataFrame, list[CheckIssue]]:
    _ensure_columns(material_df, [field_id_col, material_name_col])

    updated = layout_df.copy(deep=True)
    capacity = int(updated["field_id"].max())
    layout_index_by_field = {int(row.field_id): idx for idx, row in updated[["field_id"]].iterrows()}
    assigned_fields: set[int] = set()
    unassigned_rows: list[dict[str, Any]] = []
    counters: Counter[str] = Counter()

    for material_index, row in material_df.iterrows():
        original_index = int(material_index) + 1
        raw_field_id = row[field_id_col]
        parse_reason, field_id = _parse_field_id(raw_field_id)
        if parse_reason:
            counters[parse_reason] += 1
            unassigned_rows.append(
                _unassigned_row(row, original_index, material_name_col, raw_field_id=raw_field_id, reason=parse_reason)
            )
            continue
        assert field_id is not None
        if field_id < 1 or field_id > capacity:
            counters["field_id_out_of_range"] += 1
            unassigned_rows.append(
                _unassigned_row(row, original_index, material_name_col, raw_field_id=raw_field_id, reason="field_id_out_of_range")
            )
            continue
        if field_id in assigned_fields:
            counters["duplicate_field_id"] += 1
            unassigned_rows.append(
                _unassigned_row(row, original_index, material_name_col, raw_field_id=raw_field_id, reason="duplicate_field_id")
            )
            continue

        assigned_fields.add(field_id)
        payload = _material_payload(row, original_index, material_name_col)
        _assign_payload(updated, layout_index_by_field[field_id], payload, "normal")

    empty_count = capacity - len(assigned_fields)
    if empty_count:
        for field_id, layout_index in layout_index_by_field.items():
            if field_id not in assigned_fields:
                _mark_empty(updated, layout_index, empty_label)
        counters["empty_no_material"] += empty_count

    issues = [_issue_from_count(issue_type, count) for issue_type, count in counters.items() if count]
    return updated, _unassigned_df(unassigned_rows), issues


def build_unassigned_materials(rows: Iterable[dict[str, Any]]) -> pd.DataFrame:
    return _unassigned_df(list(rows))


def _ensure_columns(df: pd.DataFrame, required_columns: list[str]) -> None:
    missing = [column for column in required_columns if column not in df.columns]
    if missing:
        raise ValueError(f"材料清单缺少必要列：{', '.join(missing)}")


def _material_payload(row: pd.Series, original_index: int, material_name_col: str) -> dict[str, Any]:
    return {
        "material_original_index": original_index,
        "material_id": _first_existing_value(row, ["material_id", "材料编号", "材料ID"]),
        "material_name": _clean_value(row.get(material_name_col)),
        "material_group": _first_existing_value(row, ["material_group", "group", "材料分组", "分组"]),
        "tester": _first_existing_value(row, ["tester", "测交种", "父本"]),
        "note": _first_existing_value(row, ["note", "备注"]),
    }


def _assign_payload(updated: pd.DataFrame, layout_index: int, payload: dict[str, Any], status: str) -> None:
    for column, value in payload.items():
        updated.at[layout_index, column] = value
    updated.at[layout_index, "status"] = status


def _mark_empty(updated: pd.DataFrame, layout_index: int, empty_label: str) -> None:
    updated.at[layout_index, "material_name"] = empty_label
    updated.at[layout_index, "status"] = "empty_no_material"


def _unassigned_row(
    row: pd.Series,
    original_index: int,
    material_name_col: str,
    raw_field_id: Any,
    reason: str,
) -> dict[str, Any]:
    payload = _material_payload(row, original_index, material_name_col)
    return {
        "material_original_index": payload["material_original_index"],
        "field_id": _clean_value(raw_field_id),
        "material_id": payload["material_id"],
        "material_name": payload["material_name"],
        "material_group": payload["material_group"],
        "tester": payload["tester"],
        "reason": reason,
        "note": payload["note"],
    }


def _unassigned_df(rows: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=UNASSIGNED_COLUMNS)


def _first_existing_value(row: pd.Series, columns: list[str]) -> Any:
    for column in columns:
        if column in row.index:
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


def _parse_field_id(value: Any) -> tuple[str | None, int | None]:
    if _is_missing(value):
        return "missing_field_id", None

    if isinstance(value, str):
        text = value.strip()
        if not text:
            return "missing_field_id", None
        try:
            return None, int(text)
        except ValueError:
            try:
                numeric = float(text)
            except ValueError:
                return "invalid_field_id", None
            if numeric.is_integer():
                return None, int(numeric)
            return "invalid_field_id", None

    if isinstance(value, float):
        if value.is_integer():
            return None, int(value)
        return "invalid_field_id", None

    try:
        return None, int(value)
    except (TypeError, ValueError):
        return "invalid_field_id", None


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
