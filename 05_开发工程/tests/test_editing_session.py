"""Version boundaries, pending form edits and geometry commands in the desktop UI."""

import pytest
from PySide6.QtWidgets import QInputDialog, QMessageBox
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.geometry import apply_layout, generate_layout
from machine_sow.planning.models import LayoutParameters, Region
from machine_sow.planning.store import ProjectStore


@pytest.fixture
def window(qtbot, monkeypatch):
    w = MainWindow()

    def discard(widget):
        widget.dirty = widget.pending = False

    qtbot.addWidget(w, before_close_func=discard)
    w.errors = []
    monkeypatch.setattr(w, "error", lambda text: w.errors.append(str(text)))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    w.project.boundary = box(0, 0, 40, 10).wkt
    r = Region("A", box(0, 0, 20, 10).wkt, parameters=LayoutParameters(5, 0.5, 2), machine_spacing=0.5)
    w.project.regions = [r]
    apply_layout(w.project, *generate_layout(w.project, r.uid))
    w.refresh()
    yield w
    w.dirty = w.pending = False
    if w.store:
        w.store.close()


def test_invalid_new_region_keeps_editor_identity(window, monkeypatch):
    current = window.region()
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("B", True))
    window.accept_polygon("region", list(box(2, 2, 10, 8).exterior.coords))
    assert window.errors and "重叠" in window.errors[0]
    assert window.region() is current and window.regions.currentRow() == 0
    assert not window.undo_stack and not window.dirty


def test_new_region_applies_pending_values_to_original_region(window, monkeypatch):
    window.inputs["row_length"].setValue(6)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("B", True))
    window.accept_polygon("region", list(box(20, 0, 40, 10).exterior.coords))
    assert not window.errors and window.region().name == "B"
    assert window.project.regions[0].parameters.row_length == 6
    assert window.project.regions[0].stale
    assert window.inputs["row_length"].value() == 0


def test_pending_rename_and_undo_do_not_drop_unrelated_edits(window, monkeypatch):
    window.inputs["row_length"].setValue(6)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("新分区", True))
    window.rename_region()
    assert window.pending and window.inputs["row_length"].value() == 6
    window.undo()
    assert not window.pending and window.inputs["row_length"].value() == 5
    assert window.region().name == "新分区"
    window.undo()
    assert window.region().name == "A"


def test_pending_change_invalidates_previous_sowing_preview(window):
    window.preview_events()
    assert window.events.rowCount() == 80
    assert "缺种/预留 80" in window.workflow.step_export.note.text()
    window.ports.setCurrentText("4")
    assert window.pending and not window.events.rowCount()


def test_changing_only_machine_start_does_not_round_unedited_dimensions(window):
    r = window.region()
    r.parameters.row_length = 4.99999
    r.machine_spacing = r.parameters.row_spacing = 0.50001
    window.refresh()
    window.machine_start.setCurrentText("右上")
    assert window.apply_parameters()
    assert r.parameters.row_length == 4.99999
    assert r.machine_spacing == r.parameters.row_spacing == 0.50001
    assert not r.stale


def test_locked_commands_cannot_change_parameters_or_block_override(window, monkeypatch):
    window.project.templates["模板"] = {"row_length": 9}
    window.lock_region(True)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **k: (a[3][-1], True))
    window.load_template()
    window.accept_pair("direction", [(0, 0), (0, 10)])
    window.block_start()
    assert len(window.errors) == 3 and all("锁" in message for message in window.errors)
    assert not window.pending
    assert window.inputs["row_length"].value() == 5
    assert not window.region().block_starts


def test_delete_does_not_reuse_retired_numbers(window, monkeypatch):
    r = window.region()
    plot = r.plots[-1]
    plot.material = {"entry_uid": "entry", "name": "001"}
    window.delete_region()
    assert window.project.unassigned[0]["removed_plot_number"] == plot.number
    assert window.project.unassigned[0]["removed_plot_uid"] == plot.uid
    assert not window.locked.isEnabled()
    assert not window.inputs["row_length"].isEnabled()
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("B", True))
    window.accept_polygon("region", list(box(20, 0, 40, 10).exterior.coords))
    window.region().parameters = LayoutParameters(5, 0.5, 2)
    apply_layout(window.project, *generate_layout(window.project, window.selected_uid))
    assert min(p.number for p in window.project.all_plots()) == 41


def test_redo_after_publishing_undo_creates_new_revision(window, tmp_path):
    window.store = ProjectStore(tmp_path / "history.sqlite")
    window.checkpoint()
    window.project.name = "第二套方案"
    window.undo()
    window.project.published = True
    assert window.save()
    window.redo()
    assert window.project.name == "第二套方案"
    assert window.project.revision == 2 and not window.project.published
    window.project.published = True
    assert window.save()
    assert not window.errors


def test_invalid_open_keeps_active_project_and_undo_history(window, tmp_path):
    window.store = ProjectStore(tmp_path / "active.sqlite")
    assert window.save()
    window.checkpoint()
    editing, store = window.project, window.store
    with ProjectStore(tmp_path / "invalid.sqlite") as invalid:
        bad = editing.clone()
        bad.regions[0].plots[0].geometry = "invalid geometry"
        invalid.save(bad)
    window.open_path(invalid.path)
    assert window.errors
    assert window.project is editing and window.store is store and not store.lock.closed
    assert window.dirty and window.undo_stack and not window.loading
    assert window.table.rowCount() == 40


