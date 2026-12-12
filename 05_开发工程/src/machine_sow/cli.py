from __future__ import annotations

import argparse
from pathlib import Path

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pandas as pd


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="生成完整机播方案 Excel 工作簿。")
    parser.add_argument("--field-start", required=False, default="左上", help="田间编号起点：左上、右上、左下、右下。")
    parser.add_argument(
        "--field-mode",
        "--field-traversal-mode",
        dest="field_traversal_mode",
        default="serpentine",
        help="田间编号方式：serpentine 或 row_restart。",
    )
    parser.add_argument("--machine-start", required=False, default="左上", help="机播起点：左上、右上、左下、右下。")
    parser.add_argument("--port-count", type=int, default=2, help="投种口数量：2 或 4。")
    parser.add_argument("--length", type=int, required=False, help="地块行数：沿机播方向的材料数。")
    parser.add_argument("--width", type=int, required=False, help="地块列数：垂直机播方向的材料数。")
    parser.add_argument("--out-prefix", default="机播计划", help="输出文件名前缀。")
    parser.add_argument("--material-file", help="可选材料清单文件，支持 .xlsx 或 .csv。")
    parser.add_argument("--material-mode", choices=["sequential", "by_field_id"], default="sequential", help="材料导入模式。")
    parser.add_argument("--field-id-col", help="by_field_id 模式下的田间编号列名。")
    parser.add_argument("--material-name-col", help="材料名称列名。")
    parser.add_argument("--empty-label", default="空位", help="材料不足时的空位显示文本。")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    from .excel_io import save_workbook
    from .plan import generate_plan
    from .materials import read_material_file

    material_df: pd.DataFrame | None = None
    material_name_col = args.material_name_col
    field_id_col = args.field_id_col

    if args.material_file:
        material_df = read_material_file(args.material_file)
        material_name_col = _resolve_column(material_df, material_name_col, ["material_name", "材料名称", "材料来源"], "材料名称")
        if args.material_mode == "by_field_id":
            field_id_col = _resolve_column(material_df, field_id_col, ["field_id", "田间编号"], "田间编号")

    length = args.length if args.length is not None else int(input("地块行数：沿机播方向有几个材料：").strip())
    width = args.width if args.width is not None else int(input("地块列数：垂直机播方向有几个材料：").strip())

    result = generate_plan(
        length=length,
        width=width,
        field_start=args.field_start,
        field_traversal_mode=args.field_traversal_mode,
        machine_start=args.machine_start,
        port_count=args.port_count,
        material_df=material_df,
        material_mode=args.material_mode if material_df is not None else None,
        field_id_col=field_id_col,
        material_name_col=material_name_col,
        empty_label=args.empty_label,
    )
    output_path = save_workbook(result, Path(args.out_prefix), material_source=args.material_file)

    print("生成完成。")
    print(f"输出文件：{output_path.resolve()}")


def _resolve_column(df: pd.DataFrame, requested: str | None, candidates: list[str], label: str) -> str:
    if requested:
        if requested not in df.columns:
            raise ValueError(f"材料清单中不存在{label}列：{requested}")
        return requested
    for candidate in candidates:
        if candidate in df.columns:
            return candidate
    if len(df.columns) == 1:
        return str(df.columns[0])
    raise ValueError(f"请通过命令行参数指定{label}列。")


if __name__ == "__main__":
    main()
