"""Bounded layout comparisons using the same geometry and loading logic as export."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, replace

from shapely import affinity, from_wkt

from .geometry import Cancelled, apply_layout, generate_layout, validate_regions
from .models import LayoutParameters, Project, Region
from .sowing import iter_plan_events
from .trial_design import iter_trial_records

TRANSFER_BASIS = (
    "每个作业块连续完成一次，分区内预计转场次数为作业块数减一。不含块内折返、跨区转场和实际行驶距离。"
)
MAX_CANDIDATES = 24
# The preview retains the exact layouts chosen by the planner. Bound both the
# grid search and retained rows, including assignments dropped from old plots.
MAX_GRID_POSITIONS = 240_000
MAX_ROWS_AND_REMOVALS = 240_000


@dataclass(frozen=True)
class LayoutOption:
    region: Region
    changes: dict
    blocks: int
    empty_ports: int
    kept_materials: int
    baseline: bool
    removed_reservations: int = 0

    @property
    def plots(self) -> int:
        return len(self.region.plots)

    @property
    def rows(self) -> int:
        return self.plots * int(self.region.parameters.rows_per_plot)

    @property
    def transfers(self) -> int:
        return max(0, self.blocks - 1)

    @property
    def moved_materials(self) -> int:
        return len(self.changes["unassigned"])

    def rank(self) -> tuple:
        return -self.plots, self.empty_ports, self.transfers, self.moved_materials, not self.baseline


@dataclass(frozen=True)
class LayoutComparison:
    baseline: LayoutParameters
    options: tuple[LayoutOption, ...]
    tested: int
    requested: int
    has_trial: bool
    reserved_ids: frozenset[str]


def _half_step(offset: float, pitch: float) -> float | None:
    # Prefer a positive displacement. Its negative counterpart gives the same
    # grid when a positive step would exceed the desktop input range.
    for shifted in (offset + pitch / 2, offset - pitch / 2):
        if -10_000 <= shifted <= 10_000:
            return shifted
    return None


def candidate_parameters(params: LayoutParameters) -> Iterator[LayoutParameters]:
    """Start with one trial per variable so a reduced budget still tests both axes."""
    params.validate()
    x = _half_step(params.offset_x, params.row_length + params.end_gap)
    y = _half_step(params.offset_y, params.plot_width + params.side_gap)
    offsets = [(params.offset_x, params.offset_y), (x, params.offset_y), (params.offset_x, y), (x, y)]
    # Prioritize the existing settings and a perpendicular orientation.
    angles = [params.angle + delta for delta in (0, 90, -5, 5, -15, 15)]
    first = [(0, 0), (1, 0), (0, 1), (0, 2), (0, 3)]
    order = first + [(i, j) for j in range(4) for i in range(6) if (i, j) not in first]
    seen = set()
    for i, j in order:
        angle = angles[i]
        if angle < -360 or angle > 360:
            angle = (angle + 180) % 360 - 180
        dx, dy = offsets[j]
        key = (angle, dx, dy)
        if dx is not None and dy is not None and key not in seen:
            seen.add(key)
            yield replace(params, angle=angle, offset_x=dx, offset_y=dy)


def _bounded_trials(region: Region, trials: list[LayoutParameters]) -> list[LayoutParameters]:
    boundary = from_wkt(region.boundary)
    params = region.parameters
    # Complete rectangles have disjoint interiors. Field area gives a tighter
    # memory bound than the rotated bounding box for long narrow regions.
    rows = math.ceil(boundary.area / (params.row_length * params.row_spacing))
    memory_units = max(1, rows + len(region.plots))
    grid_left = MAX_GRID_POSITIONS
    selected = []
    for trial in trials:
        if (len(selected) + 1) * memory_units > MAX_ROWS_AND_REMOVALS:
            break
        left, bottom, right, top = affinity.rotate(boundary, -trial.angle, origin=(0, 0)).bounds
        nx = math.ceil((right - left) / (trial.row_length + trial.end_gap)) + 3
        ny = math.ceil((top - bottom) / (trial.plot_width + trial.side_gap)) + 3
        if nx * ny > grid_left:
            if not selected:
                break
            continue
        grid_left -= nx * ny
        selected.append(trial)
    if len(selected) < 2:
        raise ValueError("当前分区超出批量比较上限。请检查尺度与行距，或缩小分区后再比较。")
    return selected


def _check_cancelled(cancelled: Callable[[], bool]) -> None:
    if cancelled():
        raise Cancelled("已取消比较，原布局保持不变。")


def compare_layouts(
    project: Project, region_uid: str, cancelled: Callable[[], bool] = lambda: False
) -> LayoutComparison:
    """Evaluate only the selected region. No trial writes to the input project."""
    _check_cancelled(cancelled)
    if not project.scale_ready:
        raise ValueError("请先完成尺度标定，再比较排布。")
    validate_regions(project)
    region = next((r for r in project.regions if r.uid == region_uid), None)
    if region is None:
        raise ValueError("请先选择要比较的分区。")
    if region.locked:
        raise ValueError("当前分区已锁定，请先解锁。")
    params = region.parameters
    trials = list(candidate_parameters(params))[:MAX_CANDIDATES]
    if region.port_count not in (2, 4):
        raise ValueError("仅支持双口和四口。")
    if not math.isclose(region.machine_spacing, params.row_spacing, abs_tol=1e-6):
        raise ValueError("机具实际行距必须与种植行距一致，才能比较空口数。")
    selected = _bounded_trials(region, trials)
    trial_records = list(iter_trial_records(replace(project, regions=[region])))
    reserved_ids = frozenset(entry["plot"].uid for entry in trial_records if not entry["plot"].material)
    options = []
    for trial in selected:
        _check_cancelled(cancelled)
        # A private region list, history and unassigned list isolate the writes
        # done by apply_layout. Other regions still reserve their plot numbers.
        working = replace(
            project,
            regions=[replace(r, parameters=trial) if r.uid == region_uid else r for r in project.regions],
            history=project.history.copy(),
            unassigned=[],
        )
        candidate, changes = generate_layout(working, region_uid, cancelled)
        if not candidate.plots:
            continue
        apply_layout(working, candidate, changes)
        # An unrelated stale region or an unresolved import must not affect
        # mechanical slot counts. The real project's export checks remain intact.
        preview = replace(working, regions=[candidate], import_state="not_requested", import_errors=[])
        blocks = set()
        empty_ports = 0
        for index, event in enumerate(iter_plan_events(preview)):
            if index % 256 == 0:
                _check_cancelled(cancelled)
            blocks.add(event["作业块"])
            empty_ports += event["状态"] == "空口"
        kept = sum(bool(plot.material) for plot in candidate.plots)
        removed_reservations = len(reserved_ids.difference(plot.uid for plot in candidate.plots))
        options.append(
            LayoutOption(
                candidate, changes, len(blocks), empty_ports, kept, trial == params, removed_reservations
            )
        )
    _check_cancelled(cancelled)
    if not options:
        raise ValueError("试算方案均放不下完整小区，请检查行长、退让和预留区。原布局未改变。")
    return LayoutComparison(
        replace(params),
        tuple(sorted(options, key=LayoutOption.rank)),
        len(selected),
        len(trials),
        bool(trial_records),
        reserved_ids,
    )


def apply_comparison(project: Project, comparison: LayoutComparison, option: LayoutOption) -> None:
    """Apply an evaluated option to the matching snapshot after user confirmation."""
    if not any(item is option for item in comparison.options) or not option.plots:
        raise ValueError("请选择本次比较中包含完整小区的方案。")
    target = next((r for r in project.regions if r.uid == option.region.uid), None)
    if target is None or target.locked:
        raise ValueError("分区已锁定或不存在，请重新选择。")
    apply_layout(project, option.region, option.changes)
    project.history.append(
        {
            "event": "layout_comparison",
            "region_uid": target.uid,
            "revision": project.revision,
            "tested": comparison.tested,
            "available": len(comparison.options),
            "baseline": asdict(comparison.baseline),
            "selected": asdict(option.region.parameters),
            "port_count": option.region.port_count,
            "plots": option.plots,
            "rows": option.rows,
            "blocks": option.blocks,
            "empty_ports": option.empty_ports,
            "estimated_transfers": option.transfers,
            "transfer_basis": TRANSFER_BASIS,
            "retained_materials": option.kept_materials,
            "moved_materials": option.moved_materials,
            "removed_reservations": option.removed_reservations,
        }
    )
