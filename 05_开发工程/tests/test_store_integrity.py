"""State and attachment integrity when a save or a portable export fails."""

import json
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from machine_sow.planning.models import Project
from machine_sow.planning.store import ProjectStore, checksum


def _material_project(directory, *, published=False):
    material = directory / "材料.csv"
    material.write_bytes(b"original")
    return Project(
        name="试验", published=published, sources=[{"path": str(material), "sha256": checksum(material)}]
    )


def test_save_as_rejects_damaged_existing_attachment_and_keeps_directory(tmp_path):
    project = _material_project(tmp_path)
    assets = tmp_path / "副本_附件"
    assets.mkdir()
    existing = assets / (project.sources[0]["sha256"][:16] + "_材料.csv")
    existing.write_bytes(b"damaged")
    with ProjectStore(tmp_path / "副本.sqlite") as store:
        with pytest.raises(ValueError, match="附件"):
            store.save_new_copy(project, None)
        assert not store.path.exists()
    assert list(assets.iterdir()) == [existing]
    assert existing.read_bytes() == b"damaged"


def test_repeated_save_as_keeps_one_prefix_and_one_attachment(tmp_path):
    project = _material_project(tmp_path, published=True)
    with ProjectStore(tmp_path / "工程.sqlite") as first:
        first.save(project)
        filename = Path(first.load().sources[0]["path"]).name
        with ProjectStore(tmp_path / "另存.sqlite") as second:
            second.save_new_copy(first.load(), first)
            with ProjectStore(tmp_path / "再另存.sqlite") as third:
                third.save_new_copy(second.load(), second)
                saved = Path(third.load().sources[0]["path"])
                assert saved.name == filename
                assert list(saved.parent.iterdir()) == [saved]
                assert saved.read_bytes() == b"original"


def test_conflicting_frozen_revision_rejected_on_save_as(tmp_path):
    with ProjectStore(tmp_path / "原.sqlite") as source, ProjectStore(tmp_path / "新.sqlite") as target:
        source.save(_material_project(tmp_path, published=True))
        changed = source.load()
        changed.name = "同号不同内容"
        with pytest.raises(ValueError, match="冻结"):
            target.save_new_copy(changed, source)
        assert not target.path.exists()
        assert not (tmp_path / "新_附件").exists()
        assert source.load().name == "试验"


def test_rejected_save_preserves_previous_backup_and_attachments(tmp_path):
    project = Project(name="草稿")
    with ProjectStore(tmp_path / "工程.sqlite") as store:
        store.save(project)
        project.name, project.published = "定稿", True
        store.save(project)
        backup = store.path.with_suffix(".backup.sqlite")
        before = checksum(backup)
        project.sources = _material_project(tmp_path).sources
        with pytest.raises(ValueError, match="冻结"):
            store.save(project)
        assert checksum(backup) == before
        assert store.load().name == "定稿"
        assert not (tmp_path / "工程_附件").exists()
        with ProjectStore(backup) as previous:
            assert previous.load().name == "草稿"


def test_open_backup_cannot_be_overwritten_by_save_or_direct_edit(tmp_path):
    with ProjectStore(tmp_path / "工程.sqlite") as store:
        project = Project(name="第一版")
        store.save(project)
        project.name = "第二版"
        store.save(project)
        with ProjectStore(store.path.with_suffix(".backup.sqlite")) as backup:
            project.name = "第三版"
            with pytest.raises(ValueError, match="另一实例"):
                store.save(project)
            assert store.load().name == "第二版"
            edited = backup.load()
            edited.name = "编辑备份"
            with pytest.raises(ValueError, match="另存"):
                backup.save(edited)
            assert backup.load().name == "第一版"
            with ProjectStore(tmp_path / "恢复.sqlite") as restored:
                restored.save_new_copy(edited, backup)
                assert restored.load().name == edited.name


