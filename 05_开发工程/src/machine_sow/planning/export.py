from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from shapely import from_wkt

from .geometry import Cancelled, block_label, statistics
from .models import Project
from .output import atomic_output, check_cell, check_sheet_size
from .sowing import iter_plan_events, validate_for_export
from .trial_report import trial_checks, trial_rows


def safe_cell(value):
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value


def _check_cancelled(cancelled):
    if cancelled():
        raise Cancelled("导出已取消。")


def _write_sheet(wb, title, rows, columns, cancelled):
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.cell.cell import ERROR_CODES
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    ws = wb.create_sheet(title)
    columns = columns or ["无记录"]
    check_sheet_size(title, len(rows) + 1, len(columns))
    last_column = get_column_letter(len(columns))
    extent = f"A1:{last_column}{len(rows) + 1}"
    # The streaming writer emits the sheet dimension when this callable exists.
    # Read-only Excel clients rely on it for max_row/max_column.
    ws.calculate_dimension = lambda: extent
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = extent
    font = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="175B58")
    header = []
    for index, label in enumerate(columns, 1):
        ws.column_dimensions[get_column_letter(index)].width = 22
        cell = WriteOnlyCell(ws, value=check_cell(label, title))
        cell.data_type = "s"
        cell.font = font
        cell.fill = fill
        header.append(cell)
    ws.append(header)

    def row_values(row):
        for key in columns:
            value = check_cell(safe_cell(row.get(key)), title)
            # openpyxl infers a formula or an Excel error for these strings.
            if isinstance(value, str) and (value.startswith("=") or value in ERROR_CODES):
                cell = WriteOnlyCell(ws, value=value)
                cell.data_type = "s"
                yield cell
            else:
                yield value

    for index, row in enumerate(rows):
        if index % 100 == 0:
            _check_cancelled(cancelled)
        ws.append(row_values(row))
    ws.close()


def export_workbook(project: Project, path: str | Path, cancelled=lambda: False) -> Path:
    from openpyxl import Workbook

    _check_cancelled(cancelled)
    events = []
    for index, event in enumerate(iter_plan_events(project)):
        if index % 100 == 0:
            _check_cancelled(cancelled)
        events.append(event)
    params = [
        {
            "分区": r.name,
            **asdict(r.parameters),
            "投种口数": r.port_count,
            "机具行距": r.machine_spacing,
            "编号起点": r.field_start,
            "编号方式": r.field_mode,
            "机播起点": r.machine_start,
            "分块起点": r.block_starts,
        }
        for r in project.regions
    ]
    metadata = [
        {
            "项目": project.name,
            "项目ID": project.uid,
            "布局版本": project.revision,
            "坐标来源": project.coordinate_source,
            "坐标系": project.crs or "局部米制",
            "单位": "米",
            "说明": "转场、地头掉头与障碍跨越须现场核对；此文件不是农机导航指令",
        }
    ]
    plots = []
    for region in project.regions:
        for p in region.plots:
            if len(plots) % 100 == 0:
                _check_cancelled(cancelled)
            center = from_wkt(p.geometry).centroid
            plots.append(
                {
                    "小区ID": p.uid,
                    "分区": region.name,
                    "作业块": block_label(region, p) if region.parameters.side_gap else p.block,
                    "小区编号": p.number,
                    "空间行": p.grid_row,
                    "空间列": p.grid_col,
                    "中心X_m": center.x,
                    "中心Y_m": center.y,
                    "几何WKT": p.geometry,
                    "材料": p.material.get("name", "") if p.material else "",
                    "完整材料记录": p.material,
                    "坐标来源": project.coordinate_source,
                    "坐标系": project.crs or "局部米制",
                    "布局版本": project.revision,
                }
            )
    counts = Counter(event["状态"] for event in events)
    reports = [
        {"项目": "空口数", "值": counts["空口"]},
        {"项目": "缺种/预留行数", "值": counts["缺种/预留"]},
        {"项目": "未安排材料记录", "值": len(project.unassigned)},
    ]
    raw = [
        {"来源文件": s["path"], "工作表": s.get("sheet", ""), **row}
        for s in project.sources
        for row in s.get("rows", [])
    ]
    by_port = sorted(events, key=lambda e: (e["分区"], e["作业块"], e["趟数"], e["投种口"], e["本趟序号"]))
    tables = [
        ("项目说明", metadata),
        ("分区参数", params),
        ("分区统计", statistics(project)["regions"]),
        ("小区坐标与材料", plots),
        ("机播装种顺序", events),
        ("分口装种清单", by_port),
        ("检查报告", reports),
        ("未安排材料", project.unassigned),
        ("原始材料记录", raw),
    ]
    design = []
    for row in trial_rows(project):
        if len(design) % 100 == 0:
            _check_cancelled(cancelled)
        design.append(row)
    if design:
        tables.append(("田间试验设计", design))
        reports.extend([
            {"项目": "试验设计位置数", "值": len(design)},
            {"项目": "其中缺种预留小区", "值": sum(r["安排状态"] == "缺种预留" for r in design)},
        ])
    reports.extend(trial_checks(project, design))
    path = Path(path)
    wb = Workbook(write_only=True)
    try:
        for title, rows in tables:
            if title in ("未安排材料", "原始材料记录"):
                columns = list(dict.fromkeys(key for row in rows for key in row))
            else:
                columns = list(rows[0]) if rows else []
            _write_sheet(wb, title, rows, columns, cancelled)
        with atomic_output(path) as pending:
            with pending.open("wb") as output:
                wb.save(output)
            _check_cancelled(cancelled)
    finally:
        # openpyxl removes sheet XML after save. An aborted streaming workbook
        # has no public discard method and otherwise retains temp files until exit.
        for ws in wb.worksheets:
            if ws._writer is not None and Path(ws._writer.out).exists():
                if not ws.closed:
                    ws.close()
                ws._writer.cleanup()
    return path


def export_coordinates(project: Project, path: str | Path, cancelled=lambda: False) -> None:
    validate_for_export(project)
    header = [
        "project_uid",
        "layout_revision",
        "plot_uid",
        "plot_no",
        "region_uid",
        "x_m",
        "y_m",
        "geometry_wkt",
        "crs",
        "coordinate_source",
        "unit",
    ]
    with atomic_output(Path(path)) as pending, pending.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        for region in project.regions:
            for index, plot in enumerate(region.plots):
                if index % 100 == 0:
                    _check_cancelled(cancelled)
                center = from_wkt(plot.geometry).centroid
                writer.writerow(
                    [
                        project.uid,
                        project.revision,
                        plot.uid,
                        plot.number,
                        plot.region_uid,
                        center.x,
                        center.y,
                        plot.geometry,
                        project.crs or "LOCAL_METRE",
                        project.coordinate_source,
                        "m",
                    ]
                )
        _check_cancelled(cancelled)
