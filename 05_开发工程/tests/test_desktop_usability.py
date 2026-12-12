"""Use the same entry points, shortcuts and store as the desktop application."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QFileDialog, QPushButton

from machine_sow.planning.app import MainWindow
from machine_sow.planning.start_panel import QuickFieldDialog


@pytest.fixture
def window(qtbot, monkeypatch):
    def close(widget):
        widget.canvas.set_mode("pan")
        widget.dirty = widget.pending = False

    w = MainWindow()
    w.errors = []
    monkeypatch.setattr(w, "error", w.errors.append)
    qtbot.addWidget(w, before_close_func=close)
    w.resize(1024, 700)
    with qtbot.waitExposed(w):
        w.show()
    with qtbot.waitActive(w):
        w.raise_()
        w.activateWindow()
        w.windowHandle().requestActivate()
    return w


def test_example_switches_to_materials_and_never_opens_a_store(window):
    assert window.pages.currentWidget() is window.start_panel
    buttons = {b.text() for b in window.start_panel.findChildren(QPushButton) if b.isVisible()}
    assert {"快速建田", "载入底图", "打开工程", "手动画田界"} <= buttons
    window.start_panel.example_button.click()
    assert window.pages.currentWidget() is window.editor
    assert window.store is None and not window.dirty
    assert [len(r.plots) for r in window.project.regions] == [20, 20]
    assert window.workflow.step_material.header.isChecked()
    assert window.table.rowCount() == 40 and "80" in window.summary.text()
    assert not window.project_bar.commands["撤销"].isEnabled()
    assert not window.errors


def test_quick_field_rejects_impossible_and_oversized_estimates(window, qtbot):
    dialog = QuickFieldDialog(window)
    qtbot.addWidget(dialog)
    assert "40 个小区" in dialog.estimate.text() and "80 条" in dialog.estimate.text()
    dialog.values["length"].setValue(4)
    assert not dialog.create.isEnabled()
    dialog.values["length"].setValue(10000)
    dialog.values["width"].setValue(1000)
    assert not dialog.create.isEnabled() and "100 万" in dialog.estimate.text()
    dialog.values["length"].setValue(0.3)
    dialog.values["width"].setValue(1)
    dialog.values["row_length"].setValue(0.1)
    assert dialog.create.isEnabled() and "3 个小区" in dialog.estimate.text()


def test_quick_field_is_one_edit_and_can_be_cancelled_or_undone(window, monkeypatch, qtbot):
    original = window.project.clone()
    monkeypatch.setattr(QuickFieldDialog, "exec", lambda self: QDialog.Rejected)
    window.start_panel.quick_field()
    assert window.project == original and not window.undo_stack

    def create(dialog):
        dialog.name.setText("  北田  ")
        dialog.values["row_spacing"].setValue(0.625)
        return QDialog.Accepted

    monkeypatch.setattr(QuickFieldDialog, "exec", create)
    window.start_panel.quick_field()
    assert window.project.name == "北田"
    assert window.region().machine_spacing == window.region().parameters.row_spacing == 0.625
    assert window.workflow.step_params.header.isChecked() and window.dirty
    assert len(window.undo_stack) == 1
    window.project_bar.commands["撤销"].click()
    assert window.pages.currentWidget() is window.start_panel
    assert window.project.name == original.name and not window.project.regions
    assert window.project_bar.commands["重做"].isVisible()
    window.project_bar.commands["重做"].click()
    window.workflow.calculate_button.click()
    qtbot.waitUntil(lambda: window.thread is None)
    assert window.table.rowCount() == 32 and not window.errors


def test_same_spacing_is_a_draft_until_applied(window):
    window.start_panel.show_example()
    w = window.workflow
    w.step_params.header.click()
    assert not window.inputs["margin"].isVisible()
    w.advanced.click()
    assert window.inputs["margin"].isVisible()
    window.inputs["row_spacing"].setValue(0.63)
    assert w.spacing_note.isVisible()
    w.same_spacing.click()
    assert window.spacing.value() == 0.63 and not w.spacing_note.isVisible()
    assert window.region().machine_spacing == 0.5 and window.pending
    window.undo()
    assert window.spacing.value() == 0.5 and not window.pending and not window.errors


def test_keyboard_save_commits_the_value_still_being_typed(window, qtbot, monkeypatch, tmp_path):
    window.start_panel.show_example()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "键盘.sqlite"), ""))
    assert window.save()
    window.workflow.step_params.header.click()
    spin = window.inputs["row_length"]
    spin.setFocus()
    qtbot.waitUntil(spin.hasFocus)
    spin.selectAll()
    QTest.keyClicks(spin, "6")
    assert window.pending and spin.hasFocus()
    QTest.keySequence(spin, QKeySequence(QKeySequence.Save))
    qtbot.waitUntil(lambda: not window.pending)
    assert not window.errors and not window.dirty
    assert window.store.load().regions[0].parameters.row_length == 6
    assert "已保存" in window.banner.text()


def test_welcome_draw_focus_and_escape(window, qtbot):
    button = next(b for b in window.start_panel.findChildren(QPushButton) if b.text() == "手动画田界")
    button.click()
    qtbot.waitUntil(window.canvas.hasFocus)
    assert window.canvas.mode == "field"
    QTest.keyClick(window.windowHandle(), Qt.Key_Escape)
    assert window.pages.currentWidget() is window.start_panel


def test_all_file_actions_keep_unfinished_polygon_and_node_edits(window, qtbot):
    window.start_panel.show_example()
    window.draw("道路")
    points = [[1, 1], [2, 1], [2, 2], [1, 2]]
    window.canvas.points = points.copy()
    window.canvas.draw_preview()
    for operation in (window.save, window.save_as, window.can_discard, window.export_results):
        assert not operation()
        assert window.canvas.points == points and "未完成" in window.errors.pop()
    window.canvas.finish()
    assert len(window.project.exclusions) == 1
    window.tabs.setCurrentIndex(1)
    window.exclusions.setCurrentRow(0)
    window.left_panel.edit_reserved.click()
    assert window.tabs.currentWidget() is window.canvas and window.canvas.mode == "nodes"
    qtbot.waitUntil(window.canvas.hasFocus)
    assert not window.save() and window.canvas.points
    window.map_toolbar.cancel_action.trigger()
