from __future__ import annotations

import math
from collections.abc import Iterator

from shapely import from_wkt

from ..core import iter_machine_passes, normalize_corner, validate_dimensions
from .geometry import block_label, validate_regions
from .models import Plot, Project, Region


def _valid_line(line: list) -> bool:
    try:
        (x1, y1), (x2, y2) = line
        return (
            math.isfinite(x1)
            and math.isfinite(y1)
            and math.isfinite(x2)
            and math.isfinite(y2)
            and (x1 != x2 or y1 != y2)
        )
    except (TypeError, ValueError, OverflowError):
        return False


def _validate_plots(region: Region, plot_ids: set[str], numbers: set[int]) -> None:
    # Check the source rows before building the cell index. Overwriting a
    # duplicate grid key would silently drop an entire plot from the load list.
    occupied = set()
    for plot in region.plots:
        if plot.region_uid != region.uid or not plot.uid or plot.uid in plot_ids:
            raise ValueError(f"分区 {region.name} 存在重复或无效的小区 ID，请核对工程。")
        if not isinstance(plot.number, int) or plot.number <= 0 or plot.number in numbers:
            raise ValueError(f"分区 {region.name} 小区编号 {plot.number} 重复或无效，请核对工程。")
        cell = (plot.grid_row, plot.grid_col)
        if not isinstance(plot.grid_row, int) or not isinstance(plot.grid_col, int) or cell in occupied:
            raise ValueError(f"分区 {region.name} 小区 {plot.number} 网格位置重复或无效，请核对工程。")
        if (
            not isinstance(plot.row_lines, (list, tuple))
            or len(plot.row_lines) != region.parameters.rows_per_plot
            or not all(map(_valid_line, plot.row_lines))
        ):
            raise ValueError(f"分区 {region.name} 小区 {plot.number} 种植行数或坐标异常，请先重算。")
        occupied.add(cell)
        plot_ids.add(plot.uid)
        numbers.add(plot.number)


def validate_for_export(project: Project) -> None:
    if not project.scale_ready:
        raise ValueError("请先完成尺度标定。")
    validate_regions(project)
    if project.import_state == "failed":
        details = "\n".join(project.import_errors)
        raise ValueError("材料导入失败尚未处理，请重新导入对应分区，或撤回失败的导入状态。\n" + details)
    if not any(region.plots for region in project.regions):
        raise ValueError("尚未生成小区。")
    plot_ids: set[str] = set()
    numbers: set[int] = set()
    for region in project.regions:
        if region.stale:
            raise ValueError(f"分区 {region.name} 参数已修改，请先重算。")
        region.parameters.validate()
        if not isinstance(region.port_count, int) or region.port_count not in (2, 4):
            raise ValueError("仅支持双口和四口。")
        if not math.isfinite(region.machine_spacing) or not math.isclose(
            region.machine_spacing, region.parameters.row_spacing, abs_tol=1e-6
        ):
            raise ValueError(f"分区 {region.name} 的机具行距必须与种植行距一致。")
        _validate_plots(region, plot_ids, numbers)


def _work_blocks(region: Region) -> list[tuple[str, list[Plot]]]:
    groups: dict[str, list[Plot]] = {}
    for plot in region.plots:
        groups.setdefault(block_label(region, plot), []).append(plot)
    # Label order (including 1, 10, 2) is part of existing loading plans.
    return sorted(groups.items())


def iter_plan_events(project: Project) -> Iterator[dict]:
    """Yield loading records in project, block label, pass, position and port order."""
    validate_for_export(project)
    for region in project.regions:
        n = int(region.parameters.rows_per_plot)
        for block_name, plots in _work_blocks(region):
            rmin = min(p.grid_row for p in plots)
            cmin = min(p.grid_col for p in plots)
            length = max(p.grid_row for p in plots) - rmin + 1
            width = (max(p.grid_col for p in plots) - cmin + 1) * n
            validate_dimensions(length, width)
            if length * (width // n) != len(plots):
                raise ValueError(f"分区 {region.name} 作业块 {block_name} 的网格不完整，请先重新排列。")
            corner = normalize_corner(region.block_starts.get(block_name, region.machine_start))
            by_cell = {}
            for plot in plots:
                point = from_wkt(plot.geometry).centroid
                by_cell[plot.grid_row - rmin, plot.grid_col - cmin] = (plot, point.x, point.y)

            for pass_id, forward, rows, port_columns in iter_machine_passes(
                length, width, corner, region.port_count
            ):
                for within, row in enumerate(rows, start=1):
                    for port, col in enumerate(port_columns, start=1):
                        plot_col, k = divmod(col, n)
                        p, x, y = by_cell.get((row, plot_col), (None, None, None))
                        material = p.material if p else None
                        status = "播种" if material else ("缺种/预留" if p else "空口")
                        line = p.row_lines[k] if p else None
                        start, end = (
                            (line if forward else line[::-1]) if line else ((None, None), (None, None))
                        )
                        yield {
                            "项目ID": project.uid,
                            "布局版本": project.revision,
                            "分区ID": region.uid,
                            "分区": region.name,
                            "作业块": block_name,
                            "小区ID": p.uid if p else "",
                            "小区编号": p.number if p else "",
                            "小区内行号": k + 1 if p else "",
                            "趟数": pass_id,
                            "投种口": port,
                            "本趟序号": within,
                            "机播编号": f"{region.name}/{block_name}/{pass_id}-{port}-{within}",
                            "材料": material["name"] if material else "",
                            "材料ID": material.get("material_id", "") if material else "",
                            "条目ID": material["entry_uid"] if material else "",
                            "状态": status,
                            "起点X_m": start[0],
                            "起点Y_m": start[1],
                            "终点X_m": end[0],
                            "终点Y_m": end[1],
                            "中心X_m": x,
                            "中心Y_m": y,
                        }


def generate_plan_from_layout(project: Project) -> list[dict]:
    return list(iter_plan_events(project))
