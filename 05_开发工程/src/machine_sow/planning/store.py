from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath

from ._assets import AssetCollection, asset_refs, publish_new_file, write_portable
from ._assets import asset_path as _asset_path
from ._assets import (
    checksum as checksum,  # Public import used by material, imagery and verification tools.
)
from .models import Project


def _snapshot_data(payload: str) -> dict:
    """Compare frozen revisions by content, allowing legacy separator spelling."""
    data = json.loads(payload)
    for ref in asset_refs(data):
        ref.pop("missing", None)  # Availability can change without editing the layout.
        value = ref["path"]
        if not PureWindowsPath(value).anchor:
            ref["path"] = PurePosixPath(value.replace("\\", "/")).as_posix()
    return data


def _insert_snapshot(db, revision: int, payload: str, timestamp: str | None = None) -> None:
    existing = db.execute("SELECT data FROM snapshots WHERE revision=?", (revision,)).fetchone()
    if existing:
        before, after = _snapshot_data(existing[0]), _snapshot_data(payload)
        # Older schema-1 projects may omit fields that now have explicit defaults.
        if before != after and Project.from_dict(before) != Project.from_dict(after):
            raise ValueError("不能覆盖已冻结的布局版本。请建立新版本。")
        return
    db.execute(
        "INSERT INTO snapshots VALUES (?,?,?)",
        (revision, payload, timestamp or datetime.now(timezone.utc).isoformat()),
    )


def _init_tables(db) -> None:
    db.execute("CREATE TABLE IF NOT EXISTS project (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS snapshots (revision INTEGER PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL)"
    )


def _current(db) -> dict:
    row = db.execute("SELECT data FROM project WHERE id=1").fetchone()
    if not row:
        raise ValueError("文件不包含机播项目。")
    return json.loads(row[0])


class ProjectStore:
    """OS-owned byte lock + SQLite transactions. Lock released automatically on process death."""

    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._existing = self.path.exists()
        self.lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        self.lock = self.lock_path.open("a+b")
        try:
            if self.lock_path.stat().st_size == 0:
                self.lock.write(b"0")
                self.lock.flush()
            self.lock.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.lock.close()
            raise ValueError("此工程正在被另一实例编辑，请先关闭它。") from exc

    def close(self):
        self.lock.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _connect(self, *, write=False):
        mode = "rw" if write else "ro"
        return closing(sqlite3.connect(f"{self.path.as_uri()}?mode={mode}", uri=True))

    def _require_writable(self) -> None:
        if self.lock.closed:
            raise ValueError("工程已关闭，请重新打开。")
        if self._existing and not self.path.exists():
            raise ValueError("工程文件已移动，无法读取冻结版本。请恢复原文件后再保存。")
        if self.path.name.lower().endswith(".backup.sqlite"):
            raise ValueError("备份文件仅供恢复，请另存为新的 .sqlite 工程。")

    def save(self, project: Project) -> None:
        self._require_writable()
        if not self.path.exists():
            return self.save_new_copy(project, None)

        data = project.to_dict()
        with AssetCollection(self.path) as assets, self._connect(write=True) as db:
            current = _current(db)
            if current["uid"] != project.uid:
                raise ValueError("目标文件已是其他工程，请另存为新工程。")
            assets.collect(data, self.path.parent)
            if current == data:
                if data["published"]:
                    with db:
                        _init_tables(db)
                        _insert_snapshot(
                            db, data["revision"], json.dumps(data, ensure_ascii=False, allow_nan=False)
                        )
                return
            self._save_with_backup(db, data)

    def _save_with_backup(self, db, data) -> None:
        backup = self.path.with_suffix(".backup.sqlite")
        if backup.is_symlink():
            raise ValueError("备份文件指向其他位置，请先核对备份。")
        with ProjectStore(backup) as previous, tempfile.TemporaryDirectory(dir=self.path.parent) as staging:
            if backup.exists():
                with previous._connect() as old:
                    if _current(old)["uid"] != data["uid"]:
                        raise ValueError("备份位置已有其他工程，请另存为新工程。")
            pending = Path(staging) / "backup.sqlite"
            with closing(sqlite3.connect(pending)) as copy:
                db.backup(copy)
            # A refused edit must leave both the last good backup and the project intact.
            with db:
                self._write_current(db, data)
                os.replace(pending, backup)

    @staticmethod
    def _write_current(db, data):
        _init_tables(db)
        payload = json.dumps(data, ensure_ascii=False, allow_nan=False)
        db.execute("INSERT OR REPLACE INTO project VALUES (1,?)", (payload,))
        if data["published"]:
            _insert_snapshot(db, data["revision"], payload)

    def copy_snapshots_from(self, source: ProjectStore) -> None:
        self._require_writable()
        with AssetCollection(self.path) as assets, self._connect(write=True) as db, db:
            self._copy_snapshots(db, source, assets, _current(db)["uid"])

    @staticmethod
    def _copy_snapshots(db, source, assets, project_uid):
        with source._connect() as old:
            if _current(old)["uid"] != project_uid:
                raise ValueError("冻结版本来自其他工程，不能合并。")
            for revision, payload, timestamp in old.execute("SELECT revision,data,created_at FROM snapshots"):
                data = json.loads(payload)
                if data["uid"] != project_uid or data["revision"] != revision:
                    raise ValueError("冻结版本与工程编号或版本号不一致。")
                assets.collect(data, source.path.parent)
                payload = json.dumps(data, ensure_ascii=False, allow_nan=False)
                _insert_snapshot(db, revision, payload, timestamp)

    def save_new_copy(self, project: Project, source: ProjectStore | None) -> None:
        """Publish only after the current state and every frozen revision are ready."""
        self._require_writable()
        if self.path.exists():
            raise ValueError("另存请使用新文件名，避免覆盖已有工程。")
        with (
            tempfile.TemporaryDirectory(dir=self.path.parent) as staging,
            AssetCollection(self.path) as assets,
        ):
            pending = Path(staging) / "project.sqlite"
            data = project.to_dict()
            assets.collect(data, source.path.parent if source else self.path.parent)
            with closing(sqlite3.connect(pending)) as db, db:
                if source is not None:
                    _init_tables(db)
                    self._copy_snapshots(db, source, assets, project.uid)
                self._write_current(db, data)
            try:
                publish_new_file(pending, self.path)
                self._existing = True
            except FileExistsError as exc:
                raise ValueError("另存请使用新文件名，避免覆盖已有工程。") from exc

    def load(self) -> Project:
        with self._connect() as db:
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("工程数据库损坏，请从备份另存恢复。")
            data = _current(db)
        for ref in asset_refs(data):
            path = _asset_path(ref["path"], self.path.parent)
            if path is not None:
                ref["path"] = str(path)
        return Project.from_dict(data)

    def portable(self, target: str | Path) -> Path:
        target = Path(target)
        if not self.path.exists():
            raise ValueError("请先保存工程。")
        with self._connect() as db:
            refs = asset_refs(_current(db))
            for (snapshot,) in db.execute("SELECT data FROM snapshots"):
                refs.extend(asset_refs(json.loads(snapshot)))
        write_portable(self.path, refs, target)
        return target
