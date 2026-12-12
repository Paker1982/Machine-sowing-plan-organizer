"""Block integrity, reproducibility, local reservations and desktop commit boundaries."""

from __future__ import annotations

from collections import defaultdict

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit, QMessageBox
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.geometry import apply_layout, generate_layout
from machine_sow.planning.materials import allocate, apply_allocation, read_source
from machine_sow.planning.models import LayoutParameters, Project, Region
from machine_sow.planning.sowing import generate_plan_from_layout
from machine_sow.planning.store import ProjectStore
from machine_sow.planning.trial_design import (
    iter_trial_records,
    latest_designs,
    preview_trial_design,
)
from machine_sow.planning.trial_dialog import TrialDesignDialog, open_trial_design


@pytest.fixture
def project():
    project = Project(boundary=box(0, 0, 20, 10).wkt)
    for i, label in enumerate(("鹤壁", "济南")):
        region = Region(
            label,
            box(10 * i, 0, 10 * (i + 1), 10).wkt,
            parameters=LayoutParameters(5, 0.5, 2),
            machine_spacing=0.5,
        )
        project.regions.append(region)
        apply_layout(project, *generate_layout(project, region.uid))
    project.published = True
    return project


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "试验材料.csv"
    path.write_text(
        "材料编号,材料名称,备注\n" + "".join(f"{n:03},同名,原表{n}\n" for n in range(1, 9)),
        encoding="utf-8-sig",
    )
    return read_source(path)[2]


def design(project, source, **kwargs):
    defaults = {
        "sites": {r.uid: r.name for r in project.regions},
        "name_column": "材料名称",
        "id_column": "材料编号",
        "replicates": 2,
        "seed": 2026,
    }
    return preview_trial_design(project, source, **{**defaults, **kwargs}).project


def _order(project):
    result = defaultdict(list)
    for record in iter_trial_records(project):
        material = record["material"]
        trial = material["trial"]
        result[trial["site"], trial["replicate"]].append(
            (trial["position"], material["material_id"], trial["source_entry_uid"])
        )
    return result


def test_independent_complete_blocks_reproduce_on_second_import(project, source):
    original = project.to_dict()
    planned = design(project, source)
    assert original == project.to_dict()
    assert not planned.published and planned.revision == 2
    assert len(planned.sources) == 1 and planned.sources[0]["rows"] == source["rows"]
    records = list(iter_trial_records(planned))
    assert len(records) == len({item["material"]["entry_uid"] for item in records}) == 32
    assert len({item["material"]["trial"]["source_entry_uid"] for item in records}) == 8
    assert all(item["material"]["trial"]["method"] == "随机完全区组" for item in records)
    assert all(item["material"]["source_uid"] == source["uid"] for item in records)
    orders = _order(planned)
    assert len(orders) == 4
    for block in orders.values():
        assert [entry[0] for entry in block] == list(range(1, 9))
        assert sorted(entry[1] for entry in block) == [f"{n:03}" for n in range(1, 9)]
    assert orders["鹤壁", 1] != orders["济南", 1]
    assert orders["济南", 1] != orders["济南", 2]
    again = read_source(source["path"])[2]
    assert again["uid"] != source["uid"]
    assert orders == _order(design(project, again, sites={r.uid: r.name for r in reversed(project.regions)}))
    assert orders != _order(design(project, source, seed=2027))


def test_fixed_controls_and_single_site_omission_keep_all_other_positions(project, source, tmp_path):
    a, b = project.regions
    controls = {2: 1, 9: 8}
    full = design(project, source, controls=controls)
    planned = design(project, source, controls=controls, missing_by_site={b.uid: {5}})
    assert _order(planned) == _order(full)
    assert len(latest_designs(planned)) == 2
    reserved = []
    for record in iter_trial_records(planned):
        material = record["material"]
        trial = material["trial"]
        if trial["is_control"]:
            assert controls[material["source_row"]] == trial["position"]
        if trial["missing"]:
            assert record["plot"].material is None
            assert material["source_row"] == 5 and record["region"].uid == b.uid
            reserved.append(record["plot"].uid)
    assert len(reserved) == 2
    assert sum(bool(p.material) for p in planned.all_plots()) == 30
    events = generate_plan_from_layout(planned)
    assert len([e for e in events if e["状态"] == "播种"]) == 60
    omitted = [e for e in events if e["小区ID"] in reserved]
    assert len(omitted) == 4 and all(e["状态"] == "缺种/预留" and not e["材料"] for e in omitted)
    with ProjectStore(tmp_path / "设计.sqlite") as store:
        store.save(planned)
        restored = store.load()
    assert _order(restored) == _order(full)
    assert restored.schema_version == 1 and len(restored.sources) == 1
    assert [
        r["plot"].uid for r in iter_trial_records(restored) if r["material"]["trial"]["missing"]
    ] == reserved
    assert {site["region_uid"] for site in restored.history[-1]["sites"]} == {a.uid, b.uid}


def test_ordinary_import_retires_only_replaced_site_reservations(project, source):
    a, b = project.regions
    planned = design(project, source, missing_by_site={a.uid: {5}, b.uid: {5}})
    _, rows, other = read_source(source["path"])
    apply_allocation(planned, a.uid, allocate(planned, a.uid, rows, other, "材料名称", "材料编号"))
    assert set(latest_designs(planned)) == {b.uid}
    assert len(list(iter_trial_records(planned))) == 16
    assert sum(r["material"]["trial"]["missing"] for r in iter_trial_records(planned)) == 2
    replacement = design(planned, source, sites={b.uid: "济南"}, seed=21)
    assert not any(r["material"]["trial"]["missing"] for r in iter_trial_records(replacement))
    assert all(r["material"]["trial"]["seed"] == 21 for r in iter_trial_records(replacement))


