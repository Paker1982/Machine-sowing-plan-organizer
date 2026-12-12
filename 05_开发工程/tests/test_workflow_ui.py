"""Guided right-hand workflow and checked map tools (2026-11-26 usability round)."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.models import Region,LayoutParameters


@pytest.fixture
def window(qtbot,monkeypatch):
    w=MainWindow();qtbot.addWidget(w)
    monkeypatch.setattr(QMessageBox,"warning",lambda *a:pytest.fail(str(a[-1])))
    monkeypatch.setattr(QMessageBox,"question",lambda *a:QMessageBox.Yes)
    yield w
    w.dirty=False;w.pending=False
    if w.thread:w.worker.cancelled.set();w.thread.quit();w.thread.wait(5000)


def _with_region(w):
    w.project.boundary=box(0,0,20,10).wkt
    r=Region("A",w.project.boundary,parameters=LayoutParameters(5,.5,2),machine_spacing=.5)
    w.project.regions=[r];w.selected_uid=r.uid;w.refresh(True);return r


def _states(w):
    f=w.workflow;return [s.state for s in (f.step_field,f.step_params,f.step_material,f.step_export)]


def test_new_project_points_to_the_field_step(window):
    assert _states(window)==["current","todo","todo","todo"]
    assert window.workflow.step_field.body_widget.isVisibleTo(window.workflow)


def test_steps_advance_and_pending_hint_follows_parameters(window,qtbot):
    _with_region(window)
    assert _states(window)==["done","current","todo","todo"]
    assert not window.workflow.step_field.body_widget.isVisibleTo(window.workflow),"完成的第一步自动收起"
    window.inputs["row_length"].setValue(4)
    assert window.pending and window.workflow.pending_hint.isVisibleTo(window.workflow)
    window.workflow.calculate_button.click()
    qtbot.waitUntil(lambda:window.thread is None,timeout=15000)
    assert not window.pending and not window.workflow.pending_hint.isVisibleTo(window.workflow)
    assert window.region().parameters.row_length==4 and window.project.all_plots()
    assert _states(window)==["done","done","current","todo"]


def test_main_commands_stay_outside_the_scroll_area(window):
    for button in (window.workflow.calculate_button,window.workflow.export_button):
        assert not window.parameter_scroll.isAncestorOf(button)


def test_toolbar_checks_exactly_the_active_map_tool(window):
    _with_region(window)
    bar=window.map_toolbar;checked=lambda:[k for k,a in bar.mode_actions.items() if a.isChecked()]
    assert checked()==["pan"] and not bar.finish_action.isEnabled()
    bar.mode_actions["region"].trigger()
    assert window.canvas.mode=="region" and checked()==["region"]
    assert bar.finish_action.isEnabled() and bar.back_action.isEnabled()
    assert window.canvas.mode_chip.isVisibleTo(window.canvas) and "画分区" in window.canvas.mode_chip.text()
    window.canvas.points=[[1,1],[2,1]];window.canvas.draw_preview()
    assert "已点 2 点" in window.canvas.mode_chip.text()
    window.canvas.set_mode("pan")
    assert checked()==["pan"] and not window.canvas.mode_chip.isVisibleTo(window.canvas)
    bar.mode_actions["nodes:field"].trigger()
    assert window.canvas.mode=="nodes" and checked()==["nodes:field"]
    window.refresh()
    assert window.canvas.mode=="pan" and checked()==["pan"]


def test_tool_refused_without_field_leaves_pan_checked(window,monkeypatch):
    seen=[];monkeypatch.setattr(window,"error",seen.append)
    window.map_toolbar.mode_actions["region"].trigger()
    assert seen and window.canvas.mode=="pan"
    assert window.map_toolbar.mode_actions["pan"].isChecked() and not window.map_toolbar.mode_actions["region"].isChecked()


def _focus_map(window, qtbot):
    with qtbot.waitExposed(window):
        window.show()
    with qtbot.waitActive(window):
        window.raise_()
        window.activateWindow()
        window.windowHandle().requestActivate()
    window.canvas.setFocus()
    qtbot.waitUntil(window.canvas.hasFocus)


def test_single_key_tools_only_fire_on_the_map(window,qtbot):
    from PySide6.QtTest import QTest
    _with_region(window)
    _focus_map(window, qtbot)
    handle=window.windowHandle()  # through the window system, so the shortcut map is consulted
    QTest.keyClick(handle,Qt.Key_R)
    assert window.canvas.mode=="region" and window.map_toolbar.mode_actions["region"].isChecked()
    QTest.keyClick(handle,Qt.Key_R)
    assert window.canvas.mode=="region","再按一次不应丢弃正在画的点"
    QTest.keyClick(handle,Qt.Key_Escape)
    assert window.canvas.mode=="pan"
    spin = window.inputs["row_length"]
    spin.setFocus()
    qtbot.waitUntil(spin.hasFocus)
    QTest.keyClick(handle,Qt.Key_R)
    assert window.canvas.mode=="pan"


def test_failed_import_button_only_appears_after_failure(window):
    _with_region(window)
    assert window.workflow.clear_failure_button.isHidden()
    window.project.import_state="failed";window.project.import_errors=["x"];window.refresh()
    assert not window.workflow.clear_failure_button.isHidden()
    window.clear_import_failure()
    assert window.workflow.clear_failure_button.isHidden()


@pytest.mark.parametrize("edit_before_switch", [False, True])
def test_region_switch_keeps_list_editor_and_step_in_sync(window, edit_before_switch):
    a = _with_region(window)
    b = Region("B", box(20, 0, 40, 10).wkt)
    window.project.boundary = box(0, 0, 40, 10).wkt
    window.project.regions.append(b)
    window.refresh()
    if edit_before_switch:
        window.inputs["row_length"].setValue(7)
    window.regions.setCurrentRow(1)
    assert window.region() is b
    assert window.regions.currentRow() == 1
    assert "当前分区：B" in window.workflow.step_params.note.text()
    assert a.parameters.row_length == (7 if edit_before_switch else 5)


def test_uncalibrated_boundary_keeps_calibration_visible(window):
    _with_region(window)
    window.project.scale_ready = False
    window.refresh()
    step = window.workflow.step_field
    assert step.state == "current" and step.body_widget.isVisibleTo(window.workflow)
    assert "标定" in step.note.text()


def test_pending_edit_of_published_layout_clears_export_step(window):
    _with_region(window)
    window.project.published = True
    window.refresh()
    window.inputs["row_length"].setValue(4)
    assert window.workflow.step_export.state != "done"


def test_repeat_shortcut_keeps_drawn_points(window, qtbot):
    from PySide6.QtTest import QTest

    _with_region(window)
    _focus_map(window, qtbot)
    QTest.keyClick(window.windowHandle(), Qt.Key_R)
    window.canvas.points = [[1, 2], [2, 3]]
    QTest.keyClick(window.windowHandle(), Qt.Key_R)
    assert window.canvas.points == [[1, 2], [2, 3]]
    window.map_toolbar.cancel_action.trigger()
