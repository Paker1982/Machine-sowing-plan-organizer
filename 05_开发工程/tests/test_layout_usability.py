"""Interaction and compact-screen checks for the comparison review window."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.geometry import apply_layout, generate_layout
from machine_sow.planning.layout_dialog import LayoutComparisonDialog
from machine_sow.planning.layout_options import compare_layouts
from machine_sow.planning.models import LayoutParameters, Project, Region


def _dialog(qtbot, length=20):
    boundary = box(0, 0, length, 5).wkt
    region = Region("甲", boundary, parameters=LayoutParameters(5, 0.5), machine_spacing=0.5, port_count=4)
    project = Project(boundary=boundary, regions=[region])
    apply_layout(project, *generate_layout(project, region.uid))
    for plot in project.all_plots()[:2]:
        plot.material = {"name": "材料", "entry_uid": plot.uid}
    window = MainWindow()
    qtbot.addWidget(window)
    window.project = project
    window.refresh()
    dialog = LayoutComparisonDialog(project, compare_layouts(project, region.uid), window)
    qtbot.addWidget(dialog)
    return dialog


def test_review_deltas_and_jump_back_are_specific_to_selected_trial(qtbot):
    dialog = _dialog(qtbot)
    assert dialog.metrics["plots"][1].text() == "与基准相同"
    assert dialog.metrics["empty_ports"][1].text() == "较基准 -8"
    assert dialog.metrics["moved_materials"][1].text() == "较基准 +2"
    dialog.table.selectRow(2)
    selected = dialog.selected_option
    assert dialog.metrics["plots"][1].text() == "较基准 -1"
    dialog.baseline_button.click()
    assert dialog.selected_option.baseline and dialog.metrics["empty_ports"][0].text() == "8"
    assert dialog.baseline_button.text() == "返回方案 3"
    assert "基准" in dialog.heading.text()
    assert not dialog.preview.assigned.isEmpty()
    dialog.baseline_button.click()
    assert dialog.selected_option is selected
    assert dialog.metrics["plots"][0].text() == str(selected.plots)
    assert "转入未安排 2 条" in dialog.detail.text()
    assert not dialog.parent().dirty and not dialog.parent().undo_stack


def test_unavailable_baseline_never_presents_a_fictitious_gain(qtbot):
    dialog = _dialog(qtbot, length=3)
    assert dialog.selected_option.plots > 0
    assert not dialog.baseline_button.isEnabled()
    assert all(delta.text() == "无可用基准" for _, delta in dialog.metrics.values())
    assert dialog.apply_button.isEnabled()


def test_compact_window_keeps_all_metrics_and_actions_visible(qtbot, monkeypatch):
    dialog = _dialog(qtbot)
    dialog.resize(960, 555)
    dialog.show()
    qtbot.waitUntil(lambda: dialog.table.viewport().width() > 500)
    assert dialog.table.horizontalScrollBar().maximum() == 0
    assert dialog.table.columnCount() == 9
    assert dialog.apply_button.property("role") == "primary"
    assert dialog.rect().contains(dialog.apply_button.geometry())
    assert not dialog.preview.grab().isNull()
    qtbot.keyClick(dialog.table, Qt.Key_Down)
    assert dialog.selected_option.baseline
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: messages.append(args[2]))
    dialog.info_button.click()
    assert "作业块数减一" in messages[0] and "缺种行另计" in messages[0]
