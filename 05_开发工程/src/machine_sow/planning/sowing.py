from __future__ import annotations

from collections.abc import Iterator
import math

from shapely import from_wkt

from ..core import normalize_corner, pass_virtual_columns, row_sequence, validate_dimensions
from .geometry import validate_regions
from .models import Project


def validate_for_export(project: Project) -> None:
    if not project.scale_ready:
        raise ValueError("请先完成尺度标定。")
    validate_regions(project)
    if project.import_state == "failed":
        raise ValueError("材料导入失败尚未处理：请重新导入，或明确撤回本次失败导入。")
    if not any(region.plots for region in project.regions):
        raise ValueError("尚未生成小区。")
    for region in project.regions:
        if region.stale:
            raise ValueError(f"分区 {region.name} 参数已修改，请先重算。")
        if region.port_count not in (2, 4):
            raise ValueError("仅支持双口和四口。")
        if not math.isfinite(region.machine_spacing) or not math.isclose(
            region.machine_spacing, region.parameters.row_spacing, abs_tol=1e-6
        ):
            raise ValueError(f"分区 {region.name} 的机具行距必须与种植行距一致。")


def iter_plan_events(project: Project) -> Iterator[dict]:
    """Yield loading records in project, block label, pass, position and port order."""
    validate_for_export(project)
    for region in project.regions:
        n = region.parameters.rows_per_plot
        groups = {}
        for plot in region.plots:
            block_name = str(plot.block)
            if region.parameters.side_gap:
                block_name += f".列{plot.grid_col + 1}"
            groups.setdefault(block_name, []).append(plot)

        for block_name, plots in sorted(groups.items()):
            rmin = min(p.grid_row for p in plots)
            cmin = min(p.grid_col for p in plots)
            length = max(p.grid_row for p in plots) - rmin + 1
            width = (max(p.grid_col for p in plots) - cmin + 1) * n
            validate_dimensions(length, width)
            vertical, horizontal = normalize_corner(region.block_starts.get(block_name, region.machine_start))
            by_cell = {}
            for plot in plots:
                point = from_wkt(plot.geometry).centroid
                by_cell[plot.grid_row - rmin, plot.grid_col - cmin] = (plot, point.x, point.y)

            passes = math.ceil(width / region.port_count)
            for pass_id in range(1, passes + 1):
                columns = pass_virtual_columns(width, horizontal, pass_id, region.port_count)
                forward = (vertical == "top") == ((pass_id - 1) % 2 == 0)
                port_columns = sorted(columns, reverse=forward)
                for within, row in enumerate(row_sequence(length, vertical, pass_id - 1), start=1):
                    for port, col in enumerate(port_columns, start=1):
                        plot_col, k = divmod(col, n)
                        p, x, y = by_cell.get((row, plot_col), (None, None, None))
                        material = p.material if p else None
                        status = "播种" if material else ("缺种/预留" if p else "空口")
                        line = p.row_lines[k] if p else None
                        start, end = (line if forward else line[::-1]) if line else ((None, None), (None, None))
                        yield {"项目ID":project.uid,"布局版本":project.revision,"分区ID":region.uid,"分区":region.name,
                               "作业块":block_name,"小区ID":p.uid if p else "","小区编号":p.number if p else "",
                               "小区内行号":k+1 if p else "","趟数":pass_id,"投种口":port,"本趟序号":within,
                               "机播编号":f"{region.name}/{block_name}/{pass_id}-{port}-{within}",
                               "材料":material["name"] if material else "","材料ID":material.get("material_id","") if material else "",
                               "条目ID":material["entry_uid"] if material else "","状态":status,
                               "起点X_m":start[0],"起点Y_m":start[1],"终点X_m":end[0],"终点Y_m":end[1],
                               "中心X_m":x,"中心Y_m":y}


def generate_plan_from_layout(project: Project) -> list[dict]:
    return list(iter_plan_events(project))
