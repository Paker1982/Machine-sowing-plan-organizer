from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace

from shapely import affinity, from_wkt, prepare
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from ..core import normalize_corner, validate_field_traversal_mode
from .models import Plot, Project, Region, uid


class Cancelled(Exception):
    pass


CONTAINMENT_TOLERANCE_M = 1e-7
MAX_CANDIDATES = 1_000_000


def polygon(points: list) -> str:
    result = Polygon(points)
    validate_polygon(result)
    return result.wkt


def validate_polygon(geometry) -> None:
    if geometry.geom_type != "Polygon" or geometry.is_empty or not geometry.is_valid or geometry.area <= 0:
        raise ValueError("边界必须是有面积、无自交的多边形。")
    if not all(math.isfinite(v) for v in geometry.bounds):
        raise ValueError("边界坐标必须为有限数值。")


def validate_regions(project: Project) -> None:
    if not project.boundary:
        raise ValueError("请先绘制田块边界。")
    field = from_wkt(project.boundary)
    validate_polygon(field)
    # Numerical tolerance only, at metric scale. Do not snap or alter saved geometry.
    containing_field = field.buffer(CONTAINMENT_TOLERANCE_M) if project.scale_ready else field
    previous = []
    names, identities = set(), set()
    for region in project.regions:
        if not region.name.strip() or region.name in names or not region.uid or region.uid in identities:
            raise ValueError("分区名称或 ID 为空或重复，请核对工程。")
        names.add(region.name)
        identities.add(region.uid)
        shape = from_wkt(region.boundary)
        validate_polygon(shape)
        if not containing_field.covers(shape):
            raise ValueError(f"分区 {region.name} 超出田块边界。")
        for name, other in previous:
            if shape.intersection(other).area > 1e-8:
                raise ValueError(f"分区 {region.name} 与 {name} 重叠。")
        previous.append((region.name, shape))
    for excluded in project.exclusions:
        shape = from_wkt(excluded["geometry"])
        validate_polygon(shape)
        if not containing_field.covers(shape):
            raise ValueError("禁种区/道路/地头必须位于田块内部。")


def usable_area(project: Project, region: Region):
    shape = from_wkt(region.boundary).buffer(-region.parameters.margin, join_style=2)
    if project.exclusions:
        shape = shape.difference(unary_union([from_wkt(e["geometry"]) for e in project.exclusions]))
    return shape


def block_label(region: Region, plot: Plot) -> str:
    """A lateral aisle splits each column into an independent machine operation."""
    if region.parameters.side_gap:
        return f"{plot.block}.列{plot.grid_col + 1}"
    return str(plot.block)


