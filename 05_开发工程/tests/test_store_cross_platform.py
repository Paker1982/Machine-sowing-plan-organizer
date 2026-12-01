"""Regression coverage for moving Windows project databases onto macOS."""

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import zipfile

import pytest

from machine_sow.planning.models import Project
from machine_sow.planning.store import ProjectStore


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_database(path, current, snapshots=()):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE project (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        db.execute("CREATE TABLE snapshots (revision INTEGER PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL)")
        db.execute("INSERT INTO project VALUES (1, ?)", (json.dumps(current, ensure_ascii=False),))
        for data in snapshots:
            db.execute("INSERT INTO snapshots VALUES (?, ?, ?)",
                       (data["revision"], json.dumps(data, ensure_ascii=False), "2026-09-20T00:00:00+00:00"))


def database_data(path):
    with sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True) as db:
        current=json.loads(db.execute("SELECT data FROM project WHERE id=1").fetchone()[0])
        snapshots=[json.loads(row[0]) for row in db.execute("SELECT data FROM snapshots ORDER BY revision")]
    return current, snapshots


def refs(data):
    return ([data["image"]] if data.get("image") else []) + data["sources"]


@pytest.fixture
def legacy_project(tmp_path):
    path=tmp_path/"Windows迁入"/"工程.sqlite"
    assets=path.parent/"工程_附件"
    assets.mkdir(parents=True)
    for name in ("当期材料.csv", "历史材料.csv", "田块图.png"):
        (assets/name).write_bytes(name.encode("utf-8"))

    def reference(name):
        return {"path": "工程_附件\\"+name, "sha256": digest(assets/name)}

    historical=Project(name="跨平台工程", revision=1, published=True,
                       image=reference("田块图.png"), sources=[reference("历史材料.csv")]).to_dict()
    current=Project(name="跨平台工程", uid=historical["uid"], revision=2, published=True,
                    image=reference("田块图.png"), sources=[reference("当期材料.csv")]).to_dict()
    write_database(path, current, [historical, current])
    return path


def test_load_legacy_windows_references_does_not_rewrite_database(legacy_project):
    before=digest(legacy_project)
    with ProjectStore(legacy_project) as store:
        project=store.load()
        assert Path(project.image["path"]).read_bytes()=="田块图.png".encode("utf-8")
        assert Path(project.sources[0]["path"]).read_bytes()=="当期材料.csv".encode("utf-8")
        assert all(Path(ref["path"]).is_absolute() for ref in refs(project.to_dict()))
    assert digest(legacy_project)==before
    assert not legacy_project.with_suffix(".backup.sqlite").exists()


def test_saving_unchanged_frozen_legacy_revision_normalizes_only_current_paths(legacy_project):
    _, original_snapshots=database_data(legacy_project)
    with ProjectStore(legacy_project) as store:
        project=store.load()
        store.save(project)
        current, snapshots=database_data(legacy_project)
        assert all("\\" not in ref["path"] for ref in refs(current))
        assert snapshots==original_snapshots
        assert len(list((legacy_project.parent/"工程_附件").iterdir()))==3
        project.name="禁止修改冻结内容"
        with pytest.raises(ValueError, match="冻结"):
            store.save(project)
    assert database_data(legacy_project)[0]==current


def test_save_as_copies_current_and_historical_assets_and_exports_portably(legacy_project, tmp_path):
    source_hash=digest(legacy_project)
    destination=tmp_path/"Mac副本"/"新工程.sqlite"
    archive=tmp_path/"Mac副本.zip"
    with ProjectStore(legacy_project) as source, ProjectStore(destination) as target:
        target.save(source.load())
        target.copy_snapshots_from(source)
        target.save(target.load())
        current, snapshots=database_data(destination)
        assert [data["revision"] for data in snapshots]==[1, 2]
        for data in [current, *snapshots]:
            for ref in refs(data):
                assert "\\" not in ref["path"]
                assert not Path(ref["path"]).is_absolute()
                asset=destination.parent/ref["path"]
                assert asset.is_file()
                assert digest(asset)==ref["sha256"]
        target.portable(archive)
    assert digest(legacy_project)==source_hash
    assert_portable_archive(archive, tmp_path/"解包", "新工程.sqlite")


@pytest.mark.parametrize("outcome", ["restored", "cancelled", "invalid_history"])
def test_restore_backup_through_desktop_keeps_history_or_original_window(
        qtbot, monkeypatch, legacy_project, tmp_path, outcome):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from machine_sow.planning.app import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    original = ProjectStore(tmp_path / "正在编辑.sqlite")
    window.store = original
    editing = window.project
    window.pending = window.dirty = True
    window.undo_stack, window.redo_stack = [editing.clone()], [editing.clone()]
    destination = tmp_path / "恢复.sqlite"
    errors = []
    monkeypatch.setattr(window, "error", errors.append)
    monkeypatch.setattr(window, "sync_image", lambda: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Discard)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(legacy_project), ""))
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *args: ("" if outcome == "cancelled" else str(destination), ""))
    if outcome == "invalid_history":
        (legacy_project.parent / "工程_附件" / "历史材料.csv").write_text("内容已改")
    before = digest(legacy_project)
    window.restore_backup()
    assert digest(legacy_project) == before
    if outcome == "restored":
        assert not errors
        assert original.lock.closed
        assert window.store.path == destination
        assert window.project.revision == 2
        assert not (window.pending or window.dirty or window.undo_stack or window.redo_stack)
        _, snapshots = database_data(destination)
        assert [s["revision"] for s in snapshots] == [1, 2]
        archive = window.store.portable(tmp_path / "恢复.zip")
        assert_portable_archive(archive, tmp_path / "重开", destination.name)
    else:
        assert bool(errors) == (outcome == "invalid_history")
        assert window.store is original and not original.lock.closed
        assert window.project is editing and window.pending and window.dirty
        assert len(window.undo_stack) == len(window.redo_stack) == 1
        assert not destination.exists()
        assert not (tmp_path / "恢复_附件").exists()
    window.dirty = window.pending = False
    window.close()


