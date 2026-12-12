"""End-to-end acceptance for the distributed two-location tutorial and its workbook."""

from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest
from openpyxl import load_workbook
from shapely.geometry import box

from machine_sow.planning import layout_dialog, trial_dialog
from machine_sow.planning.app import MainWindow
from machine_sow.planning.export import export_workbook
from machine_sow.planning.geometry import apply_layout, generate_layout
from machine_sow.planning.layout_options import apply_comparison, compare_layouts
from machine_sow.planning.materials import allocate, apply_allocation, read_source
from machine_sow.planning.models import LayoutParameters, Project, Region
from machine_sow.planning.store import ProjectStore
from machine_sow.planning.trial_design import preview_trial_design
from machine_sow.planning.trial_report import trial_checks, trial_rows


SAMPLE = Path(__file__).resolve().parents[1] / "docs/user-guide/示例文件/试验设计_8份材料.csv"


@pytest.fixture
def field():
    project = Project(name="双点试验", boundary=box(0, 0, 20, 12).wkt)
    for name, y in (("鹤壁", 0), ("济南", 7)):
        region = Region(
            name,
            box(0, y, 20, y + 5).wkt,
            parameters=LayoutParameters(5, 0.5, 2),
            machine_spacing=0.5,
            port_count=4,
        )
        project.regions.append(region)
        apply_layout(project, *generate_layout(project, region.uid))
    return project


def design(project, only_second=False):
    sites = {region.uid: region.name for region in project.regions}
    if only_second:
        del sites[project.regions[0].uid]
    return preview_trial_design(
        project,
        read_source(SAMPLE)[2],
        sites=sites,
        name_column="材料名称",
        id_column="材料编号",
        replicates=2,
        seed=2026,
        controls={2: 1},
        missing_by_site={project.regions[1].uid: {5}},
    ).project


def read_sheet(sheet):
    iterator = sheet.values
    columns = next(iterator)
    return [dict(zip(columns, row, strict=True)) for row in iterator]


def test_dual_location_design_reopens_and_matches_workbook(field, tmp_path):
    project = design(field)
    with ProjectStore(tmp_path / "locations.sqlite") as store:
        store.save(project)
    with ProjectStore(tmp_path / "locations.sqlite") as store:
        saved = store.load()
    assert list(trial_rows(saved)) == list(trial_rows(project))
    with closing(load_workbook(export_workbook(saved, tmp_path / "locations.xlsx"), read_only=True)) as wb:
        assert len(wb.sheetnames) == 10
        assert wb["原始材料记录"].max_row == 9
        rows = read_sheet(wb["田间试验设计"])
        assert len(rows) == 32
        assert {r["小区编号"] for r in rows if r["对照"] == "是"} == {1, 9, 21, 29}
        missing = [r for r in rows if r["安排状态"] == "缺种预留"]
        assert {r["小区编号"] for r in missing} == {28, 31}
        assert {r["计划材料编号"] for r in missing} == {"003"}
        assert len({r["试验条目ID"] for r in rows}) == 8
        assert len({r["小区ID"] for r in rows}) == 32
        events = read_sheet(wb["机播装种顺序"])
        assert Counter(e["状态"] for e in events) == {"播种": 60, "缺种/预留": 20, "空口": 16}
        assert {r["装种条目ID"] for r in rows if r["装种条目ID"]} == {
            event["条目ID"] for event in events if event["状态"] == "播种"
        }
        assert all(e["材料"] is None for e in events if e["小区编号"] in {28, 31})
        checks = read_sheet(wb["检查报告"])
        assert sum("位置 8/8" in str(r["值"]) for r in checks) == 4
        assert sum("固定对照 1，缺种预留 1" in str(r["值"]) for r in checks) == 2


def test_compared_relayout_reports_missing_replicates_and_keeps_other_site(field):
    project = design(field)
    uid = project.regions[0].uid
    comparison = compare_layouts(project, uid)
    assert comparison.tested == 24
    assert (comparison.options[0].plots, comparison.options[0].empty_ports) == (20, 0)
    assert next(opt for opt in comparison.options if opt.baseline).empty_ports == 8
    apply_comparison(project, comparison, comparison.options[0])
    assert len(project.unassigned) == 16
    rows = list(trial_rows(project))
    assert len(rows) == 16 and all(row["地点"] == "济南" for row in rows)
    checks = list(trial_checks(project, rows))
    assert sum("位置不全" in r["值"] for r in checks) == 2


def test_ordinary_replacement_retires_all_trial_fields(field, tmp_path):
    project = design(field, only_second=True)
    _, rows, source = read_source(SAMPLE)
    uid = project.regions[1].uid
    apply_allocation(project, uid, allocate(project, uid, rows, source, "材料名称", "材料编号"))
    with closing(load_workbook(export_workbook(project, tmp_path / "normal.xlsx"), read_only=True)) as wb:
        assert len(wb.sheetnames) == 9
        assert wb["检查报告"].max_row == 4


def test_mixed_plot_table_and_both_user_entry_points(qtbot, field, monkeypatch):
    window = MainWindow()
    qtbot.addWidget(window)
    window.project = design(field, only_second=True)
    window.refresh()
    records = window.table.rows.records
    assert records[0]["地点"] == ""
    assert next(r for r in records if r["小区编号"] == 28)["计划材料"] == "自交系03"
    calls = []
    monkeypatch.setattr(layout_dialog, "open_layout_comparison", lambda w: calls.append(("比较", w)))
    monkeypatch.setattr(trial_dialog, "open_trial_design", lambda w: calls.append(("试验", w)))
    window.workflow.compare_button.click()
    window.workflow.trial_button.click()
    for action in window.tools_menu.actions():
        if action.text() in {"比较排布方案", "田间试验设计"}:
            action.trigger()
    assert calls == [("比较", window), ("试验", window)] * 2


def test_site_names_are_unique_across_separate_designs(field):
    project = design(field, only_second=True)
    with pytest.raises(ValueError, match="重复"):
        preview_trial_design(
            project,
            read_source(SAMPLE)[2],
            sites={project.regions[0].uid: " 济南 "},
            name_column="材料名称",
        )
    # Re-designing the same site still works, even if another site stays untouched.
    updated = design(project, only_second=True)
    assert len(list(trial_rows(updated))) == 16


def test_incomplete_site_warns_before_saving_or_freezing(qtbot, field, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from machine_sow.planning.trial_report import incomplete_sites

    window = MainWindow()
    qtbot.addWidget(window)
    project = design(field)
    assert not incomplete_sites(project)
    comparison = compare_layouts(project, project.regions[1].uid)
    apply_comparison(project, comparison, comparison.options[0])
    window.project = project
    window.refresh()
    messages = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: messages.append(a[2]) or QMessageBox.No)
    monkeypatch.setattr(window, "save", lambda: pytest.fail("cancel should not save"))
    window.export_results()
    assert "济南（0/16）" in messages[0] and "鹤壁" not in messages[0]
    assert not project.published
