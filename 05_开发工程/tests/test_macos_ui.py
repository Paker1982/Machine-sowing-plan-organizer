"""Exercise native shortcuts, menu commands, and Chinese map rendering on macOS."""
import sys

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QFontDatabase, QImage, QKeySequence, QPainter, QRawFont, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMessageBox
from shapely.geometry import box

from machine_sow.planning import app as app_module
from machine_sow.planning import map_render as map_render_module
from machine_sow.planning.platform_ui import ui_font


pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS native UI regression")


@pytest.fixture
def mac_window(qtbot, qapp):
    previous_font = qapp.font()
    qapp.setFont(ui_font())
    window = app_module.MainWindow()
    def discard_test_changes(widget):
        widget.dirty = False
        widget.pending = False
    qtbot.addWidget(window, before_close_func=discard_test_changes)
    window.project.boundary = box(0, 0, 20, 10).wkt
    window.show()
    window.activateWindow()
    window.canvas.setFocus()
    qapp.processEvents()
    yield window
    window.dirty = False
    window.pending = False
    qapp.setFont(previous_font)


def test_platform_undo_and_redo_shortcuts_change_the_project(mac_window, qtbot):
    menu_actions = mac_window.menuBar().actions()
    edit_menu = next(action.menu() for action in menu_actions if action.text() == "编辑")
    commands = {action.text(): action for action in edit_menu.actions()}
    assert QKeySequence("Ctrl+Z") in commands["撤销"].shortcuts()
    assert QKeySequence("Ctrl+Shift+Z") in commands["重做"].shortcuts()
    # QTest sends Qt events; Cocoa's native menu consumes real OS key events.
    # Exercise the Qt shortcut dispatch with these same actions and bindings.
    mac_window.menuBar().setNativeMenuBar(False)
    mac_window.windowHandle().requestActivate()
    qtbot.waitUntil(mac_window.isActiveWindow)
    mac_window.canvas.setFocus()
    mac_window.project.name = "修改前"
    mac_window.checkpoint()
    mac_window.project.name = "修改后"
    QTest.keySequence(mac_window.canvas, QKeySequence(QKeySequence.Undo))
    qtbot.waitUntil(lambda: mac_window.project.name == "修改前")
    QTest.keySequence(mac_window.canvas, QKeySequence(QKeySequence.Redo))
    qtbot.waitUntil(lambda: mac_window.project.name == "修改后")


def test_legacy_and_help_commands_are_reachable_from_native_menus(mac_window, monkeypatch):
    observed = []
    monkeypatch.setattr(app_module.LegacyDialog, "exec", lambda self: observed.append("legacy") or QDialog.Accepted)
    monkeypatch.setattr(QMessageBox, "information", lambda *args: observed.append(args[1]))
    # Keep QAction wrappers alive while using the menus they expose (PySide 6.8).
    menu_actions = mac_window.menuBar().actions()
    menus = {action.text(): action.menu() for action in menu_actions}
    for menu_name, command in (("工具", "原机播模块"), ("帮助", "操作说明")):
        assert menus[menu_name] is not None
        action = next(action for action in menus[menu_name].actions() if action.text() == command)
        assert action.isEnabled() and action.isVisible()
        action.trigger()
    assert observed == ["legacy", "操作说明"]


def test_map_export_draws_chinese_with_installed_font(mac_window, monkeypatch, tmp_path):
    used_fonts = []

    class ObservedPainter(QPainter):
        def setFont(self, font):
            used_fonts.append(font)
            super().setFont(font)

    monkeypatch.setattr(map_render_module, "QPainter", ObservedPainter)
    mac_window.project.name = "玉米田间机播规划"
    layout = mac_window.render_map(tmp_path / "中文规划图.png", tmp_path / "中文规划图.pdf")
    assert used_fonts
    available = set(QFontDatabase.families())
    for font in used_fonts:
        assert font.family() in available
        raw_font = QRawFont.fromFont(font)
        assert raw_font.isValid()
        assert all(raw_font.supportsCharacter(ord(char)) for char in "玉米田间机播规划")
    image = QImage(str(tmp_path / "中文规划图.png"))
    assert not image.isNull()
    header = layout["header_bounds"][0].toAlignedRect()
    assert any(image.pixelColor(x, y).value() < 240
               for y in range(header.top(), header.bottom() + 1)
               for x in range(header.left(), header.right() + 1))
    assert (tmp_path / "中文规划图.pdf").stat().st_size > 5000


def _wheel(canvas, angle=(0, 0), pixel=(0, 0), phase=Qt.ScrollUpdate):
    position = QPointF(canvas.viewport().rect().center())
    event = QWheelEvent(position, position, QPoint(*pixel), QPoint(*angle),
                        Qt.NoButton, Qt.NoModifier, phase, False)
    canvas.wheelEvent(event)


@pytest.mark.parametrize("kind", ["angle", "pixel"])
def test_small_trackpad_moves_equal_one_mouse_wheel_notch(mac_window, kind):
    canvas = mac_window.canvas
    before = canvas.transform().m11()
    for _ in range(20):
        _wheel(canvas, **{kind: (0, 6)})
    assert canvas.transform().m11() / before == pytest.approx(1.25)
    _wheel(canvas, angle=(0, -120))
    assert canvas.transform().m11() == pytest.approx(before)


def test_horizontal_and_gesture_phase_events_do_not_zoom(mac_window):
    canvas = mac_window.canvas
    before = canvas.transform()
    _wheel(canvas, angle=(120, 0), pixel=(12, 0))
    _wheel(canvas, phase=Qt.ScrollBegin)
    _wheel(canvas, phase=Qt.ScrollEnd)
    assert canvas.transform() == before


def test_single_extreme_wheel_event_has_bounded_zoom(mac_window):
    canvas = mac_window.canvas
    before = canvas.transform().m11()
    _wheel(canvas, angle=(0, 12000))
    assert 1 < canvas.transform().m11() / before < 2.5
