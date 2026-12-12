from dataclasses import replace

import pytest
from shapely.geometry import box

from machine_sow.planning import layout_options
from machine_sow.planning.geometry import Cancelled, apply_layout, generate_layout
from machine_sow.planning.layout_options import (
    LayoutOption,
    apply_comparison,
    candidate_parameters,
    compare_layouts,
)
from machine_sow.planning.models import LayoutParameters, Project, Region
from machine_sow.planning.sowing import generate_plan_from_layout


def _project(*, ports=4, rows=2, gap=0):
    boundary = box(0, 0, 20, 5).wkt
    region = Region(
        "A",
        boundary,
        parameters=LayoutParameters(5, 0.5, rows, side_gap=gap),
        machine_spacing=0.5,
        port_count=ports,
    )
    p = Project(boundary=boundary, regions=[region])
    apply_layout(p, *generate_layout(p, region.uid))
    return p


def test_candidates_sweep_both_axes_and_keep_full_original_precision():
    params = LayoutParameters(5, 0.5, 3, end_gap=1, side_gap=0.3, angle=358.123456, offset_x=9999.5)
    trials = list(candidate_parameters(params))
    assert len(trials) == 24
    assert trials[0] == params
    assert {t.offset_x for t in trials} == {9999.5, 9996.5}
    assert {t.offset_y for t in trials} == {0, 0.9}
    assert len({t.angle for t in trials}) == 6
    assert all(-360 <= t.angle <= 360 and t.rows_per_plot == 3 for t in trials)


def test_comparison_uses_true_loading_slots_and_preserves_inputs():
    project = _project()
    region = project.regions[0]
    for plot in region.plots:
        plot.material = {"name": "材料", "entry_uid": plot.uid}
    project.published = True
    before = project.to_dict()
    comparison = compare_layouts(project, region.uid)
    assert project.to_dict() == before
    best, original = comparison.options[:2]
    assert (best.plots, best.rows, best.empty_ports, best.blocks, best.transfers) == (20, 40, 0, 1, 0)
    assert best.region.parameters.angle == 90 and best.moved_materials == 20
    assert original.baseline and original.empty_ports == 8 and original.kept_materials == 20
    assert comparison.tested == 24 and len(comparison.options) < 24
    assert all(item.plots > 0 for item in comparison.options)
    apply_comparison(project, comparison, best)
    assert not project.published and project.revision == 2
    assert project.regions[0].parameters.angle == 90
    assert {p.number for p in project.all_plots()} == set(range(21, 41))
    assert len(project.unassigned) == 20
    summary = project.history[-1]
    assert summary["event"] == "layout_comparison"
    assert summary["plots"] == 20 and summary["rows"] == 40 and summary["moved_materials"] == 20
    assert summary["estimated_transfers"] == 0 and "作业块数减一" in summary["transfer_basis"]
    assert summary["baseline"]["angle"] == 0 and summary["selected"]["angle"] == 90


@pytest.mark.parametrize(("ports", "rows", "gap"), [(2, 3, 0), (4, 1, 0.5), (4, 2, 0)])
def test_every_trial_agrees_with_export_for_irregular_blocks(ports, rows, gap):
    project = _project(ports=ports, rows=rows, gap=gap)
    project.exclusions = [{"kind": "道路", "geometry": box(7, 1.5, 8, 4).wkt}]
    project.regions[0].machine_start = "右下"
    results = compare_layouts(project, project.regions[0].uid)
    assert any(option.transfers for option in results.options)
    assert list(results.options) == sorted(results.options, key=LayoutOption.rank)
    for option in results.options:
        draft = project.clone()
        apply_comparison(draft, results, option)
        events = generate_plan_from_layout(draft)
        assert option.empty_ports == sum(event["状态"] == "空口" for event in events)
        assert option.rows == sum(event["状态"] == "缺种/预留" for event in events)
        assert option.blocks == len({event["作业块"] for event in events})
        assert option.transfers == option.blocks - 1
        assert not any(event["状态"] == "播种" for event in events)


def test_block_offsets_and_other_stale_regions_do_not_change_on_trial():
    project = _project(ports=2)
    project.boundary = box(0, 0, 40, 5).wkt
    region = project.regions[0]
    region.block_starts["1"] = "右下"
    other = Region("B", box(20, 0, 40, 5).wkt, locked=True)
    project.regions.append(other)
    project.import_state = "failed"
    project.import_errors = ["待核对"]
    comparison = compare_layouts(project, region.uid)
    assert comparison.options[0].baseline
    apply_comparison(project, comparison, comparison.options[0])
    assert project.regions[0].block_starts == {"1": "右下"}
    assert project.regions[1] is other
    with pytest.raises(ValueError, match="待核对"):
        generate_plan_from_layout(project)


def test_comparison_cancellation_and_bounds(monkeypatch):
    project = _project()
    region = project.regions[0]
    before = project.to_dict()
    checks = iter([False] * 12)
    with pytest.raises(Cancelled):
        compare_layouts(project, region.uid, lambda: next(checks, True))
    assert project.to_dict() == before
    monkeypatch.setattr(layout_options, "MAX_ROWS_AND_REMOVALS", 60 * 4)
    reduced = compare_layouts(project, region.uid)
    assert reduced.tested == 4 and reduced.requested == 24
    monkeypatch.setattr(layout_options, "MAX_GRID_POSITIONS", 1)
    with pytest.raises(ValueError, match="上限"):
        compare_layouts(project, region.uid)
    assert project.to_dict() == before


def test_empty_unscaled_mismatched_and_locked_inputs_refuse_application():
    project = _project()
    region = project.regions[0]
    result = compare_layouts(project, region.uid)
    region.locked = True
    with pytest.raises(ValueError, match="锁定"):
        compare_layouts(project, region.uid)
    with pytest.raises(ValueError, match="锁定"):
        apply_comparison(project, result, result.options[0])
    region.locked = False
    with pytest.raises(ValueError, match="本次比较"):
        apply_comparison(project, result, replace(result.options[0]))
    project.scale_ready = False
    with pytest.raises(ValueError, match="标定"):
        compare_layouts(project, region.uid)
    project.scale_ready = True
    region.machine_spacing = 0.8
    with pytest.raises(ValueError, match="行距"):
        compare_layouts(project, region.uid)
    region.machine_spacing = 0.5
    project.exclusions = [{"kind": "道路", "geometry": project.boundary}]
    with pytest.raises(ValueError, match="放不下完整小区"):
        compare_layouts(project, region.uid)
    assert len(region.plots) == 20 and not project.history