def test_confirmation_warns_about_cleared_plots_and_unassigned_rows(window):
    from machine_sow.planning.region_actions import allocation_message

    region = window.region()
    for plot in region.plots[:3]:
        plot.material = {"name": "原材料"}
    text = allocation_message(
        region, {"assignments": {region.plots[0].uid: {}}, "unassigned": [{"reason": "重复小区编号"}]}
    )
    assert "替换已有材料 1 个" in text
    assert "清空原分配 2 个" in text
    assert "编号为 2、3" in text
    assert "重复小区编号 1 条" in text


def test_invalid_open_preserves_pending_form(window, tmp_path):
    window.inputs["row_length"].setValue(7)
    window.ports.setCurrentText("4")
    with ProjectStore(tmp_path / "broken.sqlite") as database:
        bad = window.project.clone()
        bad.regions[0].boundary = "broken"
        database.save(bad)
    window.open_path(database.path)
    assert window.errors and window.pending
    assert window.inputs["row_length"].value() == 7 and window.ports.currentText() == "4"
    assert window.region().parameters.row_length == 5


def test_undo_cannot_reissue_numbers_of_a_frozen_layout(window):
    window.region().plots.clear()
    window.checkpoint()
    apply_layout(window.project, *generate_layout(window.project, window.selected_uid))
    window.project.published = True
    window.undo()
    assert not window.region().plots
    window.region().parameters.row_length = 4
    apply_layout(window.project, *generate_layout(window.project, window.selected_uid))
    assert min(p.number for p in window.region().plots) == 41


def test_template_keeps_full_precision(window, monkeypatch):
    window.project.templates["模板"] = {"row_length": 5.00049}
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **k: ("模板", True))
    window.load_template()
    assert window.apply_parameters()
    assert window.region().parameters.row_length == 5.00049


def test_import_to_b_cannot_clear_failure_in_a(window, tmp_path):
    from machine_sow.planning.materials import (
        allocate,
        apply_allocation,
        read_source,
        record_import_failure,
    )
    from machine_sow.planning.sowing import validate_for_export

    p = window.project
    a = window.region()
    b = Region("B", box(20, 0, 40, 10).wkt, parameters=LayoutParameters(5, 0.5, 2), machine_spacing=0.5)
    p.regions.append(b)
    apply_layout(p, *generate_layout(p, b.uid))
    record_import_failure(p, a, "无法读取文件")
    path = tmp_path / "input.csv"
    path.write_text("材料\n001\n", encoding="utf-8")
    for i, region in enumerate([b, a]):
        _, rows, source = read_source(path)
        apply_allocation(p, region.uid, allocate(p, region.uid, rows, source, "材料"))
        if i == 0:
            with pytest.raises(ValueError, match="分区 A"):
                validate_for_export(p)
    assert p.import_state == "loaded" and not p.import_errors
    validate_for_export(p)


def test_gaps_use_same_block_name_across_ui_and_exports(window, tmp_path):
    from contextlib import closing

    from openpyxl import load_workbook

    from machine_sow.planning.export import export_workbook

    p = window.project
    window.region().parameters.side_gap = 1
    apply_layout(p, *generate_layout(p, window.selected_uid))
    window.refresh()
    window.preview_events()
    by_plot = {e["小区ID"]: e["作业块"] for e in window.events.rows.records}
    assert len(set(by_plot.values())) == 5
    assert {p["小区ID"]: p["作业块"] for p in window.table.rows.records} == by_plot
    with closing(load_workbook(export_workbook(p, tmp_path / "out.xlsx"), read_only=True)) as wb:
        assert {row[0]: row[2] for row in list(wb["小区坐标与材料"].values)[1:]} == by_plot


def test_recalculating_never_highlights_a_different_plot_at_the_old_row(window):
    window.table.selectRow(2)
    selected = window.table.item(2, 7).text()
    window.region().parameters.row_length = 4
    apply_layout(window.project, *generate_layout(window.project, window.selected_uid))
    window.refresh()
    assert selected not in window.canvas.plot_items
    assert window.table.currentRow() == -1


def test_corrupt_sparse_block_cannot_generate_unbounded_empty_passes(window):
    from machine_sow.planning.sowing import iter_plan_events

    window.region().plots[-1].grid_col = 100000000
    with pytest.raises(ValueError, match="网格不完整"):
        next(iter_plan_events(window.project))


def test_fast_tasks_complete_exactly_once_before_next_task(window, qtbot, qapp):
    from PySide6.QtCore import QThread

    seen = []

    def done(value):
        seen.append((value, window.thread is not None, QThread.currentThread() == qapp.thread()))

    for index in range(15):
        window.run_task("快速任务", lambda stop, i=index: i, done)
        qtbot.waitUntil(lambda: window.thread is None)
    assert not window.errors
    assert seen == [(index, True, True) for index in range(15)]


def test_late_layout_never_overwrites_new_materials(window, monkeypatch):
    def simulate_edit(title, worker, done):
        result = worker(lambda: False)
        window.checkpoint()
        window.region().plots[0].material = {"name": "新材料", "entry_uid": "entry"}
        done(result)

    monkeypatch.setattr(window, "run_task", simulate_edit)
    window.calculate()
    assert window.errors and "重新排列" in window.errors[-1]
    assert window.region().plots[0].material["name"] == "新材料"


def test_hidden_plot_table_selects_exactly_one_complete_row(window):
    assert window.tabs.currentIndex() == 0
    for row in (3, 12, 30):
        window.table.selectRow(row)
        assert [index.row() for index in window.table.selectionModel().selectedRows()] == [row]
        uid = window.table.item(row, 7).text()
        assert window.canvas.plot_items[uid].isSelected()
