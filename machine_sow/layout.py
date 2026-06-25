from __future__ import annotations

from typing import List

import pandas as pd

from .core import Matrix, parse_machine_id

MASTER_LAYOUT_COLUMNS = [
    "row_index",
    "col_index",
    "excel_row",
    "excel_col",
    "field_id",
    "pass_id",
    "port_id",
    "within_pass_id",
    "machine_id",
    "material_original_index",
    "material_id",
    "material_name",
    "material_group",
    "tester",
    "status",
    "note",
]


def build_master_layout_table(field_matrix: Matrix, machine_matrix: Matrix) -> pd.DataFrame:
    if not field_matrix or not field_matrix[0]:
        raise ValueError("field_matrix 不能为空。")
    if len(field_matrix) != len(machine_matrix) or len(field_matrix[0]) != len(machine_matrix[0]):
        raise ValueError("field_matrix 和 machine_matrix 尺寸必须一致。")

    records: List[dict] = []
    for row_index, field_row in enumerate(field_matrix):
        if len(field_row) != len(field_matrix[0]):
            raise ValueError("field_matrix 行长度不一致。")
        if len(machine_matrix[row_index]) != len(field_matrix[0]):
            raise ValueError("machine_matrix 行长度不一致。")
        for col_index, field_id in enumerate(field_row):
            machine_id = str(machine_matrix[row_index][col_index])
            pass_id, port_id, within_pass_id = parse_machine_id(machine_id)
            records.append(
                {
                    "row_index": row_index,
                    "col_index": col_index,
                    "excel_row": row_index + 1,
                    "excel_col": col_index + 1,
                    "field_id": int(field_id),
                    "pass_id": pass_id,
                    "port_id": port_id,
                    "within_pass_id": within_pass_id,
                    "machine_id": machine_id,
                    "material_original_index": pd.NA,
                    "material_id": pd.NA,
                    "material_name": pd.NA,
                    "material_group": pd.NA,
                    "tester": pd.NA,
                    "status": "normal",
                    "note": pd.NA,
                }
            )
    return pd.DataFrame(records, columns=MASTER_LAYOUT_COLUMNS)


def build_field_machine_lookup(layout_df: pd.DataFrame) -> pd.DataFrame:
    columns = ["field_id", "machine_id", "pass_id", "port_id", "within_pass_id", "material_name"]
    return layout_df.sort_values("field_id")[columns].reset_index(drop=True)


def build_machine_loading_order(layout_df: pd.DataFrame) -> pd.DataFrame:
    columns = ["pass_id", "within_pass_id", "port_id", "machine_id", "field_id", "material_name"]
    return layout_df.sort_values(["pass_id", "within_pass_id", "port_id"])[columns].reset_index(drop=True)


def build_user_master_layout(layout_df: pd.DataFrame) -> pd.DataFrame:
    export_df = layout_df[
        [
            "excel_row",
            "excel_col",
            "field_id",
            "machine_id",
            "pass_id",
            "port_id",
            "within_pass_id",
            "material_name",
        ]
    ].copy()
    export_df = export_df.rename(
        columns={
            "excel_row": "行号",
            "excel_col": "列号",
            "field_id": "田间编号",
            "machine_id": "机播编号",
            "pass_id": "趟数",
            "port_id": "投种口",
            "within_pass_id": "本趟序号",
            "material_name": "材料",
        }
    )
    return export_df.sort_values(["行号", "列号"]).reset_index(drop=True)


def matrix_from_column(layout_df: pd.DataFrame, value_column: str) -> list[list[object]]:
    if value_column not in layout_df.columns:
        raise ValueError(f"总表中不存在列：{value_column}")
    length = int(layout_df["row_index"].max()) + 1
    width = int(layout_df["col_index"].max()) + 1
    matrix: list[list[object]] = [["" for _ in range(width)] for _ in range(length)]
    for record in layout_df.to_dict("records"):
        value = record[value_column]
        matrix[int(record["row_index"])][int(record["col_index"])] = "" if pd.isna(value) else value
    return matrix