def test_portable_rejects_modified_historical_attachment_and_preserves_target(tmp_path):
    archive = tmp_path / "便携.zip"
    archive.write_bytes(b"old archive")
    with ProjectStore(tmp_path / "工程.sqlite") as store:
        store.save(_material_project(tmp_path, published=True))
        draft = store.load()
        draft.begin_edit()
        original = Path(draft.sources.pop()["path"])
        store.save(draft)
        original.write_bytes(b"modified")
        with pytest.raises(ValueError, match="改变|校验"):
            store.portable(archive)
    assert archive.read_bytes() == b"old archive"
    assert not list(tmp_path.glob("*.partial"))


def test_archive_cannot_replace_project_backup_lock_or_attachments(tmp_path):
    with ProjectStore(tmp_path / "工程.sqlite") as store:
        store.save(_material_project(tmp_path))
        project = store.load()
        project.name = "编辑"
        store.save(project)
        for path in (
            store.path,
            store.lock_path,
            store.path.with_suffix(".backup.sqlite"),
            Path(project.sources[0]["path"]),
        ):
            # Windows locks the first byte of .lock, including against a second local reader.
            before = path.stat().st_ino, path.stat().st_size, path.stat().st_mtime_ns
            with pytest.raises(ValueError, match="覆盖"):
                store.portable(path)
            assert (path.stat().st_ino, path.stat().st_size, path.stat().st_mtime_ns) == before


def test_portable_does_not_use_a_predictable_partial_filename(tmp_path):
    archive = tmp_path / "便携.zip"
    existing = tmp_path / "便携.zip.partial"
    existing.write_bytes(b"unrelated")
    with ProjectStore(tmp_path / "工程.sqlite") as store:
        store.save(_material_project(tmp_path))
        store.portable(archive)
    assert zipfile.is_zipfile(archive)
    assert existing.read_bytes() == b"unrelated"


def test_legacy_frozen_project_survives_missing_then_restored_attachment(tmp_path):
    with ProjectStore(tmp_path / "旧工程.sqlite") as store:
        store.save(_material_project(tmp_path, published=True))
        material = Path(store.load().sources[0]["path"])
        with closing(sqlite3.connect(store.path)) as db, db:
            data = json.loads(db.execute("SELECT data FROM project").fetchone()[0])
            data.pop("templates")
            data["sources"][0]["path"] = "旧工程_附件\\" + material.name
            payload = json.dumps(data)
            db.execute("UPDATE project SET data=?", (payload,))
            db.execute("UPDATE snapshots SET data=?", (payload,))
        material.unlink()
        store.save(store.load())
        missing = store.load()
        assert missing.sources[0]["missing"]
        with pytest.raises(ValueError, match="缺少附件"):
            store.portable(tmp_path / "不完整.zip")
        with ProjectStore(tmp_path / "副本.sqlite") as restored:
            restored.save_new_copy(missing, store)
            assert restored.load().sources[0]["missing"]
        material.write_bytes(b"original")
        store.save(missing)
        assert not store.load().sources[0].get("missing")
        assert zipfile.is_zipfile(store.portable(tmp_path / "完整.zip"))
        with closing(sqlite3.connect(store.path)) as db:
            assert db.execute("SELECT data FROM snapshots").fetchone()[0] == payload


def test_copy_failure_cleans_new_assets_before_first_save(tmp_path, monkeypatch):
    from machine_sow.planning import _assets

    def corrupt_copy(source, destination):
        destination.write_bytes(b"different bytes")

    monkeypatch.setattr(_assets.shutil, "copyfile", corrupt_copy)
    with ProjectStore(tmp_path / "新工程.sqlite") as store:
        with pytest.raises(ValueError, match="复制期间"):
            store.save(_material_project(tmp_path))
        assert not store.path.exists()
        assert not (tmp_path / "新工程_附件").exists()


def test_saving_moved_project_does_not_recreate_it_without_history(tmp_path):
    with ProjectStore(tmp_path / "工程.sqlite") as store:
        project = Project(published=True)
        store.save(project)
        moved = store.path.rename(tmp_path / "改名.sqlite")
        project.begin_edit()
        with pytest.raises(ValueError, match="移动"):
            store.save(project)
        assert not store.path.exists()
        with ProjectStore(moved) as original:
            assert original.load().published
