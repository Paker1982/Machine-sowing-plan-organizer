"""A finished export must agree with its frozen snapshot, even after retry."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook
from PySide6.QtWidgets import QFileDialog, QMessageBox
from shapely.geometry import box

from machine_sow.excel_io import save_workbook
from machine_sow.plan import generate_plan
from machine_sow.planning import map_render
from machine_sow.planning.app import MainWindow
from machine_sow.planning.export import export_coordinates, export_workbook
from machine_sow.planning.geometry import Cancelled, apply_layout, generate_layout
from machine_sow.planning.models import LayoutParameters, Project, Region
from machine_sow.planning.store import ProjectStore


@pytest.fixture
def project():
    p = Project(boundary=box(0, 0, 20, 10).wkt)
    region = Region("A", p.boundary, parameters=LayoutParameters(5, 0.5, 2), machine_spacing=0.5)
    p.regions = [region]
    apply_layout(p, *generate_layout(p, region.uid))
    return p


@pytest.fixture
def editor(project, tmp_path, monkeypatch, qtbot):
    w = MainWindow()

    def discard(widget):
        widget.dirty = widget.pending = False

    qtbot.addWidget(w, before_close_func=discard)
    w.project = project
    w.store = ProjectStore(tmp_path / "test.sqlite")
    w.refresh()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(tmp_path))
    monkeypatch.setattr(QMessageBox, "information", lambda *a: QMessageBox.Ok)
    w.errors = []
    monkeypatch.setattr(w, "error", lambda text: w.errors.append(str(text)))
    yield w
    w.dirty = w.pending = False
    w.store.close()


def test_frozen_copy_matches_on_disk_json_and_repeat_exports(editor, tmp_path, qtbot):
    for _ in range(2):
        editor.export_results()
        qtbot.waitUntil(lambda: editor.thread is None)
        assert not editor.errors
    folders = list(tmp_path.glob("机播结果_*"))
    assert len(folders) == 2
    saved = editor.store.load().to_dict()
    assert saved["published"] and len(saved["history"]) == 1
    for folder in folders:
        assert len(list(folder.iterdir())) == 6
        assert (folder / "导出完成.txt").is_file()
        assert json.loads((folder / "项目快照.json").read_text(encoding="utf-8")) == saved
    with closing(sqlite3.connect(editor.store.path)) as db:
        assert [json.loads(row[0]) for row in db.execute("select data from snapshots")] == [saved]


@pytest.mark.parametrize("failure", ["pdf", "store", "marker"])
def test_partial_export_stays_a_draft(editor, tmp_path, qtbot, monkeypatch, failure):
    if failure == "pdf":
        monkeypatch.setattr(map_render, "_write_pdf", lambda image, path: path.write_bytes(b"partial"))
    elif failure == "store":
        save = editor.store.save

        def fail_frozen(snapshot):
            if snapshot.published:
                raise ValueError("写入失败")
            save(snapshot)

        monkeypatch.setattr(editor.store, "save", fail_frozen)
    else:
        write = Path.write_text

        def fail_marker(path, *args, **kwargs):
            if path.name == "导出完成.txt":
                raise OSError("磁盘已满")
            return write(path, *args, **kwargs)

        monkeypatch.setattr(Path, "write_text", fail_marker)
    editor.export_results()
    qtbot.waitUntil(lambda: editor.thread is None)
    assert editor.errors
    assert not editor.project.published and not editor.store.load().published
    assert not list(tmp_path.rglob("导出完成.txt"))
    assert not list(tmp_path.rglob(".machine-sow-*"))


def test_background_result_cannot_publish_over_new_edit(editor, monkeypatch, tmp_path):
    def simulate_edit(title, worker, done):
        folder = worker(lambda: False)
        editor.checkpoint()
        editor.project.name = "新修改"
        done(folder)

    monkeypatch.setattr(editor, "run_task", simulate_edit)
    editor.export_results()
    assert editor.errors and editor.dirty and editor.project.name == "新修改"
    assert not editor.store.load().published
    assert not list(tmp_path.rglob("导出完成.txt"))


def test_coordinates_cancel_preserves_old_file(project, tmp_path):
    target = tmp_path / "coords.csv"
    target.write_bytes(b"original")
    checks = iter([False, True])
    with pytest.raises(Cancelled):
        export_coordinates(project, target, lambda: next(checks))
    assert target.read_bytes() == b"original"


def test_dynamic_headers_remain_literal(project, tmp_path):
    project.unassigned = [{"=1+1": "=2+2", "#N/A": "#REF!"}]
    with closing(load_workbook(export_workbook(project, tmp_path / "native.xlsx"))) as wb:
        assert [(cell.value, cell.data_type) for row in wb["未安排材料"] for cell in row] == [
            ("=1+1", "s"),
            ("#N/A", "s"),
            ("=2+2", "s"),
            ("#REF!", "s"),
        ]


def legacy(materials):
    return generate_plan(
        length=1,
        width=2,
        field_start="左上",
        machine_start="左上",
        material_df=pd.DataFrame({"材料": materials}),
        material_name_col="材料",
        material_mode="sequential",
    )


def test_legacy_values_are_literals_even_in_unassigned_and_report(tmp_path):
    result = legacy(["=1+1", "#REF!", "=2+2"])
    with closing(load_workbook(save_workbook(result, tmp_path / "legacy.xlsx"))) as wb:
        assert wb["材料地图"]["B2"].value == "=1+1"
        assert wb["材料地图"]["C2"].value == "#REF!"
        assert wb["未安排材料"]["D2"].value == "=2+2"
        assert all(cell.data_type not in ("f", "e") for sheet in wb for row in sheet for cell in row)


def test_failed_legacy_write_keeps_original(tmp_path, monkeypatch):
    path = tmp_path / "original.xlsx"
    path.write_bytes(b"previous")

    def fail(workbook, path):
        Path(path).write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(Workbook, "save", fail)
    with pytest.raises(OSError, match="disk full"):
        save_workbook(legacy(["A"]), path)
    assert path.read_bytes() == b"previous"


@pytest.mark.parametrize("native", [True, False])
def test_excel_never_silently_truncates_materials(tmp_path, project, native):
    path = tmp_path / "long.xlsx"
    value = "材" * 32768
    with pytest.raises(ValueError, match="32767"):
        if native:
            project.unassigned = [{"备注": value}]
            export_workbook(project, path)
        else:
            save_workbook(legacy([value]), path)
    assert not path.exists()


@pytest.mark.parametrize("same_name", [True, False])
def test_legacy_output_cannot_replace_material_input(tmp_path, same_name):
    material = tmp_path / "材料.xlsx"
    material.write_bytes(b"source")
    output = material
    if not same_name:
        output = tmp_path / "link.xlsx"
        output.hardlink_to(material)
    with pytest.raises(ValueError, match="不能覆盖原材料清单"):
        save_workbook(legacy(["甲", "乙"]), output, material_source=material)
    assert output.read_bytes() == material.read_bytes() == b"source"


def test_legacy_error_removes_old_table(qtbot, monkeypatch):
    from machine_sow.planning.dialogs import LegacyDialog

    view = LegacyDialog()
    qtbot.addWidget(view)
    assert view.generate() and view.table.rowCount()
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: QMessageBox.Ok)
    view.material_mode.setCurrentIndex(1)
    assert not view.generate()
    assert view.table.rowCount() == 0
