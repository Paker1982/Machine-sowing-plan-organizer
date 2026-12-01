from pathlib import Path
import json

import pytest
from PySide6.QtCore import Qt,QPointF
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QMessageBox,QDialog
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.dialogs import LegacyDialog
from machine_sow.planning.models import Project,Region,LayoutParameters
from machine_sow.planning.geometry import generate_layout,apply_layout


@pytest.fixture
def window(qtbot,monkeypatch):
    w=MainWindow();qtbot.addWidget(w)
    monkeypatch.setattr(QMessageBox,"warning",lambda *a:pytest.fail(str(a[-1])))
    monkeypatch.setattr(QMessageBox,"question",lambda *a:QMessageBox.Yes)
    w.project.boundary=box(0,0,20,10).wkt
    r=Region("A",w.project.boundary,parameters=LayoutParameters(5,.5,2),machine_spacing=.5)
    w.project.regions=[r];w.selected_uid=r.uid;w.refresh(True)
    yield w
    w.dirty=False;w.pending=False
    if w.thread:w.worker.cancelled.set();w.thread.quit();w.thread.wait(5000)


def test_native_calculate_table_selection_and_undo(window,qtbot):
    window.calculate()
    qtbot.waitUntil(lambda:window.thread is None,timeout=15000)
    assert len(window.project.all_plots())==40
    assert window.table.rowCount()==40
    assert "80" in window.summary.text()
    window.table.selectRow(3)
    assert window.canvas.plot_items[window.table.item(3,7).text()].isSelected()
    window.undo()
    assert len(window.project.all_plots())==0
    window.redo()
    assert len(window.project.all_plots())==40


def test_plot_changes_are_pending_until_applied(window):
    window.inputs["row_length"].setValue(6)
    assert window.pending
    assert window.project.regions[0].parameters.row_length==5
    assert window.apply_parameters()
    assert window.project.regions[0].parameters.row_length==6


def test_export_image_contains_actual_geometry(window,tmp_path):
    r,c=generate_layout(window.project,window.selected_uid);apply_layout(window.project,r,c);window.refresh()
    window.render_map(tmp_path/"plot.png",tmp_path/"plot.pdf")
    image=QImage(str(tmp_path/"plot.png"))
    assert not image.isNull()
    nonwhite=sum(image.pixelColor(x,y).green()<240 for x in range(100,1700,20) for y in range(150,1000,20))
    assert nonwhite>500, "导出图正文不能为空白"
    assert (tmp_path/"plot.pdf").stat().st_size>5000


def test_canvas_draw_finishes_actual_polygon(window,qtbot):
    canvas=window.canvas
    canvas.set_mode("禁种区")
    canvas.points=[[5,2],[6,2],[6,3],[5,3]]
    canvas.finish()
    assert len(window.project.exclusions)==1
    assert window.project.exclusions[0]["kind"]=="禁种区"


def test_native_legacy_mode_still_uses_nine_sheet_contract(qtbot,tmp_path):
    dialog=LegacyDialog();qtbot.addWidget(dialog)
    dialog.length.setValue(3);dialog.width.setValue(5)
    assert dialog.generate()
    assert dialog.result.machine_matrix[0][4]=="3-2-1"
    from machine_sow.excel_io import save_workbook
    from openpyxl import load_workbook
    wb=load_workbook(save_workbook(dialog.result,tmp_path/"old.xlsx"))
    assert len(wb.sheetnames)==9


def test_region_switch_applies_only_previous_regions_pending_parameters(window):
    window.project.boundary=box(0,0,40,10).wkt
    b=Region("B",box(20,0,40,10).wkt,parameters=LayoutParameters(3,.6,4),machine_spacing=.6)
    window.project.regions.append(b);window.refresh()
    window.inputs["row_length"].setValue(7)
    window.regions.setCurrentRow(1)
    assert window.project.regions[0].parameters.row_length==7
    assert window.region().uid==b.uid
    assert window.inputs["row_length"].value()==3


