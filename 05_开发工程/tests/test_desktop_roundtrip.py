"""Run real window commands with file choosers and confirmations supplied by tests."""

from contextlib import closing
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.dialogs import ImportDialog, LegacyDialog


@pytest.fixture
def window(qtbot, monkeypatch):
    w = MainWindow()

    def discard(widget):
        widget.dirty = widget.pending = False

    qtbot.addWidget(w, before_close_func=discard)
    w.errors = []
    monkeypatch.setattr(w, "error", lambda text: w.errors.append(str(text)))
    monkeypatch.setattr(QMessageBox, "information", lambda *a: QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("田块 A", True))
    return w


def _rectangle(w, monkeypatch, qtbot):
    dimensions = iter([20, 10])
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *a: (next(dimensions), True))
    w.rectangle()
    w.region_from_field()
    w.inputs["row_length"].setValue(5)
    w.inputs["row_spacing"].setValue(0.5)
    w.spacing.setValue(0.5)
    w.calculate()
    qtbot.waitUntil(lambda: w.thread is None)
    assert not w.errors and len(w.region().plots) == 40


def test_rectangle_allocate_preview_export_package_and_reopen(window, monkeypatch, qtbot, tmp_path):
    w = window
    w.new_project()
    _rectangle(w, monkeypatch, qtbot)
    source = tmp_path / "有前导零.csv"
    source.write_text(
        "材料名称,材料编号\n" + "".join(f"材料{i},{i:06d}\n" for i in range(1, 41)), encoding="utf-8"
    )
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(source), ""))
    monkeypatch.setattr(ImportDialog, "exec", lambda self: QDialog.Accepted)
    w.import_material()
    assert not w.errors and w.region().plots[0].material["material_id"] == "000001"
    w.preview_events()
    assert w.events.rowCount() == 80
    assert {e["状态"] for e in w.events.rows.records} == {"播种"}
    project, package = tmp_path / "A.sqlite", tmp_path / "交付.zip"
    paths = iter([project, package])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(next(paths)), ""))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(tmp_path))
    w.export_results()
    qtbot.waitUntil(lambda: w.thread is None)
    assert not w.errors and w.project.published
    w.portable()
    assert not w.errors
    extracted = tmp_path / "copy"
    with ZipFile(package) as archive:
        assert archive.testzip() is None
        archive.extractall(extracted)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(extracted / "A.sqlite"), ""))
    w.open_project()
    assert w.store.path == (extracted / "A.sqlite").resolve() and w.project.published
    assert [p.material["material_id"] for p in sorted(w.region().plots, key=lambda p: p.number)] == [
        f"{i:06d}" for i in range(1, 41)
    ]
    assert not w.undo_stack and not w.errors


def test_road_node_edit_delete_lock_and_recalculate(window, monkeypatch, qtbot):
    w = window
    _rectangle(w, monkeypatch, qtbot)
    w.accept_polygon("道路", list(box(5, 0, 10, 10).exterior.coords))
    road = w.project.exclusions[0]["uid"]
    w.calculate()
    qtbot.waitUntil(lambda: w.thread is None)
    assert len(w.region().plots) == 30
    w.lock_region(True)
    w.accept_edit(road, list(box(5, 0, 15, 10).exterior.coords))
    assert "锁定" in w.errors.pop() and not w.region().stale
    w.lock_region(False)
    w.exclusions.setCurrentRow(0)
    w.edit_exclusion()
    w.accept_edit(road, list(box(5, 0, 15, 10).exterior.coords))
    assert w.region().stale
    w.calculate()
    qtbot.waitUntil(lambda: w.thread is None)
    assert len(w.region().plots) == 20
    w.exclusions.setCurrentRow(0)
    w.delete_exclusion()
    assert not w.project.exclusions and w.region().stale
    w.calculate()
    qtbot.waitUntil(lambda: w.thread is None)
    assert len(w.region().plots) == 40 and not w.errors


def test_plain_image_calibration_preserves_field_and_can_relocate(window, monkeypatch, qtbot, tmp_path):
    w = window
    image = QImage(100, 50, QImage.Format_RGB32)
    image.fill(0xFF119922)
    path = tmp_path / "image.png"
    assert image.save(str(path))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    w.load_image()
    qtbot.waitUntil(lambda: w.thread is None)
    assert not w.errors and not w.project.scale_ready
    w.accept_polygon("field", list(box(0, -50, 100, 0).exterior.coords))
    w.region_from_field()
    values = iter([20, 0])
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *a: (next(values), True))
    w.accept_pair("scale", [(0, 0), (100, 0)])
    assert w.project.scale_ready and w.region().stale
    from shapely import from_wkt

    assert from_wkt(w.project.boundary).area == pytest.approx(200)
    new_path = path.rename(tmp_path / "原图.png")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(new_path), ""))
    w.relocate_image()
    assert not w.errors and w.project.image["path"] == str(new_path)


def test_legacy_dialog_reads_materials_and_recomputes_before_export(qtbot, tmp_path, monkeypatch):
    dialog = LegacyDialog()
    qtbot.addWidget(dialog)
    source = tmp_path / "sample.csv"
    source.write_text("田间编号,材料名称\n2,002\n1,001\n", encoding="utf-8")
    output = tmp_path / "output.xlsx"
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(source), ""))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(output), ""))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: pytest.fail(str(a[-1])))
    dialog.import_material()
    dialog.length.setValue(1)
    dialog.width.setValue(2)
    assert dialog.generate()
    dialog.material_mode.setCurrentIndex(2)
    dialog.export()
    with closing(load_workbook(output, read_only=True)) as wb:
        assert wb["材料地图"]["B2"].value == "001" and wb["材料地图"]["C2"].value == "002"
