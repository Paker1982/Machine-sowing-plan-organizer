from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import sqlite3
import sys
import tempfile
import zipfile

from .models import Project


def checksum(path: Path) -> str:
    digest=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()


def _asset_path(value: str, base: Path) -> Path | None:
    """Resolve saved references without mistaking a Windows drive for a folder.

    Older projects used the host's path separator in relative attachment paths.
    Windows absolute, drive-relative and rooted paths have no local equivalent
    on macOS; keep their original spelling for the user's missing-file recovery.
    """
    windows=PureWindowsPath(value)
    if os.name!="nt" and (windows.drive or value.startswith("\\")):
        return None
    path=Path(value.replace("\\","/"))
    return path if path.is_absolute() else base/path


def _asset_refs(data: dict) -> list[dict]:
    return ([data["image"]] if data.get("image") else [])+data.get("sources",[])


def _snapshot_data(payload: str) -> dict:
    """Compare frozen revisions by content, allowing legacy separator spelling."""
    data=json.loads(payload)
    for ref in _asset_refs(data):
        value=ref["path"]
        if not PureWindowsPath(value).drive and not value.startswith(("/","\\")):
            ref["path"]=PurePosixPath(value.replace("\\","/")).as_posix()
    return data


def _publish_new_database(staged: Path, target: Path) -> None:
    """Install the completed database without replacing a file created during copying."""
    try:
        if os.name == "nt":
            staged.rename(target)  # Windows rename refuses an existing destination.
        elif sys.platform == "darwin":
            # macOS also supports exclusive rename on volumes without hard links.
            import ctypes
            rename = ctypes.CDLL(None, use_errno=True).renamex_np
            rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
            if rename(os.fsencode(staged), os.fsencode(target), 0x4) != 0:  # RENAME_EXCL
                error = ctypes.get_errno()
                raise OSError(error, os.strerror(error), str(target))
        else:
            os.link(staged, target)
    except FileExistsError as exc:
        raise ValueError("另存请使用新文件名，避免覆盖已有工程。") from exc