def test_image_overlay_respects_pixel_to_world_orientation(window,tmp_path):
    from PySide6.QtGui import QColor
    from machine_sow.planning.imagery import inspect_image
    image=QImage(100,100,QImage.Format_RGB32)
    for y in range(100):
        for x in range(100):image.setPixelColor(x,y,QColor("red" if y<50 else "green"))
    source=tmp_path/"底图.png";image.save(str(source))
    reference=inspect_image(str(source));reference["transform"]=[.2,0,0,0,-.1,10]
    window.project.image=reference;window.project.scale_ready=True
    window.render_map(tmp_path/"image.png",tmp_path/"image.pdf")
    result=QImage(str(tmp_path/"image.png"))
    top=result.pixelColor(900,350);bottom=result.pixelColor(900,800)
    assert top.red()>200 and top.green()<30
    assert bottom.green()>80 and bottom.red()<30


def test_background_completion_returns_to_gui_thread(window,qtbot,qapp):
    from PySide6.QtCore import QThread
    observed=[]
    def work(stop):
        return QThread.currentThread() == qapp.thread()
    def done(worker_was_gui):
        observed.append((worker_was_gui,QThread.currentThread() == qapp.thread(),window.progress is None))
    window.run_task("线程验收",work,done)
    qtbot.waitUntil(lambda:bool(observed) and window.thread is None,timeout=10000)
    assert observed == [(False,True,True)], "耗时工作在后台；界面更新和完成提示必须在主线程且进度框已关闭"


def test_background_error_returns_to_gui_thread(window,qtbot,qapp,monkeypatch):
    from PySide6.QtCore import QThread
    observed=[]
    def fail(stop):
        raise ValueError("验收错误")
    monkeypatch.setattr(window,"error",lambda message:observed.append((message,QThread.currentThread()==qapp.thread(),window.progress is None)))
    window.run_task("错误验收",fail,lambda _:pytest.fail("失败任务不能执行成功回调"))
    qtbot.waitUntil(lambda:bool(observed) and window.thread is None,timeout=10000)
    assert observed == [("验收错误",True,True)]


def test_background_completion_can_open_responsive_modal(window,qtbot):
    from PySide6.QtCore import QTimer
    observed=[]
    def done(result):
        dialog=QDialog(window)
        QTimer.singleShot(20,dialog.accept)
        observed.append(dialog.exec())
    window.run_task("完成提示验收",lambda stop:42,done)
    qtbot.waitUntil(lambda:bool(observed) and window.thread is None,timeout=10000)
    assert observed == [QDialog.Accepted]


