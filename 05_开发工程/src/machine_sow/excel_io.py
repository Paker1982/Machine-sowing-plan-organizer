from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from . import __version__
from .layout import build_user_master_layout
from .plan import PlanResult
from .planning.output import atomic_output, check_cell, check_sheet_size

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(name="Microsoft YaHei", color="FFFFFF", bold=True, size=11)
BODY_FONT = Font(name="Microsoft YaHei", size=10)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
THIN_SIDE = Side(style="thin", color="D9D9D9")
THIN_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)


def save_workbook(result: PlanResult, out_prefix: str | Path, *, material_source: str | Path | None = None) -> Path:
    output_path = _output_path(out_prefix)
    if material_source is not None:
        source = Path(material_source)
        if (output_path.resolve() == source.resolve()
                or (output_path.exists() and source.exists() and output_path.samefile(source))):
            raise ValueError("输出工作簿不能覆盖原材料清单，请另选文件名。")
    wb = Workbook()

    ws = wb.active
    ws.title = "参数说明"
    write_parameter_sheet(ws, result)

    write_matrix_sheet(wb.create_sheet("田间编号地图"), result.field_matrix)
    write_matrix_sheet(wb.create_sheet("机播编号地图"), result.machine_matrix, text_cells=True)
    write_matrix_sheet(wb.create_sheet("材料地图"), result.material_matrix, text_cells=True)
    write_table_sheet(wb.create_sheet("田间-机播对应表"), result.lookup_df, text_columns={"machine_id"})
    write_table_sheet(wb.create_sheet("机播装种顺序表"), result.loading_order_df, text_columns={"machine_id"})
    write_table_sheet(wb.create_sheet("总表 master_layout"), build_user_master_layout(result.layout_df), text_columns={"机播编号"})
    write_check_report_sheet(wb.create_sheet("检查报告"), result)
    write_table_sheet(wb.create_sheet("未安排材料"), result.unassigned_df)

    auto_format_workbook(wb)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(output_path) as pending:
        wb.save(pending)
    return output_path


def write_parameter_sheet(ws: Worksheet, result: PlanResult) -> None:
    params = result.parameters
    arranged_count = int(result.layout_df["material_original_index"].notna().sum()) if result.material_imported else 0
    empty_count = int((result.layout_df["status"] == "empty_no_material").sum())
    rows = [
        ("项目", "值"),
        ("软件名称", "机播方案整理软件"),
        ("软件版本", f"v{__version__}"),
        ("生成时间", result.generated_at.strftime("%Y-%m-%d %H:%M:%S")),
        ("地块行数 length", params["length"]),
        ("地块列数 width", params["width"]),
        ("地块容量", params["capacity"]),
        ("田间编号起点", params["field_start"]),
        ("田间编号方式", params["field_traversal_mode"]),
        ("机播起点", params["machine_start"]),
        ("投种口数量", params["port_count"]),
        ("投种口定义", "按播种机前进方向左到右编号"),
        ("最后一趟处理", "虚拟列推导"),
        ("是否导入材料清单", "是" if result.material_imported else "否"),
        ("材料导入模式", params["material_mode"] if result.material_imported else "无"),
        ("材料总数", result.material_total if result.material_imported else "无"),
        ("已安排材料数", arranged_count if result.material_imported else "无"),
        ("未安排材料数", len(result.unassigned_df) if result.material_imported else "无"),
        ("空位数量", empty_count),
    ]
    for row in rows:
        ws.append([check_cell(value, ws.title) for value in row])


def write_matrix_sheet(ws: Worksheet, matrix: list[list[object]], text_cells: bool = False) -> None:
    if not matrix:
        return
    width = len(matrix[0])
    check_sheet_size(ws.title, len(matrix) + 1, width + 1)
    ws.append(["行\\列"] + list(range(1, width + 1)))
    for row_number, row in enumerate(matrix, start=1):
        ws.append([row_number] + ["" if _is_missing(value) else check_cell(value, ws.title) for value in row])
    if text_cells:
        for row in ws.iter_rows(min_row=2, min_col=2):
            for cell in row:
                cell.number_format = "@"


