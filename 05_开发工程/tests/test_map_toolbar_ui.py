"""Exercise the compact map controls with real actions and canvas focus."""

import pytest
from PySide6.QtCore import QSize, Qt
from PySide6.QtTest import QTest
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.models import Region


@pytest.fixture
def window(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.project.boundary = box(0, 0, 20, 10).wkt
    region = Region("A", window.project.boundary)
    window.project.regions = [region]
    window.selected_uid = region.uid
    window.refresh(True)
    window.resize(1100, 780)
    with qtbot.waitExposed(window):
        window.show()
    yield window
    window.dirty = window.pending = False


def test_compact_toolbar_and_context_controls(window, qtbot):
    bar = window.map_toolbar
    assert 42 <= bar.height() <= 48
    assert window.label_choice is bar.label_choice
    assert not any(a.isVisible() for a in (bar.back_action, bar.finish_action, bar.cancel_action))
    for mode in ("field", "region", "禁种区", "地头", "道路"):
        bar.mode_actions[mode].trigger()
        assert not bar.load_action.isVisible() and not bar.rectangle_action.isVisible()
        assert bar.back_action.isVisible() and bar.finish_action.isVisible()
        assert bar.cancel_action.isVisible()
        qtbot.waitUntil(bar.label_choice.isVisible)
        assert bar.widgetForAction(bar.fit_action).isVisible()
        window.canvas.points = [[1, 1], [3, 3]]
        bar.mode_actions[mode].trigger()
        assert len(window.canvas.points) == 2
        bar.back_action.trigger()
        assert window.canvas.points == [[1, 1]]
        bar.cancel_action.trigger()
        assert window.canvas.mode == "pan" and not window.canvas.points
        assert bar.rectangle_action.isVisible() and bar.load_action.isVisible()


def test_menus_track_active_tool_and_return_to_group_name(window):
    bar = window.map_toolbar
    assert [a.data() for a in bar.reserve_button.menu().actions()] == ["禁种区", "道路", "地头"]
    assert [a.data() for a in bar.edit_button.menu().actions()] == ["nodes:region", "nodes:field"]
    for key, title in (("道路", "道路"), ("nodes:field", "编辑田界"), ("nodes:region", "编辑分区")):
        button = bar.reserve_button if key == "道路" else bar.edit_button
        bar.mode_actions[key].trigger()
        assert button.isChecked() and button.text() == title
        assert bar.back_action.isVisible() == (key == "道路")
        assert bar.finish_action.isVisible()
        bar.cancel_action.trigger()
        assert not button.isChecked()
        assert bar.reserve_button.text() == "预留区" and bar.edit_button.text() == "编辑"


def test_menu_shortcut_uses_map_focus_and_escape(window, qtbot):
    with qtbot.waitActive(window):
        window.raise_()
        window.activateWindow()
        window.windowHandle().requestActivate()
    window.canvas.setFocus()
    qtbot.waitUntil(window.canvas.hasFocus)
    handle = window.windowHandle()
    QTest.keyClick(handle, Qt.Key_D)
    assert window.canvas.mode == "道路"
    assert window.map_toolbar.reserve_button.isChecked()
    QTest.keyClick(handle, Qt.Key_Escape)
    assert window.canvas.mode == "pan"
    spin = window.inputs["row_length"]
    spin.setFocus()
    qtbot.waitUntil(spin.hasFocus)
    QTest.keyClick(handle, Qt.Key_D)
    assert window.canvas.mode == "pan"


def test_fit_and_measure_return_to_map_and_keep_high_dpi_icons(window):
    bar = window.map_toolbar
    for action in (*bar.mode_actions.values(), bar.fit_action, bar.cancel_action):
        assert action.toolTip()
        assert action.icon().pixmap(QSize(18, 18), 2.0).size() == QSize(36, 36)
    for action in (bar.fit_action, bar.mode_actions["measure"]):
        window.tabs.setCurrentIndex(1)
        action.trigger()
        assert window.tabs.currentWidget() is window.canvas
    assert window.canvas.mode == "measure"
    assert bar.cancel_action.isVisible()
    assert not bar.finish_action.isVisible() and not bar.back_action.isVisible()


def test_narrow_toolbar_keeps_drawing_actions_and_labels_reachable(window, qtbot):
    bar = window.map_toolbar
    assert bar.minimumSizeHint().width() < 770
    bar.mode_actions["field"].trigger()
    fit = bar.widgetForAction(bar.fit_action)
    for width in (900, 778, 1078):
        bar.setFixedWidth(width)
        qtbot.waitUntil(lambda: bar.width() == width)
        expected = Qt.ToolButtonIconOnly if width < 1060 else Qt.ToolButtonTextBesideIcon
        assert fit.toolButtonStyle() == expected
        assert bar.widgetForAction(bar.cancel_action).isVisible()
        assert (
            bar.widgetForAction(bar.mode_actions["field"]).toolButtonStyle() == Qt.ToolButtonTextBesideIcon
        )
        qtbot.waitUntil(bar.label_choice.isVisible)


def test_change_labels_preserves_unfinished_drawing(window):
    bar = window.map_toolbar
    bar.mode_actions["region"].trigger()
    window.canvas.points = [[1, 1], [3, 3]]
    window.canvas.draw_preview()
    bar.label_choice.setCurrentText("材料")
    assert window.canvas.label_mode == "材料"
    assert window.canvas.mode == "region"
    assert window.canvas.points == [[1, 1], [3, 3]]
    assert bar.finish_action.isVisible()
    window.map_toolbar.cancel_action.trigger()
