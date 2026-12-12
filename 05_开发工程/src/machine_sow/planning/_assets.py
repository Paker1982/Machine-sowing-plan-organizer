"""Attachment collection and portable archives for SQLite projects."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path, PureWindowsPath


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def asset_path(value: str, base: Path) -> Path | None:
    """Keep foreign Windows paths intact for manual recovery on macOS."""
    if os.name != "nt" and (PureWindowsPath(value).drive or value.startswith("\\")):
        return None
    path = Path(value.replace("\\", "/"))
    return path if path.is_absolute() else base / path


def asset_refs(data: dict) -> list[dict]:
    return ([data["image"]] if data.get("image") else []) + data.get("sources", [])


def publish_new_file(staged: Path, target: Path) -> None:
    """Install an attachment or database without replacing a concurrent writer's file."""
    if os.name == "nt":
        staged.rename(target)
    elif sys.platform == "darwin":
        # Exclusive rename also works on macOS volumes without hard links.
        import ctypes

        rename = ctypes.CDLL(None, use_errno=True).renamex_np
        rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        if rename(os.fsencode(staged), os.fsencode(target), 0x4) != 0:  # RENAME_EXCL
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error), str(target))
    else:
        os.link(staged, target)


class AssetCollection:
    """One save, including historical revisions. Roll back only our own new files."""

    def __init__(self, database: Path):
        self.folder = database.with_name(database.stem + "_附件")
        self.created: list[Path] = []
        self.new_folder = False
        self.collected: dict[Path, tuple[Path, str]] = {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is not None:
            for path in self.created:
                path.unlink(missing_ok=True)
            if self.new_folder and self.folder.is_dir() and not any(self.folder.iterdir()):
                self.folder.rmdir()

    def collect(self, data: dict, source_directory: Path) -> None:
        for ref in asset_refs(data):
            original = asset_path(ref["path"], source_directory)
            if original is None or not original.is_file():
                ref["missing"] = True
                if original is not None:
                    ref["path"] = (
                        original.relative_to(self.folder.parent).as_posix()
                        if original.is_relative_to(self.folder.parent)
                        else str(original)
                    )
                continue
            collected = self.collected.get(original)
            digest = collected[1] if collected else checksum(original)
            if ref.get("sha256") and ref["sha256"] != digest:
                raise ValueError(
                    f"来源文件已改变，不能把旧材料/坐标记录绑定到新文件：{original.name}。请重新导入或定位原文件。"
                )
            target = collected[0] if collected else self._copy(original, digest)
            self.collected[original] = target, digest
            ref["path"] = target.relative_to(self.folder.parent).as_posix()
            ref["sha256"] = digest
            ref.pop("missing", None)

    def _copy(self, original: Path, digest: str) -> Path:
        if not self.folder.exists():
            self.folder.mkdir()
            self.new_folder = True
        if self.folder.resolve() != self.folder:
            raise ValueError("附件目录不能重定向到其他位置。")
        if original.parent == self.folder and not original.is_symlink():
            return original
        prefix = digest[:16] + "_"
        name = original.name if original.name.startswith(prefix) else prefix + original.name
        target = self.folder / name
        if target.exists():
            if target.is_symlink() or not target.is_file() or checksum(target) != digest:
                raise ValueError(f"同名附件的内容不符，请核对原件或换一个工程名：{name}")
            return target
        with tempfile.TemporaryDirectory(dir=self.folder) as staging:
            pending = Path(staging) / "attachment"
            shutil.copyfile(original, pending)
            if checksum(pending) != digest:
                raise ValueError(f"复制期间附件发生改变，请重新保存：{original.name}")
            publish_new_file(pending, target)
            self.created.append(target)
        return target


def write_portable(database: Path, refs: list[dict], target: Path) -> None:
    """Hash the actual archived bytes, checking every current and historical reference."""
    paths: dict[Path, str | None] = {database: None}
    for ref in refs:
        path = asset_path(ref["path"], database.parent)
        if path is None or not path.is_file():
            raise ValueError(f"缺少附件，不能创建完整便携包：{ref['path']}")
        if (
            not path.resolve().is_relative_to(database.parent)
            or ".." in path.parts
            or PureWindowsPath(ref["path"]).anchor
        ):
            raise ValueError("请先保存工程，将附件收集到工程目录。")
        expected = ref.get("sha256")
        if expected and paths.get(path) and expected != paths[path]:
            raise ValueError(f"附件校验值冲突：{path.name}")
        paths[path] = expected or paths.get(path)

    protected = {p.resolve() for p in paths}
    protected.update(
        (database.with_suffix(".backup.sqlite"), database.with_suffix(database.suffix + ".lock"))
    )
    if target.resolve() in protected or (
        target.is_file() and any(p.is_file() and target.samefile(p) for p in protected)
    ):
        raise ValueError("便携包不能覆盖工程、备份、锁文件或附件，请选择其他文件名。")

    manifest = {}
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        pending = Path(staging) / "portable.zip"
        with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED) as archive:
            for path, expected in paths.items():
                name = path.relative_to(database.parent).as_posix()
                info = zipfile.ZipInfo.from_file(path, name)
                info.compress_type = zipfile.ZIP_DEFLATED
                digest = hashlib.sha256()
                with path.open("rb") as src, archive.open(info, "w") as dst:
                    for chunk in iter(lambda: src.read(1024 * 1024), b""):
                        dst.write(chunk)
                        digest.update(chunk)
                manifest[name] = digest.hexdigest()
                if expected and expected != manifest[name]:
                    raise ValueError(f"附件已改变，不能创建完整便携包：{path.name}")
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        os.replace(pending, target)