def generate_layout(
    project: Project, region_uid: str, cancelled: Callable[[], bool] = lambda: False
) -> tuple[Region, dict]:
    if cancelled():
        raise Cancelled("排布已取消，原布局保持不变。")
    if not project.scale_ready:
        raise ValueError("底图尚未标定尺度，不能计算米制小区。")
    validate_regions(project)
    region = next(r for r in project.regions if r.uid == region_uid)
    if region.locked:
        raise ValueError("请先解锁当前分区。")
    region.parameters.validate()
    new = replace(region, parameters=replace(region.parameters), plots=[], block_starts={}, stale=False)
    params = new.parameters
    usable = usable_area(project, region)
    if usable.is_empty:
        return _layout_result(region, new)
    local = affinity.rotate(usable, -params.angle, origin=(0, 0))
    # Anchor to the unbuffered boundary, making margin changes predictable.
    boundary = from_wkt(new.boundary)
    bounds = affinity.rotate(boundary, -params.angle, origin=(0, 0)).bounds
    x0 = bounds[0] + params.margin + params.offset_x
    y0 = bounds[1] + params.margin + params.offset_y
    dx, dy = params.row_length + params.end_gap, params.plot_width + params.side_gap
    xmin, ymin, xmax, ymax = local.bounds
    i0, i1 = math.floor((xmin - x0) / dx), math.ceil((xmax - x0) / dx)
    j0, j1 = math.floor((ymin - y0) / dy), math.ceil((ymax - y0) / dy)
    if (i1 - i0 + 1) * (j1 - j0 + 1) > MAX_CANDIDATES:
        raise ValueError("候选位置超过 100 万，请检查尺度和尺寸或缩小分区。")
    previous_by_wkt = {p.geometry: p for p in region.plots}
    previous_by_cell = {(p.grid_row, p.grid_col): p for p in region.plots}
    if len(previous_by_wkt) != len(region.plots) or len(previous_by_cell) != len(region.plots):
        raise ValueError("已有小区位置重复，不能确定原材料归属，请先核对工程。")
    previous_by_key = None
    # A fixed 1 nm buffer can collapse to EMPTY at projected coordinates with
    # a zone prefix. Allow a few representable steps, never more than 0.1 µm.
    extent = max(abs(v) for v in (*boundary.bounds, *bounds))
    tolerance = min(CONTAINMENT_TOLERANCE_M, max(1e-9, 4 * math.ulp(extent)))
    tolerant_local = local.buffer(tolerance)
    if tolerant_local.is_empty:
        raise ValueError("坐标精度不足以排布小区，请检查工程坐标和尺度。")
    prepare(tolerant_local)
    cells = defaultdict(dict)
    theta = math.radians(params.angle)
    cosine, sine = math.cos(theta), math.sin(theta)
    # Reprojecting a stored field on another platform can shift survey-scale
    # coordinates by a few floating-point units, even for identical inputs.
    survey_extent = max(abs(v) for v in boundary.bounds)
    roundoff = min(1e-8, max(1e-12, 4 * math.ulp(survey_extent)))

    def rotate(x, y):
        return [x * cosine - y * sine, x * sine + y * cosine]

    for i in range(i0, i1 + 1):
        if cancelled():
            raise Cancelled("排布已取消，原布局保持不变。")
        for j in range(j0, j1 + 1):
            if j % 256 == 0 and cancelled():
                raise Cancelled("排布已取消，原布局保持不变。")
            x, y = x0 + i * dx, y0 + j * dy
            rectangle = box(x, y, x + params.row_length, y + params.plot_width)
            if not tolerant_local.covers(rectangle):
                continue
            actual = affinity.rotate(rectangle, params.angle, origin=(0, 0))
            lines = []
            for k in range(int(params.rows_per_plot)):
                row_y = y + (k + 0.5) * params.row_spacing
                lines.append([rotate(x, row_y), rotate(x + params.row_length, row_y)])
            wkt = actual.wkt
            previous = previous_by_wkt.get(wkt)
            if (
                previous is None
                and (same_cell := previous_by_cell.get((i, j))) is not None
                and actual.equals_exact(from_wkt(same_cell.geometry), roundoff, normalize=True)
            ):
                previous = same_cell
                wkt = same_cell.geometry
            if previous is None and previous_by_wkt:
                # Older projects can store the same footprint with a different ring order.
                if previous_by_key is None:
                    previous_by_key = {_key(p.geometry): p for p in region.plots}
                previous = previous_by_key.get(_key(wkt))
            if (
                previous is not None
                and wkt == previous.geometry
                and lines != previous.row_lines
                and _same_rows(lines, previous.row_lines, roundoff)
            ):
                lines = [[list(point) for point in line] for line in previous.row_lines]
            p = Plot(
                previous.uid if previous else uid(),
                new.uid,
                wkt,
                i,
                j,
                lines,
                number=previous.number if previous else 0,
                material=previous.material if previous else None,
            )
            new.plots.append(p)
            cells[i][j] = p
    _assign_blocks(cells)
    return _layout_result(region, new)


def _assign_blocks(cells: dict[int, dict[int, Plot]]) -> None:
    # Consecutive rows with the same contiguous column span form one work block.
    previous_runs = {}
    block = 0
    for i, row in cells.items():
        runs = []
        for j in row:
            if not runs or j != runs[-1][-1] + 1:
                runs.append([j])
            else:
                runs[-1].append(j)
        current = {}
        for run in runs:
            span = (run[0], run[-1])
            if span in previous_runs and previous_runs[span][0] == i - 1:
                block_id = previous_runs[span][1]
            else:
                block += 1
                block_id = block
            current[span] = (i, block_id)
            for j in run:
                row[j].block = block_id
        previous_runs = current


