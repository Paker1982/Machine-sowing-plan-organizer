"""Column and target checks shared by native and rectangular material imports."""

from __future__ import annotations

import re
from collections.abc import Collection, Hashable, Iterable
from decimal import Decimal, InvalidOperation
from numbers import Integral
from typing import TypeVar

Target = TypeVar("Target", bound=Hashable)


def validate_mapping(columns: Collection[str], name: str, identity: str = "", number: str = "") -> None:
    if len(columns) != len(set(columns)):
        raise ValueError("材料清单存在重复列名。")
    if not name:
        raise ValueError("请选择材料名称列。")
    missing = [key for key in (name, identity, number) if key and key not in columns]
    if missing:
        raise ValueError(f"材料清单缺少必要列：{', '.join(missing)}")
    if number == name:
        raise ValueError("田间或小区编号与材料名称不能使用同一列。")


def index_targets(pairs: Iterable[tuple[str | int | float, Target]]) -> dict[int, Target]:
    targets = {}
    for number, target in pairs:
        if (isinstance(number, str) and number.strip().isdecimal()) or (
            isinstance(number, float) and number.is_integer()
        ):
            number = int(number)
        if isinstance(number, bool) or not isinstance(number, Integral) or number < 1:
            raise ValueError("布局中的田间或小区编号必须为正整数。")
        if number in targets:
            raise ValueError(f"布局中的田间或小区编号重复：{number}。")
        targets[int(number)] = target
    if len(set(targets.values())) != len(targets):
        raise ValueError("布局中的小区 ID 重复，请先检查布局。")
    return targets


def match_number(
    raw: str, targets: dict[int, Target], assigned: Collection[Target], *, allow_decimal: bool = False
) -> tuple[Target | None, str | None]:
    """Match only exact integers. The rectangular reader also accepts e.g. 1.0."""
    text = raw.strip()
    if not text:
        return None, "missing_field_id"
    if "_" in text or (not allow_decimal and not re.fullmatch(r"[+-]?\d+", text)):
        return None, "invalid_field_id"
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None, "invalid_field_id"
    if not number.is_finite() or number != number.to_integral_value():
        return None, "invalid_field_id"
    # Decimal compares exactly to integer keys, even for long numeric strings.
    # Avoid expanding a large exponent to a Python integer just to reject it.
    target = targets.get(number)
    if target is None:
        return None, "field_id_out_of_range"
    if target in assigned:
        return None, "duplicate_field_id"
    return target, None
