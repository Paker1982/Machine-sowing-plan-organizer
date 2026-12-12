import pytest
from PySide6.QtWidgets import QDialog, QMessageBox
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.geometry import apply_layout, generate_layout
from machine_sow.planning.layout_dialog import (
    LayoutComparisonDialog,
    open_layout_comparison,
)
from machine_sow.planning.layout_options import compare_layouts
from machine_sow.planning.models import LayoutParameters, Project, Region


@pytest.fixture
def window(qtbot, monkeypatch):
    w = MainWindow()
    qtbot.addWidget(w)
    boundary = box(0, 0, 20, 5).wkt
    r = Region("A", boundary, parameters=LayoutParameters(5, 0.5), machine_spacing=0.5)
    w.project = Project(boundary=boundary, regions=[r])
    apply_layout(w.project, *generate_layout(w.project, r.uid))
    w.project.published = True
    w.selected_uid = r.uid
    w.refresh()
    w.errors = []
    monkeypatch.setattr(w, "error", lambda error: w.errors.append(str(error)))
    yield w
    if w.worker:
        w.worker.cancelled.set()
        qtbot.waitUntil(lambda: w.thread is None, timeout=10000)
    w.pending = w.dirty = False


@pytest.mark.parametrize("accept", [False, True])
def test_background_comparison_respects_pending_edits_and_undo(window, qtbot, monkeypatch, accept):
    plot = window.region().plots[0]
    plot.material = {"name": "材料001", "entry_uid": "sample"}
    window.refresh()
    window.ports.setCurrentText("4")
    before = window.project.to_dict()
    prompts = []
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args: prompts.append(args[2]) or (QMessageBox.Yes if accept else QMessageBox.No),
    )

    def review(dialog):
        assert window.thread is not None and window.project.to_dict() == before
        assert dialog.selected_option.region.parameters.angle == 90
        assert dialog.table.columnCount() == 9 and dialog.table.rowCount() > 2
        assert not dialog.preview.available.isEmpty()
        dialog.table.selectRow(1)
        assert dialog.selected_option.baseline and "保留 1 条" in dialog.detail.text()
        assert not dialog.preview.assigned.isEmpty()
        dialog.table.selectRow(0)
        assert "转入未安排 1 条" in dialog.detail.text()
        dialog.apply_button.click()
        if not accept:
            dialog.cancel_button.click()
        return dialog.result()

    monkeypatch.setattr(LayoutComparisonDialog, "exec", review)
    open_layout_comparison(window)
    qtbot.waitUntil(lambda: window.thread is None, timeout=10000)
    assert not window.errors
    assert len(prompts) == 1 and "移出材料的原小区编号为 1" in prompts[0]
    if not accept:
        assert window.project.to_dict() == before
        assert not window.undo_stack and not window.dirty
        assert window.pending and window.ports.currentText() == "4"
        return
    assert window.dirty and not window.pending and len(window.undo_stack) == 1
    assert window.region().parameters.angle == 90 and window.region().port_count == 4
    assert window.project.revision == 2 and not window.project.published
    assert window.project.unassigned[0]["entry_uid"] == "sample"
    assert window.project.history[-1]["event"] == "layout_comparison"
    window.undo()
    assert window.region().parameters.angle == 0 and window.region().port_count == 2
    assert window.region().plots[0].material == plot.material
    assert not window.project.unassigned
    window.redo()
    assert window.region().parameters.angle == 90 and window.project.unassigned


def test_lock_and_stale_result_guard(window, monkeypatch):
    window.region().locked = True
    open_layout_comparison(window)
    assert "锁定" in window.errors[-1] and window.thread is None
    window.region().locked = False

    def run_task(title, work, done):
        result = work(lambda: False)
        window.project.name = "其他编辑"
        done(result)

    monkeypatch.setattr(window, "run_task", run_task)
    monkeypatch.setattr(LayoutComparisonDialog, "exec", lambda self: pytest.fail("失效结果不能进入预览"))
    open_layout_comparison(window)
    assert "已改变" in window.errors[-1]
    assert window.project.name == "其他编辑" and not window.undo_stack


def test_missing_seed_only_is_not_counted_as_material_but_triggers_trial_warning(
    window, qtbot, monkeypatch
):
    region = window.region()
    region.port_count = 4
    reserved = region.plots[0].uid
    window.project.sources = [{"target_region_uids": [region.uid], "trial_design_uid": "trial"}]
    window.project.history = [
        {
            "event": "trial_design",
            "design_uid": "trial",
            "sites": [
                {
                    "region_uid": region.uid,
                    "reserved": {reserved: {"trial": {"missing": True, "design_uid": "trial"}}},
                }
            ],
        }
    ]
    comparison = compare_layouts(window.project, region.uid)
    dialog = LayoutComparisonDialog(window.project, comparison)
    qtbot.addWidget(dialog)
    assert dialog.selected_option.moved_materials == 0
    assert dialog.selected_option.removed_reservations == 1
    assert "1 处缺种预留" in dialog.detail.text()
    prompts = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args: prompts.append(args[2]) or QMessageBox.No)
    dialog.apply_button.click()
    assert "重排可能移除设计位置或缺种预留" in prompts[0]
    assert dialog.result() != QDialog.Accepted
    dialog.table.selectRow(1)
    assert not dialog.preview.reserved.isEmpty()
    assert dialog.selected_option.removed_reservations == 0