def write_table_sheet(ws: Worksheet, df: pd.DataFrame, text_columns: Iterable[str] | None = None) -> None:
    text_columns = set(text_columns or [])
    check_sheet_size(ws.title, len(df) + 1, len(df.columns))
    ws.append([check_cell(value, ws.title) for value in df.columns])
    for values in df.itertuples(index=False, name=None):
        ws.append(["" if _is_missing(value) else check_cell(value, ws.title) for value in values])

    for col_index, column_name in enumerate(df.columns, start=1):
        if column_name in text_columns:
            for row_index in range(2, ws.max_row + 1):
                ws.cell(row=row_index, column=col_index).number_format = "@"


def write_check_report_sheet(ws: Worksheet, result: PlanResult) -> None:
    summary_df = _build_check_summary(result)
    ws.append(["汇总报告"])
    ws.append(list(summary_df.columns))
    for record in summary_df.to_dict("records"):
        ws.append(list(record.values()))

    ws.append([])
    detail_columns = ["问题类型", "材料序号（不含表头和空行）", "field_id", "material_name", "处理方式"]
    ws.append(["详细问题表"])
    ws.append(detail_columns)
    for record in result.unassigned_df.to_dict("records"):
        ws.append(
            [
                record.get("reason", ""),
                record.get("material_original_index", ""),
                "" if _is_missing(record.get("field_id")) else record.get("field_id"),
                "" if _is_missing(record.get("material_name")) else record.get("material_name"),
                "未安排",
            ]
        )


def auto_format_workbook(wb: Workbook) -> None:
    for ws in wb.worksheets:
        _style_sheet(ws)
        _auto_width(ws)
        ws.freeze_panes = "A2"


def _build_check_summary(result: PlanResult) -> pd.DataFrame:
    issue_counts = {issue.issue_type: issue.count for issue in result.issues}
    empty_count = int((result.layout_df["status"] == "empty_no_material").sum())
    arranged_count = int(result.layout_df["material_original_index"].notna().sum()) if result.material_imported else 0
    rows = [
        ("地块容量", "通过", result.parameters["capacity"], "length × width"),
        ("投种口数量", "通过", result.parameters["port_count"], "仅支持 2 或 4"),
        ("材料导入", "通过" if result.material_imported else "未导入", result.material_total, ""),
        ("已安排材料", "通过", arranged_count, ""),
        ("空位", "警告" if empty_count else "通过", empty_count, ""),
        ("未安排材料", "警告" if len(result.unassigned_df) else "通过", len(result.unassigned_df), ""),
        ("重复田间编号", "警告" if issue_counts.get("duplicate_field_id", 0) else "通过", issue_counts.get("duplicate_field_id", 0), ""),
        ("超出范围编号", "警告" if issue_counts.get("field_id_out_of_range", 0) else "通过", issue_counts.get("field_id_out_of_range", 0), ""),
        ("非法田间编号", "警告" if issue_counts.get("invalid_field_id", 0) else "通过", issue_counts.get("invalid_field_id", 0), ""),
        ("缺失田间编号", "警告" if issue_counts.get("missing_field_id", 0) else "通过", issue_counts.get("missing_field_id", 0), ""),
    ]
    return pd.DataFrame(rows, columns=["检查项", "结果", "数量", "说明"])


def _style_sheet(ws: Worksheet) -> None:
    for row in ws.iter_rows():
        for cell in row:
            # The nine legacy sheets contain literal data only.
            if cell.data_type in ("f", "e"):
                cell.data_type = "s"
            cell.font = BODY_FONT
            cell.alignment = CENTER
            cell.border = THIN_BORDER

    if ws.max_row >= 1 and ws.title not in {"田间编号地图", "机播编号地图", "材料地图"}:
        for cell in ws[1]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT

    if ws.title == "检查报告":
        for row_index in (1, 2, 14, 15):
            if row_index <= ws.max_row:
                for cell in ws[row_index]:
                    cell.fill = HEADER_FILL
                    cell.font = HEADER_FONT


def _auto_width(ws: Worksheet) -> None:
    for column_cells in ws.columns:
        max_length = 8
        column_letter = get_column_letter(column_cells[0].column)
        for cell in column_cells:
            if cell.value is not None:
                max_length = max(max_length, min(len(str(cell.value)) + 2, 36))
        ws.column_dimensions[column_letter].width = max_length
    for row_index in range(1, ws.max_row + 1):
        ws.row_dimensions[row_index].height = 22


def _output_path(out_prefix: str | Path) -> Path:
    prefix = Path(out_prefix)
    if prefix.suffix.lower() == ".xlsx":
        return prefix
    return prefix.with_name(prefix.name + "_机播方案.xlsx")


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except TypeError:
        return False
