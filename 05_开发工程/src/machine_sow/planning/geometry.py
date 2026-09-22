from __future__ import annotations

from dataclasses import asdict
import math
from typing import Callable

from shapely import affinity, from_wkt
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from .models import Plot, Project, Region, uid


class Cancelled(Exception):
    pass


CONTAINMENT_TOLERANCE_M = 1e-7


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
    for i, region in enumerate(project.regions):
        shape = from_wkt(region.boundary)
        validate_polygon(shape)
        if not containing_field.covers(shape):
            raise ValueError(f"分区 {region.name} 超出田块边界。")
        for other in project.regions[:i]:
            if shape.intersection(from_wkt(other.boundary)).area > 1e-8:
                raise ValueError(f"分区 {region.name} 与 {other.name} 重叠。")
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


def generate_layout(project: Project, region_uid: str, cancelled: Callable[[], bool] = lambda: False) -> tuple[Region, dict]:
    if not project.scale_ready:
        raise ValueError("底图尚未标定尺度，不能计算米制小区。")
    validate_regions(project)
    region = next(r for r in project.regions if r.uid == region_uid)
    if region.locked:
        raise ValueError("请先解锁当前分区。")
    region.parameters.validate()
    result = project.clone()
    new = next(r for r in result.regions if r.uid == region_uid)
    params = new.parameters
    usable = usable_area(project, region)
    if usable.is_empty:
        new.plots = []
        new.stale = False
        return new, {"added": 0, "removed": len(region.plots), "retained": 0, "unassigned": [p.material for p in region.plots if p.material]}
    local = affinity.rotate(usable, -params.angle, origin=(0, 0))
    # Anchor to the unbuffered boundary, making margin changes predictable.
    bounds = affinity.rotate(from_wkt(new.boundary), -params.angle, origin=(0, 0)).bounds
    x0 = bounds[0] + params.margin + params.offset_x
    y0 = bounds[1] + params.margin + params.offset_y
    dx, dy = params.row_length + params.end_gap, params.plot_width + params.side_gap
    xmin, ymin, xmax, ymax = local.bounds
    i0, i1 = math.floor((xmin-x0)/dx), math.ceil((xmax-x0)/dx)
    j0, j1 = math.floor((ymin-y0)/dy), math.ceil((ymax-y0)/dy)
    if (i1-i0+1)*(j1-j0+1) > 1_000_000:
        raise ValueError("候选位置超过 100 万，请检查尺度和尺寸或缩小分区。")
    old = {_key(p.geometry): p for p in region.plots}
    old_ids = {p.uid for p in region.plots}
    tolerant_local = local.buffer(1e-9)
    cells = {}
    new.plots = []
    theta = math.radians(params.angle)
    def rotate(x, y):
        return [x*math.cos(theta)-y*math.sin(theta), x*math.sin(theta)+y*math.cos(theta)]
    for i in range(i0, i1+1):
        if cancelled():
            raise Cancelled("排布已取消，原布局保持不变。")
        for j in range(j0, j1+1):
            if j % 256 == 0 and cancelled():
                raise Cancelled("排布已取消，原布局保持不变。")
            x, y = x0+i*dx, y0+j*dy
            rectangle = box(x, y, x+params.row_length, y+params.plot_width)
            if not tolerant_local.covers(rectangle):
                continue
            actual = affinity.rotate(rectangle, params.angle, origin=(0, 0))
            lines = [[rotate(x, y+(k+.5)*params.row_spacing), rotate(x+params.row_length, y+(k+.5)*params.row_spacing)] for k in range(params.rows_per_plot)]
            previous = old.get(_key(actual.wkt))
            p = Plot(previous.uid if previous else uid(), new.uid, actual.wkt, i, j, lines,
                     number=previous.number if previous else 0, material=previous.material if previous else None)
            new.plots.append(p)
            cells[(i,j)] = p
    # Consecutive rows with the same contiguous column span form one work block.
    previous_runs = {}
    block = 0
    for i in sorted({ij[0] for ij in cells}):
        cols = sorted(j for ii,j in cells if ii == i)
        runs = []
        for j in cols:
            if not runs or j != runs[-1][-1]+1:
                runs.append([j])
            else:
                runs[-1].append(j)
        current = {}
        for run in runs:
            span = (run[0], run[-1])
            if span in previous_runs and previous_runs[span][0] == i-1:
                block_id = previous_runs[span][1]
            else:
                block += 1
                block_id = block
            current[span] = (i, block_id)
            for j in run:
                cells[i,j].block = block_id
        previous_runs = current
    retained = {p.uid for p in new.plots}
    removed = [p for p in region.plots if p.uid not in retained]
    new.stale = False
    # A changed block partition must not reuse a start setting for another physical block.
    if [(p.uid,p.block) for p in new.plots] != [(p.uid,p.block) for p in region.plots]:
        new.block_starts = {}
    return new, {"added": sum(p.uid not in old_ids for p in new.plots),
                 "removed": len(removed), "retained": len(new.plots)-sum(p.uid not in old_ids for p in new.plots),
                 "unassigned": [dict(p.material, removed_plot_uid=p.uid, reason="布局重算移除") for p in removed if p.material]}


def _key(wkt: str) -> str:
    from shapely import normalize, set_precision
    return normalize(set_precision(from_wkt(wkt), 1e-7)).wkt


def apply_layout(project: Project, region: Region, changes: dict) -> None:
    project.begin_edit()
    index = next(i for i,r in enumerate(project.regions) if r.uid == region.uid)
    project.regions[index] = region
    project.unassigned.extend(changes["unassigned"])
    used = {p.number for p in project.all_plots() if p.number}
    number = max(used, default=0)+1
    from ..core import normalize_corner
    vertical, horizontal = normalize_corner(region.field_start)
    rows = sorted({p.grid_row for p in region.plots}, reverse=vertical == "bottom")
    for index, row in enumerate(rows):
        reverse = horizontal == "right"
        if region.field_mode == "serpentine" and index % 2:
            reverse = not reverse
        for p in sorted((p for p in region.plots if p.grid_row == row), key=lambda p:p.grid_col, reverse=reverse):
            if not p.number:
                p.number = number
                number += 1


def statistics(project: Project) -> dict:
    rows = []
    for r in project.regions:
        area = usable_area(project,r).area
        planted = sum(from_wkt(p.geometry).area for p in r.plots)
        rows.append({"分区":r.name,"小区数":len(r.plots),"种植行数":sum(len(p.row_lines) for p in r.plots),
                     "占地面积_m2":planted,"可用面积_m2":area,"未利用面积_m2":max(0,area-planted),"待重算":r.stale})
    return {"regions":rows,"plots":sum(r["小区数"] for r in rows),"rows":sum(r["种植行数"] for r in rows)}