class ProjectStore:
    """OS-owned byte lock + SQLite transactions. Lock released automatically on process death."""
    def __init__(self,path: str | Path):
        self.path=Path(path).resolve()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.lock_path=self.path.with_suffix(self.path.suffix+".lock")
        self.lock=self.lock_path.open("a+b")
        try:
            if self.lock_path.stat().st_size == 0:
                self.lock.write(b"0"); self.lock.flush()
            self.lock.seek(0)
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(self.lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            self.lock.close()
            raise ValueError("此工程正在被另一实例编辑，请先关闭它。") from exc

    def close(self):
        if not self.lock.closed:
            self.lock.close()

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.close()

    def save(self,project: Project) -> None:
        data=project.to_dict()
        self._collect_assets(data)
        existed=self.path.exists()
        with closing(sqlite3.connect(self.path)) as db:
            if existed:
                with closing(sqlite3.connect(self.path.with_suffix(".backup.sqlite"))) as backup:
                    db.backup(backup)
            with db:
                self._write_current(db, data)

    @staticmethod
    def _write_current(db, data):
        db.execute("CREATE TABLE IF NOT EXISTS project (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS snapshots (revision INTEGER PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL)")
        payload = json.dumps(data, ensure_ascii=False, allow_nan=False)
        db.execute("INSERT OR REPLACE INTO project VALUES (1,?)", (payload,))
        if data["published"]:
            revision = data["revision"]
            existing = db.execute("SELECT data FROM snapshots WHERE revision=?", (revision,)).fetchone()
            if existing and _snapshot_data(existing[0]) != data:
                raise ValueError("不能覆盖已冻结的布局版本。请建立新版本。")
            db.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?,?)",
                       (revision, payload, datetime.now(timezone.utc).isoformat()))

    def _collect_assets(self, data: dict, created=None) -> None:
        # Content-addressed copies retain originals and make projects movable.
        for ref in _asset_refs(data):
            original=_asset_path(ref["path"],self.path.parent)
            if original is not None and original.is_file():
                digest=checksum(original)
                if ref.get("sha256") and ref["sha256"] != digest:
                    raise ValueError(f"来源文件已改变，不能把旧材料/坐标记录绑定到新文件：{original.name}。请重新导入或定位原文件。")
                folder=self.path.parent/(self.path.stem+"_附件")
                folder.mkdir(exist_ok=True)
                target=original if original.resolve().parent==folder.resolve() else folder/(digest[:16]+"_"+original.name)
                if original.resolve()!=target.resolve() and not target.exists():
                    pending=target.with_suffix(target.suffix+".partial")
                    try:
                        shutil.copyfile(original,pending)
                        os.replace(pending,target)
                        if created is not None:
                            created.append(target)
                    finally:
                        pending.unlink(missing_ok=True)
                ref["path"]=target.relative_to(self.path.parent).as_posix()
                ref["sha256"]=digest
            else:
                ref["missing"]=True

    def copy_snapshots_from(self,source: ProjectStore) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            self._copy_snapshots(db, source)

    def _copy_snapshots(self, db, source, created=None):
        with closing(sqlite3.connect(f"{source.path.as_uri()}?mode=ro",uri=True)) as old:
            for revision,payload,timestamp in old.execute("SELECT revision,data,created_at FROM snapshots"):
                data=json.loads(payload)
                for ref in _asset_refs(data):
                    p=_asset_path(ref["path"],source.path.parent)
                    if p is not None:ref["path"]=str(p)
                self._collect_assets(data, created)
                db.execute("INSERT OR REPLACE INTO snapshots VALUES (?,?,?)",(revision,json.dumps(data,ensure_ascii=False,allow_nan=False),timestamp))

    def save_new_copy(self, project: Project, source: ProjectStore | None) -> None:
        """Publish a new database only after the current state and every revision are ready."""
        if self.path.exists():
            raise ValueError("另存请使用新文件名，避免覆盖已有工程。")
        assets = self.path.with_name(self.path.stem + "_附件")
        assets_existed = assets.exists()
        created = []
        try:
            with tempfile.TemporaryDirectory(dir=self.path.parent) as staging:
                pending = Path(staging) / "project.sqlite"
                data = project.to_dict()
                self._collect_assets(data, created)
                with closing(sqlite3.connect(pending)) as db, db:
                    self._write_current(db, data)
                    if source is not None:
                        self._copy_snapshots(db, source, created)
                _publish_new_database(pending, self.path)
        except Exception:
            for asset in created:
                asset.unlink(missing_ok=True)
            if not assets_existed and assets.is_dir() and not any(assets.iterdir()):
                assets.rmdir()
            raise

    def load(self) -> Project:
        with closing(sqlite3.connect(f"{self.path.as_uri()}?mode=ro",uri=True)) as db:
            if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise ValueError("工程数据库损坏，请从备份另存恢复。")
            row=db.execute("SELECT data FROM project WHERE id=1").fetchone()
        if not row:
            raise ValueError("文件不包含机播项目。")
        data=json.loads(row[0])
        for ref in _asset_refs(data):
            path=_asset_path(ref["path"],self.path.parent)
            if path is not None:ref["path"]=str(path)
        return Project.from_dict(data)

    def portable(self,target: str | Path) -> Path:
        target=Path(target)
        if not self.path.exists(): raise ValueError("请先保存工程。")
        with closing(sqlite3.connect(f"{self.path.as_uri()}?mode=ro",uri=True)) as db:
            payload=db.execute("SELECT data FROM project WHERE id=1").fetchone()[0]
        data=json.loads(payload)
        refs=_asset_refs(data)
        paths={self.path}
        # Include historical attachments referenced by frozen snapshots as well.
        with closing(sqlite3.connect(f"{self.path.as_uri()}?mode=ro",uri=True)) as db:
            for (snapshot,) in db.execute("SELECT data FROM snapshots"):
                old=json.loads(snapshot)
                refs.extend(_asset_refs(old))
        for ref in refs:
            p=_asset_path(ref["path"],self.path.parent)
            if p is None or not p.is_file(): raise ValueError(f"缺少附件，不能创建完整便携包：{ref['path']}")
            if not p.resolve().is_relative_to(self.path.parent): raise ValueError("请先保存工程，将附件收集到工程目录。")
            paths.add(p.resolve())
        pending=target.with_suffix(target.suffix+".partial")
        manifest={p.relative_to(self.path.parent).as_posix():checksum(p) for p in paths}
        with zipfile.ZipFile(pending,"w",zipfile.ZIP_DEFLATED) as z:
            for p in paths: z.write(p,p.relative_to(self.path.parent).as_posix())
            z.writestr("manifest.json",json.dumps(manifest,ensure_ascii=False,indent=2))
        os.replace(pending,target)
        return target
