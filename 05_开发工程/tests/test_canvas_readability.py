"""Regression checks for the editor's display-space overlays and plot labels."""

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from shapely import box
from shapely.affinity import rotate

from machine_sow.planning.canvas import FieldCanvas
from machine_sow.planning.geometry import apply_layout, generate_layout
from machine_sow.planning.models import LayoutParameters, Project, Region
from machine_sow.planning.start_panel import example_project


@pytest.fixture
def canvas(qtbot):
    view = FieldCanvas()
    qtbot.addWidget(view)
    view.resize(680, 540)
    with qtbot.waitExposed(view):
        view.show()
    return view


def _project(angle=0, rows=2):
    field = rotate(box(0, 0, 20, 10), angle, origin=(0, 0)).wkt
    params = LayoutParameters(5, 0.5, rows, angle=angle)
    region = Region("试验区", field, parameters=params, machine_spacing=0.5)
    project = Project(boundary=field, regions=[region])
    apply_layout(project, *generate_layout(project, region.uid))
    return project


def _check_center(canvas, uid):
    plot = canvas.plot_items[uid]
    label = canvas.label_items[uid]
    transform = canvas.viewportTransform()
    polygon = plot.deviceTransform(transform).map(plot.polygon())
    bounds = label.deviceTransform(transform).mapRect(label.boundingRect())
    assert (bounds.center() - polygon.boundingRect().center()).manhattanLength() < 1e-5
    for corner in (bounds.topLeft(), bounds.topRight(), bounds.bottomLeft(), bounds.bottomRight()):
        assert polygon.containsPoint(corner, Qt.OddEvenFill)


@pytest.mark.parametrize("angle", [0, 37, 90])
def test_label_stays_centred_and_inside_rotated_plot(canvas, angle):
    project = _project(angle)
    canvas.refresh(project)
    canvas.scale(40, 40)
    assert len(canvas.label_items) == 40
    for plot in project.all_plots():
        label = canvas.label_items[plot.uid]
        assert label.isVisible() and label.display_text == label.text() == str(plot.number)
        _check_center(canvas, plot.uid)
    canvas.scale(0.1, 0.1)
    assert all(not label.isVisible() for label in canvas.label_items.values())
    canvas.scale(10, 10)
    for uid, label in canvas.label_items.items():
        assert label.isVisible()
        _check_center(canvas, uid)


def test_example_numbers_fit_narrow_map_and_recentre_after_zoom(canvas):
    # The 1024 x 700 desktop has 421 px left for the map, about 19 px per plot.
    canvas.resize(421, 470)
    canvas.refresh(example_project())
    canvas.fit_all()
    assert len(canvas.label_items) == 40
    for factor in (1, 2, 0.5):
        canvas.scale(factor, factor)
        for uid, label in canvas.label_items.items():
            assert label.isVisible() and label.display_text == label.text()
            _check_center(canvas, uid)


def test_material_label_keeps_tooltip_and_passes_click_to_plot(canvas):
    project = _project(rows=1)
    canvas.refresh(project)
    canvas.label_mode = "材料"
    canvas.update_labels(project)
    region = project.regions[0]
    plot = region.plots[5]
    name = "自交系材料长名称-001" * 5
    plot.material = {"name": name}
    canvas.update_region_appearance(project, region)
    canvas.scale(56, 56)
    item = canvas.plot_items[plot.uid]
    label = canvas.label_items[plot.uid]
    assert label.text() == name and label.display_text.endswith("…")
    assert name in label.toolTip() == item.toolTip()
    assert label.acceptedMouseButtons() == Qt.NoButton
    _check_center(canvas, plot.uid)
    center = item.polygon().boundingRect().center()
    canvas.centerOn(center)
    QTest.mouseClick(canvas.viewport(), Qt.LeftButton, pos=canvas.mapFromScene(center))
    assert item.isSelected()
    # A cosmetic outline must not extend the hit area into its neighbour.
    item.setSelected(False)
    QTest.mouseClick(canvas.viewport(), Qt.LeftButton, pos=canvas.mapFromScene(center) - QPoint(0, 10))
    assert item.isSelected()
    canvas.label_mode = "编号"
    canvas.update_labels(project)
    assert label.display_text == str(plot.number)
    _check_center(canvas, plot.uid)


def test_mode_chip_stays_in_view_when_drawing_after_pan(canvas, qapp):
    canvas.refresh(example_project())
    canvas.fit_all()
    canvas.scale(3, 3)
    canvas.set_mode("道路")
    for bar in (canvas.verticalScrollBar(), canvas.horizontalScrollBar()):
        assert bar.maximum() > bar.minimum()
        bar.setValue(bar.maximum())
    QTest.mouseClick(canvas.viewport(), Qt.LeftButton, pos=canvas.viewport().rect().center())
    qapp.processEvents()
    chip = canvas.mode_chip
    assert chip.isVisible() and "已点 1 点" in chip.text()
    assert chip.mapTo(canvas, QPoint()) == QPoint(10, 10)
    assert chip.testAttribute(Qt.WA_TransparentForMouseEvents)


def test_scale_bar_tracks_metric_view_and_hides_for_uncalibrated_image(canvas, qapp):
    project = _project()
    canvas.refresh(project)
    canvas.fit_all()
    bar = canvas.scale_bar
    for factor in (1.0, 2.5, 0.05):
        canvas.scale(factor, factor)
        assert bar.isVisible() and bar.testAttribute(Qt.WA_TransparentForMouseEvents)
        assert 0 < bar.pixels <= 70
        assert bar.pixels == pytest.approx(bar.length_m * canvas.transform().m11())
    qapp.processEvents()
    view = canvas.viewport()
    # On Cocoa, QTest.mouseMove(QWidget) warps the system cursor asynchronously.
    # It produces no event at all if the pointer is already on the target pixel.
    def move_to(point):
        event = QMouseEvent(
            QEvent.MouseMove, QPointF(point), QPointF(view.mapToGlobal(point)),
            Qt.NoButton, Qt.NoButton, Qt.NoModifier,
        )
        qapp.sendEvent(view, event)

    move_to(view.mapFrom(canvas, bar.geometry().center()))
    assert not bar.isVisible()
    move_to(view.rect().center())
    assert bar.isVisible()
    canvas.refresh(Project(image={"path": "raw.png"}, scale_ready=False))
    assert not bar.isVisible()
    canvas.refresh(Project())
    assert not bar.isVisible()