def test_new_copy_preserves_a_destination_that_appears_during_copy(tmp_path, monkeypatch):
    path = tmp_path / "另存.sqlite"
    folder = tmp_path / "另存_附件"
    folder.mkdir()
    previous = folder / "已有文件"
    previous.write_bytes(b"keep")
    material = tmp_path / "来源.csv"
    material.write_bytes(b"seed")
    project = Project(sources=[{"path": str(material)}])
    write_current = ProjectStore._write_current

    def concurrent_creation(db, data):
        write_current(db, data)
        path.write_bytes(b"external project")

    monkeypatch.setattr(ProjectStore, "_write_current", staticmethod(concurrent_creation))
    with ProjectStore(path) as store, pytest.raises(ValueError, match="避免覆盖"):
        store.save_new_copy(project, None)
    assert path.read_bytes() == b"external project"
    assert list(folder.iterdir()) == [previous]
    assert previous.read_bytes() == b"keep"


def assert_portable_archive(archive, extracted, database_name):
    with zipfile.ZipFile(archive) as bundle:
        names=bundle.namelist()
        assert all("\\" not in name and not name.startswith("/") for name in names)
        manifest=json.loads(bundle.read("manifest.json"))
        assert set(manifest)==set(names)-{"manifest.json"}
        assert len(manifest)==4  # Database, current source, historical source, shared image.
        for name, expected in manifest.items():
            assert hashlib.sha256(bundle.read(name)).hexdigest()==expected
        bundle.extractall(extracted)
    with ProjectStore(extracted/database_name) as restored:
        assert Path(restored.load().sources[0]["path"]).read_bytes()=="当期材料.csv".encode("utf-8")
        assert Path(restored.load().image["path"]).is_file()
    _, snapshots=database_data(extracted/database_name)
    for data in snapshots:
        for ref in refs(data):
            # Legacy archives may retain the untouched Windows database payload.
            assert digest(extracted/ref["path"].replace("\\", "/"))==ref["sha256"]


def test_portable_legacy_database_includes_frozen_assets_without_rewriting_source(legacy_project, tmp_path):
    before=digest(legacy_project)
    archive=tmp_path/"原版便携包.zip"
    with ProjectStore(legacy_project) as store:
        store.portable(archive)
    assert digest(legacy_project)==before
    assert_portable_archive(archive, tmp_path/"原版解包", "工程.sqlite")


@pytest.mark.skipif(os.name=="nt", reason="Windows paths are native on Windows")
@pytest.mark.parametrize("foreign_path", [
    r"C:\旧目录\材料.csv", r"C:旧目录\材料.csv",
    r"\\server\share\材料.csv", r"\旧目录\材料.csv", "C:/旧目录/材料.csv",
])
def test_foreign_windows_paths_are_preserved_and_never_rebased(tmp_path, foreign_path):
    project=Project(sources=[{"path": foreign_path}])
    # A coincidentally named local directory must not satisfy a Windows drive path.
    if foreign_path.startswith("C:"):
        decoy=tmp_path/foreign_path.replace("\\", "/")
        decoy.parent.mkdir(parents=True, exist_ok=True)
        decoy.write_text("unrelated local file", encoding="utf-8")
    with ProjectStore(tmp_path/"工程.sqlite") as store:
        store.save(project)
        ref=store.load().sources[0]
        assert ref["path"]==foreign_path
        assert ref["missing"] is True
        with pytest.raises(ValueError, match="缺少附件"):
            store.portable(tmp_path/"不完整.zip")
    assert not (tmp_path/"工程_附件").exists()


def test_missing_historical_attachment_blocks_portable_archive(legacy_project, tmp_path):
    (legacy_project.parent/"工程_附件"/"历史材料.csv").unlink()
    archive=tmp_path/"缺历史.zip"
    with ProjectStore(legacy_project) as store:
        with pytest.raises(ValueError, match="缺少附件"):
            store.portable(archive)
    assert not archive.exists()
    assert not archive.with_suffix(".zip.partial").exists()


@pytest.mark.parametrize("outside_reference", ["../外部.csv", r"..\外部.csv"])
def test_portable_rejects_relative_paths_outside_project(tmp_path, outside_reference):
    (tmp_path/"外部.csv").write_text("external", encoding="utf-8")
    path=tmp_path/"工程目录"/"工程.sqlite"
    write_database(path, Project(sources=[{"path": outside_reference}]).to_dict())
    with ProjectStore(path) as store:
        with pytest.raises(ValueError, match="收集到工程目录"):
            store.portable(tmp_path/"越界.zip")


def test_portable_rejects_symlink_to_outside_attachment(tmp_path):
    external=tmp_path/"外部.csv"
    external.write_text("external", encoding="utf-8")
    path=tmp_path/"工程目录"/"工程.sqlite"
    write_database(path, Project(sources=[{"path": "link.csv"}]).to_dict())
    (path.parent/"link.csv").symlink_to(external)
    with ProjectStore(path) as store:
        with pytest.raises(ValueError, match="收集到工程目录"):
            store.portable(tmp_path/"链接越界.zip")
