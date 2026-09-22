from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import pandas as pd

from .core import CORNER_DISPLAY, generate_field_numbers, generate_machine_numbers, normalize_corner
from .layout import (
    build_field_machine_lookup,
    build_machine_loading_order,
    build_master_layout_table,
    matrix_from_column,
)
from .materials import attach_materials_by_field_id, attach_materials_sequential, build_unassigned_materials
from .models import CheckIssue


@dataclass
class PlanResult:
    parameters: dict[str, Any]
    field_matrix: list[list[int]]
    machine_matrix: list[list[str]]
    material_matrix: list[list[object]]
    layout_df: pd.DataFrame
    lookup_df: pd.DataFrame
    loading_order_df: pd.DataFrame
    unassigned_df: pd.DataFrame
    issues: list[CheckIssue]
    generated_at: datetime
    material_imported: bool
    material_total: int


def generate_plan_from_layout(project):
    """New native planning entry point; legacy generate_plan remains rectangular."""
    from .planning.sowing import generate_plan_from_layout as generate
    return generate(project)


def generate_plan(
    *,
    length: int,
    width: int,
    field_start: str,
    field_traversal_mode: str = "serpentine",
    machine_start: str,
    port_count: int = 2,
    material_df: pd.DataFrame | None = None,
    material_mode: str | None = None,
    field_id_col: str | None = None,
    material_name_col: str | None = None,
    empty_label: str = "空位",
) -> PlanResult:
    field_corner = normalize_corner(field_start)
    machine_corner = normalize_corner(machine_start)
    field_matrix = generate_field_numbers(length, width, field_corner, field_traversal_mode)
    machine_matrix = generate_machine_numbers(length, width, machine_corner, port_count)
    layout_df = build_master_layout_table(field_matrix, machine_matrix)
    unassigned_df = build_unassigned_materials([])
    issues: list[CheckIssue] = []

    material_imported = material_df is not None
    material_total = 0 if material_df is None else len(material_df)
    normalized_material_mode = material_mode or "none"

    if material_df is not None:
        if not material_name_col:
            raise ValueError("导入材料清单时必须指定 material_name_col。")
        normalized_material_mode = normalized_material_mode or "sequential"
        if normalized_material_mode == "sequential":
            layout_df, unassigned_df, issues = attach_materials_sequential(
                layout_df, material_df, material_name_col, empty_label=empty_label
            )
        elif normalized_material_mode == "by_field_id":
            if not field_id_col:
                raise ValueError("by_field_id 模式必须指定 field_id_col。")
            layout_df, unassigned_df, issues = attach_materials_by_field_id(
                layout_df,
                material_df,
                field_id_col,
                material_name_col,
                empty_label=empty_label,
            )
        else:
            raise ValueError("material_mode 必须为 sequential、by_field_id 或不导入。")

    parameters = {
        "length": length,
        "width": width,
        "capacity": length * width,
        "field_start": CORNER_DISPLAY[field_corner],
        "field_traversal_mode": field_traversal_mode,
        "machine_start": CORNER_DISPLAY[machine_corner],
        "port_count": port_count,
        "material_mode": normalized_material_mode if material_imported else "none",
        "empty_label": empty_label,
    }

    return PlanResult(
        parameters=parameters,
        field_matrix=field_matrix,
        machine_matrix=machine_matrix,
        material_matrix=matrix_from_column(layout_df, "material_name"),
        layout_df=layout_df,
        lookup_df=build_field_machine_lookup(layout_df),
        loading_order_df=build_machine_loading_order(layout_df),
        unassigned_df=unassigned_df,
        issues=issues,
        generated_at=datetime.now(),
        material_imported=material_imported,
        material_total=material_total,
    )
