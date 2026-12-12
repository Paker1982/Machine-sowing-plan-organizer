"""One-click re-layout must account for active trial positions, including empty reservations."""

from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.geometry import apply_layout, generate_layout
from machine_sow.planning.materials import allocate, apply_allocation, read_source
from machine_sow.planning.models import LayoutParameters, Project, Region, uid
from machine_sow.planning.trial_design import iter_trial_records, preview_trial_design

SAMPLE = Path(__file__).resolve().parents[1] / "docs/user-guide/示例文件/试验设计_8份材料.csv"


@pytest.fixture
def editor(qtbot, monkeypatch):
    project = Project(boundary=box(0, 0, 20, 12).wkt)
    for name, y in (("甲", 0), ("乙", 7)):
        region = Region(
            name,
            box(0, y, 20, y + 5).wkt,
            parameters=LayoutParameters(5, 0.5),
            machine_spacing=0.5,
        )
        project.regions.append(region)
        apply_layout(project, *generate_layout(project, region.uid))
    first = project.regions[0].uid
    window = MainWindow()
    qtbot.addWidget(window)
    window.project = preview_trial_design(
        project,
        read_source(SAMPLE)[2],
        sites={r.uid: r.name for r in project.regions},
        name_column="材料名称",
        id_column="材料编号",
        replicates=2,
        missing_by_site={first: {5}},
    ).project
    window.selected_uid = first
    window.refresh()
    window.prompts = []
    window.answer = QMessageBox.No
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args: window.prompts.append(args[2]) or window.answer
    )
    monkeypatch.setattr(window, "error", lambda error: pytest.fail(str(error)))
    yield window
    window.pending = window.dirty = False


def _exclude(editor, plots):
    editor.project.exclusions.extend({"kind": "禁种区", "uid": uid(), "geometry": p.geometry} for p in plots)
    editor.region().stale = True
    editor.refresh()


def _recalculate(editor, qtbot):
    editor.workflow.calculate_button.click()
    qtbot.waitUntil(lambda: editor.thread is None, timeout=10000)


def _reserved(editor):
    return [
        row["plot"]
        for row in iter_trial_records(editor.project)
        if row["region"] is editor.region() and row["material"]["trial"]["missing"]
    ]


def test_reservation_only_loss_can_be_declined_even_when_no_materials_remain(editor, qtbot):
    _exclude(editor, [plot for plot in editor.region().plots if plot.material])
    editor.answer = QMessageBox.Yes
    _recalculate(editor, qtbot)
    assert "移除 14 个试验设计位置，其中缺种预留 0 个" in editor.prompts[-1]
    assert not any(plot.material for plot in editor.region().plots)
    assert len(_reserved(editor)) == 2
    _exclude(editor, _reserved(editor)[:1])
    previous = editor.project.clone()
    editor.answer = QMessageBox.No
    _recalculate(editor, qtbot)
    assert len(editor.prompts) == 2
    assert "移除 1 个试验设计位置，其中缺种预留 1 个" in editor.prompts[-1]
    assert "0 条材料转入未安排" in editor.prompts[-1]
    assert editor.project == previous and len(editor.undo_stack) == 1


def test_trial_and_missing_counts_follow_the_selected_site_and_undo(editor, qtbot):
    other = editor.project.regions[1]
    assigned = next(plot for plot in editor.region().plots if plot.material)
    _exclude(editor, [assigned, _reserved(editor)[0]])
    editor.answer = QMessageBox.Yes
    _recalculate(editor, qtbot)
    assert "移除 2 个试验设计位置，其中缺种预留 1 个" in editor.prompts[-1]
    assert "1 条材料转入未安排" in editor.prompts[-1]
    assert len(list(iter_trial_records(editor.project))) == 30
    assert editor.project.regions[1] == other
    editor.undo()
    assert len(list(iter_trial_records(editor.project))) == 32 and not editor.project.unassigned


def test_ordinary_replacement_retires_old_reservations_in_confirmation(editor, qtbot):
    previously_reserved = _reserved(editor)[0]
    _, rows, source = read_source(SAMPLE)
    target = editor.region().uid
    allocation = allocate(editor.project, target, rows, source, "材料名称", "材料编号")
    apply_allocation(editor.project, target, allocation)
    _exclude(editor, [previously_reserved])
    _recalculate(editor, qtbot)
    assert len(editor.prompts) == 1 and "条材料转入未安排" in editor.prompts[0]
    assert "试验设计" not in editor.prompts[0] and "缺种预留" not in editor.prompts[0]
