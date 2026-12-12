from collections import Counter

import pytest
from shapely import affinity, from_wkt
from shapely.geometry import Polygon, box

from machine_sow.core import generate_machine_numbers
from machine_sow.planning.geometry import (
    apply_layout,
    block_label,
    generate_layout,
    record_layout_change,
)
from machine_sow.planning.models import LayoutParameters, Project, Region
from machine_sow.planning.sowing import generate_plan_from_layout, iter_plan_events


def _project(boundary=None, **options):
    boundary = box(0, 0, 20, 10) if boundary is None else boundary
    params = LayoutParameters(row_length=5, row_spacing=0.5, **options)
    region = Region("A", boundary.wkt, parameters=params, machine_spacing=0.5)
    project = Project(boundary=region.boundary, regions=[region])
    apply_layout(project, *generate_layout(project, region.uid))
    return project


@pytest.mark.parametrize("angle", [15, 27, 45, 60, 345])
def test_large_projected_coordinates_keep_complete_border_plots(angle):
    def survey(shape):
        return affinity.translate(affinity.rotate(shape, angle, origin=(0, 0)), 39_600_000, 4_000_000)

    project = _project(survey(box(0, 0, 20, 10)), angle=angle)
    region = project.regions[0]
    assert len(region.plots) == 40
    assert generate_layout(project, region.uid)[0] == region
    # A genuine 1 µm shortfall still excludes the final row of plots.
    shorter = _project(survey(box(0, 0, 20 - 1e-6, 10)), angle=angle)
    assert len(shorter.regions[0].plots) == 30


def test_empty_layout_moves_materials_with_provenance_and_retires_numbers():
    project = _project()
    region = project.regions[0]
    region.block_starts = {"1": "右下"}
    sample = region.plots[0]
    sample.material = {"name": "0001", "entry_uid": "entry"}
    project.exclusions = [{"geometry": project.boundary, "kind": "禁种区"}]
    new, changes = generate_layout(project, region.uid)
    assert not new.plots and not new.block_starts
    assert changes["unassigned"] == [
        {
            **sample.material,
            "removed_plot_uid": sample.uid,
            "removed_plot_number": sample.number,
            "reason": "布局重算移除",
        }
    ]
    apply_layout(project, new, changes)
    restored = Project.from_dict(project.to_dict())
    restored.exclusions.clear()
    apply_layout(restored, *generate_layout(restored, new.uid))
    assert {p.number for p in restored.all_plots()} == set(range(41, 81))
    assert restored.unassigned == changes["unassigned"]
    assert all(p.material is None for p in restored.all_plots())


def test_replacement_does_not_reuse_numbers_from_the_old_material_list():
    project = _project()
    assert project.history == []
    region = project.regions[0]
    region.parameters.row_length = 6
    apply_layout(project, *generate_layout(project, region.uid))
    assert {p.number for p in project.all_plots()} == set(range(41, 71))
    apply_layout(project, *generate_layout(project, region.uid))
    assert len(project.history) == 1
    assert project.history[0]["previous_max_plot_number"] == 40


def test_numbering_survives_region_deletion():
    project = _project()
    old = project.regions[0]
    record_layout_change(project, old.uid, added=0, removed=len(old.plots))
    project.regions.clear()
    new = Region("B", old.boundary, parameters=old.parameters, machine_spacing=0.5)
    project.regions.append(new)
    apply_layout(project, *generate_layout(project, new.uid))
    assert min(p.number for p in project.all_plots()) == 41


def test_duplicate_region_names_would_duplicate_machine_numbers():
    project = _project()
    project.boundary = box(0, 0, 40, 10).wkt
    project.regions.append(Region("A", box(20, 0, 40, 10).wkt))
    with pytest.raises(ValueError, match="分区名称"):
        generate_layout(project, project.regions[-1].uid)


def test_recalculation_repairs_damaged_row_endpoints_without_losing_materials():
    project = _project()
    region = project.regions[0]
    sample = region.plots[0]
    sample.material = {"name": "0001", "entry_uid": "entry"}
    sample.row_lines[0][0] = [1]
    with pytest.raises(ValueError, match="坐标"):
        generate_plan_from_layout(project)
    apply_layout(project, *generate_layout(project, region.uid))
    assigned = [event for event in iter_plan_events(project) if event["条目ID"] == "entry"]
    assert len(assigned) == 2
    assert {event["小区ID"] for event in assigned} == {sample.uid}