def _layout_result(previous: Region, new: Region) -> tuple[Region, dict]:
    if len({p.uid for p in previous.plots}) != len(previous.plots):
        raise ValueError("已有小区 ID 重复，不能确定原材料归属，请先核对工程。")
    new_ids = {p.uid for p in new.plots}
    if len(new_ids) != len(new.plots):
        raise ValueError("重算产生了重复的小区 ID，请检查坐标精度和小区尺寸。")
    removed = [p for p in previous.plots if p.uid not in new_ids]
    retained = len(previous.plots) - len(removed)
    # Keep overrides only for the same physical partition. Shifting the grid
    # offset by a whole pitch can rename columns even when every plot survives.
    if previous.block_starts and len(previous.plots) == len(new.plots):
        pairs = zip(previous.plots, new.plots, strict=True)
        if all((old.uid, old.block) == (plot.uid, plot.block) for old, plot in pairs):
            for old, plot in zip(previous.plots, new.plots, strict=True):
                key = block_label(previous, old)
                if key in previous.block_starts:
                    new.block_starts[block_label(new, plot)] = previous.block_starts[key]
    return new, {
        "added": len(new.plots) - retained,
        "removed": len(removed),
        "retained": retained,
        "unassigned": [
            dict(p.material, removed_plot_uid=p.uid, removed_plot_number=p.number, reason="布局重算移除")
            for p in removed
            if p.material
        ],
    }


def _key(wkt: str) -> str:
    from shapely import normalize, set_precision

    return normalize(set_precision(from_wkt(wkt), 1e-7)).wkt


def _same_rows(lines: list, saved: list, tolerance: float) -> bool:
    try:
        return len(lines) == len(saved) and all(
            len(a) == len(b)
            and all(math.dist(start, end) <= tolerance for start, end in zip(a, b, strict=True))
            for a, b in zip(lines, saved, strict=True)
        )
    except (TypeError, ValueError, OverflowError):
        # The footprint is intact. Recalculate damaged row endpoints instead
        # of copying the invalid coordinates into a fresh layout.
        return False


def record_layout_change(project: Project, region_uid: str, *, added: int, removed: int) -> None:
    """Record the old numbering limit before replacing or deleting a region."""
    if not removed:
        return
    region = next(r for r in project.regions if r.uid == region_uid)
    highest = max((p.number for p in region.plots), default=0)
    if highest:
        project.history.append(
            {
                "event": "layout_change",
                "region_uid": region_uid,
                "added": added,
                "removed": removed,
                "previous_max_plot_number": highest,
            }
        )


def highest_plot_number(project: Project) -> int:
    # A retired number must not silently bind an old material list to a new plot.
    current = max((p.number for r in project.regions for p in r.plots), default=0)
    previous = max(
        (
            event.get("previous_max_plot_number", 0)
            for event in project.history
            if event.get("event") == "layout_change"
        ),
        default=0,
    )
    return max(current, previous)


def preserve_plot_numbers(current: Project, restored: Project) -> None:
    """Undo restores data, but must not reissue a number on the next edit."""
    highest = highest_plot_number(current)
    if highest > highest_plot_number(restored):
        restored.history.append(
            {
                "event": "layout_change",
                "previous_max_plot_number": highest,
                "reason": "撤销或重做保留原编号上限",
            }
        )


def _number_new_plots(region: Region, number: int) -> None:
    vertical, horizontal = normalize_corner(region.field_start)
    mode = validate_field_traversal_mode(region.field_mode)
    by_row = defaultdict(list)
    for plot in region.plots:
        by_row[plot.grid_row].append(plot)
    for index, row in enumerate(sorted(by_row, reverse=vertical == "bottom")):
        reverse = horizontal == "right"
        if mode == "serpentine" and index % 2:
            reverse = not reverse
        for p in sorted(by_row[row], key=lambda p: p.grid_col, reverse=reverse):
            if not p.number:
                p.number = number
                number += 1


def apply_layout(project: Project, region: Region, changes: dict) -> None:
    index = next(i for i, r in enumerate(project.regions) if r.uid == region.uid)
    _number_new_plots(region, highest_plot_number(project) + 1)
    project.begin_edit()
    record_layout_change(project, region.uid, added=changes["added"], removed=changes["removed"])
    project.regions[index] = region
    project.unassigned.extend(changes["unassigned"])


def statistics(project: Project) -> dict:
    rows = []
    for r in project.regions:
        area = usable_area(project, r).area
        planted = sum(from_wkt(p.geometry).area for p in r.plots)
        rows.append(
            {
                "分区": r.name,
                "小区数": len(r.plots),
                "种植行数": sum(len(p.row_lines) for p in r.plots),
                "占地面积_m2": planted,
                "可用面积_m2": area,
                "未利用面积_m2": max(0, area - planted),
                "待重算": r.stale,
            }
        )
    return {
        "regions": rows,
        "plots": sum(r["小区数"] for r in rows),
        "rows": sum(r["种植行数"] for r in rows),
    }