def test_noncontiguous_numbers_and_existing_assignments(project, source):
    a, b = project.regions
    a.plots.reverse()
    for plot in a.plots:
        plot.number *= 100
        plot.material = {"name": "旧", "entry_uid": plot.uid}
    before = project.clone()
    planned = design(project, source, sites={a.uid: "单点"}, controls={2: 1})
    assert project == before
    assert planned.regions[1] == b
    assert planned.history[-1]["sites"][0]["cleared"] == 4
    assert len(planned.history[-2]["previous_assignments"]) == 20
    records = list(iter_trial_records(planned))
    assert [r["plot"].number for r in records if r["material"]["trial"]["is_control"]] == [100, 900]


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"sites": {}}, "选择"),
        ({"seed": -1}, "种子"),
        ({"replicates": 0}, "重复数"),
        ({"replicates": 3}, "需要 24"),
        ({"controls": {2: 1, 3: 1}}, "重复"),
        ({"controls": {2: 9}}, "固定位置"),
        ({"controls": {1: 1}}, "原表"),
        ({"controls": {n: n - 1 for n in range(2, 10)}}, "全部"),
        ({"missing_by_site": {"未选": {2}}}, "未选择"),
        ({"id_column": ""}, "重复"),
    ],
)
def test_invalid_input_never_modifies_project(project, source, options, message):
    original = project.clone()
    with pytest.raises(ValueError, match=message):
        design(project, source, **options)
    assert project == original


def test_reject_invalid_target_or_missing_list(project, source):
    a, b = project.regions
    with pytest.raises(ValueError, match="地点名称"):
        design(project, source, sites={a.uid: "A", b.uid: " A "})
    for invalid in [{1}, set(range(2, 10))]:
        with pytest.raises(ValueError, match="缺种"):
            design(project, source, missing_by_site={b.uid: invalid})
    b.locked = True
    with pytest.raises(ValueError, match="已锁定"):
        design(project, source)
    b.locked = False
    b.stale = True
    with pytest.raises(ValueError, match="先排列"):
        design(project, source)


@pytest.fixture
def editor(qtbot, project):
    window = MainWindow()
    window.project = project
    window.refresh()
    def discard(widget):
        widget.pending = widget.dirty = False

    qtbot.addWidget(window, before_close_func=discard)
    return window


def _dialog(editor, source):
    dialog = TrialDesignDialog(editor)
    dialog.load_source(source["path"])
    for region in editor.project.regions:
        dialog.set_site(region.uid, region.name)
    dialog.set_control(2, 1)
    dialog.set_missing(editor.project.regions[1].uid, 5, True)
    return dialog


def test_trial_preview_confirmation_and_undo(editor, source, monkeypatch):
    original = editor.project.clone()
    dialog = _dialog(editor, source)
    assert dialog.preview()
    assert dialog.table.rowCount() == 32 and "缺种预留 2 区" in dialog.status.text()
    assert not editor.undo_stack and editor.project == original
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
    assert not dialog.apply()
    assert not editor.undo_stack and editor.project == original
    dialog.seed.setValue(2027)
    assert dialog.plan is None and not dialog.apply_button.isEnabled() and not dialog.table.rowCount()
    dialog.set_missing(editor.project.regions[1].uid, 5, False)
    assert dialog.preview() and "缺种预留 0 区" in dialog.status.text()
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    assert dialog.apply()
    assert editor.dirty and len(editor.undo_stack) == 1 and editor.project.revision == 2
    assert len(list(iter_trial_records(editor.project))) == 32
    editor.undo()
    assert not editor.project.sources and all(p.material is None for p in editor.project.all_plots())


def test_control_edit_and_cancellation_are_non_destructive(editor, source, qtbot):
    before = editor.project.clone()
    dialog = _dialog(editor, source)
    dialog.show()
    dialog.materials.edit(dialog.model.index(1, 3))
    cell = dialog.materials.findChild(QLineEdit)
    qtbot.keyClicks(cell, "1")
    qtbot.keyClick(cell, Qt.Key_Return)
    qtbot.waitUntil(lambda: dialog.model.controls.get(3) == "1")
    assert not dialog.preview() and "重复" in dialog.status.text()
    dialog.model.setData(dialog.model.index(1, 3), "", Qt.EditRole)
    dialog.materials.setCurrentIndex(dialog.model.index(3, 5))
    qtbot.keyClick(dialog.materials, Qt.Key_Space)
    qtbot.mouseClick(dialog.preview_button, Qt.LeftButton)
    assert dialog.plan is not None and "缺种预留 0 区" in dialog.status.text()
    dialog.reject()
    assert editor.project == before and not editor.dirty and not editor.undo_stack


@pytest.mark.parametrize("change", ["project", "source"])
def test_edited_input_invalidates_confirmed_preview(editor, source, monkeypatch, change):
    dialog = _dialog(editor, source)
    assert dialog.preview()
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    if change == "project":
        editor.region().locked = True
    else:
        from pathlib import Path

        Path(source["path"]).write_text("已修改", encoding="utf-8")
    assert not dialog.apply()
    assert "改变" in dialog.status.text()
    assert not editor.undo_stack and not editor.project.sources


def test_pending_form_is_not_committed_when_opening_trial_design(editor, monkeypatch):
    errors = []
    monkeypatch.setattr(editor, "error", errors.append)
    editor.inputs["row_length"].setValue(6)
    assert not open_trial_design(editor)
    assert errors and editor.pending and not editor.undo_stack
    assert editor.region().parameters.row_length == 5