def test_invalid_numbering_never_publishes_partial_layout_or_thaws_a_revision():
    project = _project()
    project.published = True
    original = project.to_dict()
    new, changes = generate_layout(project, project.regions[0].uid)
    new.field_start = "未知"
    with pytest.raises(ValueError, match="起点"):
        apply_layout(project, new, changes)
    assert project.to_dict() == original


def test_aisle_start_follows_physical_column_when_grid_indices_shift():
    project = _project(side_gap=0.5)
    region = project.regions[0]
    region.block_starts = {"1.列2": "右下"}

    def directions():
        return {
            (e["小区ID"], e["小区内行号"]): (e["起点X_m"], e["终点X_m"], e["投种口"])
            for e in iter_plan_events(project)
            if e["小区ID"]
        }

    before = directions()
    region.parameters.offset_y = 1.5
    new, changes = generate_layout(project, region.uid)
    assert changes["removed"] == changes["added"] == 0
    assert new.block_starts == {"1.列1": "右下"}
    apply_layout(project, new, changes)
    assert directions() == before


@pytest.mark.parametrize("ports", [2, 4])
@pytest.mark.parametrize("corner", ["左上", "右上", "左下", "右下"])
def test_notched_field_with_road_keeps_one_event_per_row_and_stable_order(ports, corner):
    field = Polygon([(0, 0), (30, 0), (30, 24), (15, 24), (15, 15), (0, 15)])
    project = _project(field, rows_per_plot=3, side_gap=0.5)
    road = box(5, 3, 10, 8)
    project.exclusions = [{"kind": "道路", "geometry": road.wkt}]
    region, changes = generate_layout(project, project.regions[0].uid)
    apply_layout(project, region, changes)
    region.port_count = ports
    region.machine_start = corner
    for plot in region.plots:
        assert from_wkt(plot.geometry).intersection(road).area == 0
        plot.material = {"entry_uid": plot.uid, "name": str(plot.number)}
    expected = Counter((p.uid, k) for p in region.plots for k in (1, 2, 3))
    events = generate_plan_from_layout(project)
    labels = list(dict.fromkeys(e["作业块"] for e in events))
    assert any(".列10" in label for label in labels)
    assert labels == sorted({block_label(region, plot) for plot in region.plots})
    assert len({e["机播编号"] for e in events}) == len(events)
    assert Counter((e["小区ID"], e["小区内行号"]) for e in events if e["状态"] == "播种") == expected
    assert all(e["条目ID"] == e["小区ID"] for e in events)


@pytest.mark.parametrize(
    ("problem", "error"),
    [
        ("uid", "小区 ID"),
        ("number", "小区编号"),
        ("cell", "网格位置"),
        ("extra_row", "种植行"),
        ("missing_row", "种植行"),
        ("invalid_point", "坐标"),
    ],
)
def test_inconsistent_layout_is_rejected_before_first_loading_record(problem, error):
    project = _project()
    plots = project.regions[0].plots
    first, last = plots[0], plots[-1]
    if problem == "cell":
        last.grid_row, last.grid_col = first.grid_row, first.grid_col
    elif problem == "extra_row":
        last.row_lines.append(last.row_lines[0])
    elif problem == "missing_row":
        last.row_lines.pop()
    elif problem == "invalid_point":
        last.row_lines[0][0][0] = float("nan")
    else:
        setattr(last, problem, getattr(first, problem))
    with pytest.raises(ValueError, match=error):
        next(iter_plan_events(project))


@pytest.mark.parametrize("ports", [2, 4])
@pytest.mark.parametrize("corner", ["左上", "右上", "左下", "右下"])
@pytest.mark.parametrize(("length", "width", "rows_per_plot"), [(1, 1, 1), (3, 5, 1), (4, 9, 3)])
def test_desktop_rows_follow_rectangular_machine_numbers(length, width, rows_per_plot, corner, ports):
    project = _project(box(0, 0, length * 5, width * 0.5), rows_per_plot=rows_per_plot)
    region = project.regions[0]
    region.port_count = ports
    region.machine_start = corner
    plots = {plot.uid: plot for plot in region.plots}
    matrix = generate_machine_numbers(length, width, corner, ports)
    events = generate_plan_from_layout(project)
    assert len(events) == length * ((width + ports - 1) // ports) * ports
    assert sum(e["状态"] == "空口" for e in events) == length * (-width % ports)
    for event in events:
        if event["状态"] == "空口":
            continue
        plot = plots[event["小区ID"]]
        col = plot.grid_col * rows_per_plot + event["小区内行号"] - 1
        assert event["机播编号"] == "A/1/" + matrix[plot.grid_row][col]