def test_scrolling_parameters_does_not_change_agronomic_values(window,qapp):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QWheelEvent
    controls=[window.inputs['offset_x'],window.inputs['rows_per_plot'],window.ports]
    for control in controls:
        before=control.currentIndex() if hasattr(control,'currentIndex') else control.value()
        event=QWheelEvent(QPointF(5,5),QPointF(control.mapToGlobal(QPoint(5,5))),QPoint(),QPoint(0,120),Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
        qapp.sendEvent(control,event)
        after=control.currentIndex() if hasattr(control,'currentIndex') else control.value()
        assert after==before
        assert not event.isAccepted(), '滚轮应留给父级滚动面板处理'
    assert not window.pending


@pytest.mark.parametrize("size",[(1440,920),(1280,800)])
def test_long_real_crs_does_not_expand_parameter_panel(window,qtbot,size):
    from PySide6.QtWidgets import QPushButton
    definition=(Path(__file__).parent/'fixtures/real_map_bound_crs.wkt').read_text(encoding='utf-8')
    window.project.crs=definition;window.project.coordinate_source="GeoTIFF 地理元数据（绝对精度未核验）"
    window.refresh();window.resize(*size);window.show()
    for section in (window.workflow.step_field,window.workflow.step_params,window.workflow.step_material,window.workflow.step_export):section.expand(True)
    qtbot.wait(100)
    scroll=window.parameter_scroll
    assert scroll.widget().width()<=scroll.viewport().width()
    assert scroll.horizontalScrollBar().maximum()==0
    for button in scroll.findChildren(QPushButton):
        if button.isHidden():continue  # shown only after a failed import
        center=button.mapTo(scroll.widget(),button.rect().center())
        assert 0<=center.x()<scroll.viewport().width(),button.text()
    assert len(window.coordinate_label.text())<220
    assert window.project.crs==definition


def test_coordinate_details_exposes_exact_definition_without_editing(window,qtbot,monkeypatch):
    from PySide6.QtWidgets import QPlainTextEdit,QPushButton
    definition=(Path(__file__).parent/'fixtures/real_map_bound_crs.wkt').read_text(encoding='utf-8')
    window.project.crs=definition;before=window.project.to_dict();seen=[]
    def inspect(dialog):
        editor=dialog.findChild(QPlainTextEdit)
        assert editor.isReadOnly() and definition in editor.toPlainText()
        assert any(b.text()=="复制全部详情" for b in dialog.findChildren(QPushButton))
        seen.append(True)
        return QDialog.Rejected
    monkeypatch.setattr(QDialog,'exec',inspect)
    window.coordinate_details()
    assert seen and window.project.to_dict()==before


def test_long_coordinate_caption_fits_png_and_landscape_pdf(window,tmp_path):
    import re
    from PySide6.QtGui import QFontDatabase
    font=Path('C:/Windows/Fonts/msyh.ttc')
    if font.exists():QFontDatabase.addApplicationFont(str(font))
    definition=(Path(__file__).parent/'fixtures/real_map_bound_crs.wkt').read_text(encoding='utf-8')
    window.project.crs=definition;window.project.coordinate_source="控制点仿射配准；拟合残差不等于独立精度；仅三个点，缺少独立检核"
    before=window.project.to_dict()
    layout=window.render_map(tmp_path/'map.png',tmp_path/'map.pdf')
    assert len(layout['coordinate_text'])<220 and definition not in layout['coordinate_text']
    for bounds in layout['header_bounds']:
        assert bounds.left()>=25 and bounds.right()<=1775.1
        assert bounds.bottom()<layout['map_bounds'].top()
    media=re.search(rb'/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)',(tmp_path/'map.pdf').read_bytes())
    assert media and float(media[3])>float(media[4]),'PDF 应为横向页面'
    assert window.project.to_dict()==before


def test_labels_and_material_refresh_reuse_geometry_and_keep_tables_in_sync(window):
    region, changes = generate_layout(window.project, window.selected_uid)
    apply_layout(window.project, region, changes)
    window.refresh()
    plot = region.plots[-1]
    item = window.canvas.plot_items[plot.uid]
    label = window.canvas.label_items[plot.uid]
    count = len(window.canvas.scene().items())
    window.label_choice.setCurrentText("材料")
    assert label.text() == "空位"

    plot.material = {"name": "0007", "material_id": "007", "entry_uid": "entry"}
    window.refresh(layout_changed=False, appearance_region=region)
    assert item is window.canvas.plot_items[plot.uid]
    assert label.text() == "0007" and "0007" in item.toolTip()
    assert len(window.canvas.scene().items()) == count
    item.setSelected(True)
    row = window.table.currentRow()
    assert window.table.item(row, 7).text() == plot.uid
    assert window.table.item(row, 3).text() == "0007"

    window.preview_events()
    model = window.events.model()
    headers = [model.headerData(i, Qt.Horizontal) for i in range(model.columnCount())]
    assert window.events.rowCount() == 80 and "材料ID" in headers
    values = [window.events.item(i, headers.index("材料ID")).text() for i in range(80)]
    assert "007" in values and "" in values
    window.refresh(layout_changed=False)
    assert model.rowCount() == 0
    assert headers == [model.headerData(i, Qt.Horizontal) for i in range(model.columnCount())]


@pytest.mark.parametrize("change", ["zoom", "new_project", "calibration", "image"])
def test_tile_read_uses_only_latest_view_on_gui_thread(window, qtbot, monkeypatch, qapp, change):
    import threading
    import numpy as np
    from PySide6.QtCore import QThread
    from machine_sow.planning import geometry_actions

    first_started = threading.Event()
    release = threading.Event()
    reads, applied = [], []
    window.project.image = {"path": "image.tif", "sha256": "first", "transform": [1, 0, 0, 0, -1, 0]}

    def read(reference, bounds, max_size):
        reads.append((bounds, QThread.currentThread() is qapp.thread()))
        if len(reads) == 1:
            first_started.set()
            if not release.wait(5):
                raise ValueError("test reader timed out")
        return np.full((2, 2, 4), len(reads), dtype="uint8"), reference["transform"]

    def apply(pixels, transform, tile):
        applied.append((int(pixels[0, 0, 0]), QThread.currentThread() is qapp.thread()))

    monkeypatch.setattr(geometry_actions, "read_preview", read)
    monkeypatch.setattr(window.canvas, "set_image", apply)
    window.reload_tile()
    try:
        qtbot.waitUntil(first_started.is_set)
        if change == "new_project":
            window.project = Project(image=dict(window.project.image))
        elif change == "calibration":
            window.project.image = dict(window.project.image, transform=[2, 0, 0, 0, -2, 0])
        elif change == "image":
            window.project.image = dict(window.project.image, sha256="replacement")
        else:
            for _ in range(3):
                window.canvas.scale(1.25, 1.25)
                window.schedule_tile()
            window.tile_timer.stop()
            window.reload_tile()
    finally:
        release.set()
    qtbot.waitUntil(lambda: window._tile_request is None)
    if change == "new_project":
        assert len(reads) == 1 and not applied
    else:
        assert len(reads) == 2 and applied == [(2, True)]
        if change == "zoom":
            assert reads[0][0] != reads[1][0]
    assert all(not in_gui for _, in_gui in reads)


def test_export_cancel_after_coordinate_file_keeps_project_unpublished(window, qtbot, tmp_path, monkeypatch):
    from threading import Event
    from PySide6.QtWidgets import QFileDialog, QPushButton
    from machine_sow.planning import file_actions
    from machine_sow.planning.store import ProjectStore

    region, changes = generate_layout(window.project, window.selected_uid)
    apply_layout(window.project, region, changes)
    window.refresh()
    window.store = ProjectStore(tmp_path / "草稿.sqlite")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(tmp_path))
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.Ok)
    monkeypatch.setattr(window, "error", lambda message: None)

    coordinates_written = Event()
    resume_worker = Event()
    write_coordinates = file_actions.export_coordinates

    def pause_after_writing(*args, **kwargs):
        write_coordinates(*args, **kwargs)
        coordinates_written.set()
        assert resume_worker.wait(10)

    monkeypatch.setattr(file_actions, "export_coordinates", pause_after_writing)
    window.export_results()
    try:
        qtbot.waitUntil(coordinates_written.is_set, timeout=5000)
        window.progress.findChild(QPushButton).click()
        assert window.worker.cancelled.is_set()
    finally:
        resume_worker.set()
    qtbot.waitUntil(lambda: window.thread is None, timeout=5000)
    assert not list(tmp_path.rglob("导出完成.txt"))
    assert not window.project.published
    assert not window.store.load().published


@pytest.mark.parametrize("operation", ["save", "save_as", "save_as_old_path_unavailable", "legacy_first_save"])
def test_inflight_tile_survives_project_save(window, qtbot, monkeypatch, tmp_path, operation):
    from threading import Event
    import numpy as np
    from PySide6.QtWidgets import QFileDialog
    from machine_sow.planning import geometry_actions
    from machine_sow.planning.store import ProjectStore

    original = tmp_path / "original.tif"
    original.write_bytes(b"same raster content")
    window.project.image = {"path": str(original), "transform": [1, 0, 0, 0, -1, 0]}
    window.store = ProjectStore(tmp_path / "source.sqlite")
    if operation != "legacy_first_save":
        window.store.save(window.project)
        window.project = window.store.load()
    previous_image = window.project.image
    reads, applied = [], []
    started, resume = Event(), Event()

    def read(reference, bounds, max_size):
        reads.append(reference["path"])
        started.set()
        assert resume.wait(5)
        if operation == "save_as_old_path_unavailable" and len(reads) == 1:
            raise OSError("previous attachment is unavailable")
        assert Path(reference["path"]).read_bytes() == b"same raster content"
        return np.full((2, 2, 4), len(reads), dtype="uint8"), reference["transform"]

    monkeypatch.setattr(geometry_actions, "read_preview", read)
    monkeypatch.setattr(window.canvas, "set_image", lambda pixels, affine, tile: applied.append(int(pixels[0, 0, 0])))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "copy.sqlite"), ""))
    window.reload_tile()
    try:
        qtbot.waitUntil(started.is_set)
        save_as = operation in ("save_as", "save_as_old_path_unavailable")
        save = window.save_as if save_as else window.save
        assert save()
        assert window.project.image is not previous_image
        if save_as:
            assert window.project.image["path"] != previous_image["path"]
        if operation == "legacy_first_save":
            assert "sha256" not in previous_image and window.project.image["sha256"]
    finally:
        resume.set()
    qtbot.waitUntil(lambda: window._tile_request is None)
    expected_reads = 2 if operation in ("legacy_first_save", "save_as_old_path_unavailable") else 1
    assert len(reads) == expected_reads and applied == [expected_reads]
