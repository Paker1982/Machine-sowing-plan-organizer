"""Project file commands: new, open, save, backup restore, portable package and export."""

from __future__ import annotations

import json
from datetime import datetime
from itertools import count
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from .export import export_coordinates, export_workbook
from .geometry import Cancelled
from .imagery import read_preview
from .map_render import render_map
from .models import Project
from .output import atomic_output
from .sowing import validate_for_export
from .store import ProjectStore
from .trial_report import incomplete_sites


def _result_directory(directory, revision):
    name = f"机播结果_v{revision}_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    for number in count(1):
        path = Path(directory) / (name if number == 1 else f"{name}_{number}")
        try:
            path.mkdir()
        except FileExistsError:
            continue
        return path


class FileActionsMixin:
    """Commands that move a project between memory, SQLite files and export folders."""

    def _finish_drawing_first(self):
        if not (self.canvas.points or self.canvas.edit_key):
            return False
        self.tabs.setCurrentWidget(self.canvas)
        self.error("地图上还有未完成的操作。请先完成绘制或编辑，或按 Esc 取消，再继续。")
        self.canvas.setFocus()
        return True

    def can_discard(self):
        if self.thread:
            self.error("请先完成或取消当前任务。")
            return False
        if self._finish_drawing_first():
            return False
        if not self.dirty and not self.pending:
            return True
        answer = QMessageBox.question(
            self,
            "未保存修改",
            "是否保存当前项目？",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        if answer == QMessageBox.Save:
            return self.save()
        return answer == QMessageBox.Discard

    def new_project(self):
        if not self.can_discard():
            return
        name, ok = QInputDialog.getText(self, "新建项目", "项目名称（年份 / 地点 / 田块）")
        if not ok:
            return
        self._activate_project(Project(name=name.strip() or "未命名项目"), None)

    def _activate_project(self, project, store):
        """Switch only if the new project can be displayed, including its saved geometry."""
        previous, selected = self.project, self.selected_uid
        dirty, pending = self.dirty, self.pending
        if pending:
            exact, displayed = self._exact_values, self._displayed_values
            draft = [widget.value() for widget in self.inputs.values()]
            draft_spacing = self.spacing.value()
            options = [self.ports, self.machine_start, self.field_start, self.field_mode]
            draft_indexes = [widget.currentIndex() for widget in options]
        self.project = project
        self.selected_uid = None
        self.dirty = self.pending = False
        try:
            self.sync_image()
            self.refresh(True)
        except Exception:
            self.project, self.selected_uid = previous, selected
            self.dirty = dirty
            self.sync_image()
            self.refresh(True)
            if pending:
                self._exact_values, self._displayed_values = exact, displayed
                for widget, value in zip(self.inputs.values(), draft, strict=True):
                    widget.setValue(value)
                self.spacing.setValue(draft_spacing)
                for widget, index in zip(options, draft_indexes, strict=True):
                    widget.setCurrentIndex(index)
                self.parameters_changed()
            raise
        if self.store and self.store is not store:
            self.store.close()
        self.store = store
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.show_workspace()

    def open_project(self):
        if not self.can_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "打开工程", "", "机播工程 (*.sqlite)")
        if path:
            self.open_path(path)

    def open_path(self, path):
        store = None
        try:
            if self.store and self.store.path == Path(path).resolve():
                store = self.store
            else:
                store = ProjectStore(path)
            self._activate_project(store.load(), store)
        except Exception as exc:
            if store and store is not self.store:
                store.close()
            self.error(exc)

    def sync_image(self):
        for item in (self.canvas.base_image, self.canvas.tile):
            if item and item.scene():
                self.canvas.scene().removeItem(item)
        self.canvas.base_image = None
        self.canvas.tile = None
        if self.project.image:
            try:
                pixels, t = read_preview(self.project.image)
                self.canvas.set_image(pixels, t)
            except Exception as exc:
                self.error("底图不可读取，几何及材料仍保留。可重新定位同一底图。\n" + str(exc))

    def save(self):
        if self._finish_drawing_first():
            return False
        if self.pending and not self.apply_parameters():
            return False
        if not self.store:
            return self.save_as()
        try:
            self.store.save(self.project)
            self.project = self.store.load()
            self.dirty = False
            self.refresh(layout_changed=False)
            return True
        except Exception as exc:
            self.error(exc)
            return False

    def save_as(self):
        if self._finish_drawing_first():
            return False
        if self.pending and not self.apply_parameters():
            return False
        return self._save_copy(self.project, self.store)

    def _save_copy(self, project, source, *, restoring=False):
        path, _ = QFileDialog.getSaveFileName(
            self, "另存工程", project.name + ".sqlite", "机播工程 (*.sqlite)"
        )
        if not path:
            return False
        if not restoring and self.store and self.store.path == Path(path).resolve():
            return self.save()
        store = None
        try:
            store = ProjectStore(path)
            store.save_new_copy(project, source)
            saved = store.load()
            if restoring:
                self._activate_project(saved, store)
            else:
                if self.store:
                    self.store.close()
                self.store = store
                self.project = saved
                self.dirty = self.pending = False
                self.refresh()
            return True
        except Exception as exc:
            if store and store is not self.store:
                store.close()
            self.error(exc)
            return False

    def restore_backup(self):
        if not self.can_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "读取备份", "", "项目备份 (*.backup.sqlite *.sqlite)")
        if not path:
            return
        try:
            with ProjectStore(path) as source:
                self._save_copy(source.load(), source, restoring=True)
        except Exception as exc:
            self.error(exc)

    def portable(self):
        if not self.save():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出便携项目包", self.project.name + "_项目.zip", "ZIP (*.zip)"
        )
        if path:
            try:
                self.store.portable(path)
                QMessageBox.information(
                    self, "便携包已保存", "完整解压后打开其中的 .sqlite 文件，附件保持同目录。"
                )
            except Exception as exc:
                self.error(exc)

    def export_results(self):
        if self._finish_drawing_first():
            return False
        if self.thread:
            self.error("请先完成当前任务。")
            return
        if self.pending and not self.apply_parameters():
            return
        try:
            validate_for_export(self.project)
        except Exception as exc:
            self.error(exc)
            return
        incomplete = incomplete_sites(self.project)
        if incomplete:
            details = "、".join(incomplete[:6]) + (" 等" if len(incomplete) > 6 else "")
            if (
                QMessageBox.question(
                    self,
                    "试验设计位置不全",
                    f"{details} 的试验位置不全。建议按原表重新设计受影响的地点。仍要按当前分配导出并冻结吗？",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
        if not self.save():
            return
        directory = QFileDialog.getExistingDirectory(self, "选择结果存放目录")
        if not directory:
            return
        try:
            target = _result_directory(directory, self.project.revision)
        except OSError as exc:
            self.error(exc)
            return

        current = self.project
        snapshot = current.clone()
        if not snapshot.published:
            snapshot.published = True
            snapshot.history.append({"导出目录": str(target), "布局版本": snapshot.revision})

        def done(folder):
            if self.project is not current or self.dirty or self.pending:
                self.error("导出期间工程已改变，请重新导出。此次结果未定稿。")
                return
            self._finish_export(snapshot, folder)

        self.run_task("生成装种表和坐标表…", lambda stop: _write_tables(snapshot, target, stop), done)

    def _finish_export(self, snapshot, folder):
        # Qt painting stays on the GUI thread. Use the very same frozen snapshot
        # as the worker, never a later view of the editable project.
        saved = False
        try:
            render_map(snapshot, folder / "规划图.png", folder / "规划图.pdf")
            with atomic_output(folder / "导出完成.txt") as marker:
                marker.write_text(
                    f"项目 {snapshot.uid}\n布局 v{snapshot.revision}\n所有结果来自同一布局快照。\n",
                    encoding="utf-8",
                )
                self.store.save(snapshot)
                saved = True
                self.project = snapshot
                self.dirty = False
        except Exception as exc:
            if saved:
                self.refresh(layout_changed=False)
                self.error(f"工程已冻结，结果目录未能完成确认。请重新导出。\n{exc}")
            else:
                self.error(f"结果未完成，未写入完成标记。\n{exc}")
            return
        self.refresh(layout_changed=False)
        QMessageBox.information(self, "已导出并冻结", str(folder))


def _write_tables(snapshot, target, cancelled):
    export_workbook(snapshot, target / "分区_机播方案.xlsx", cancelled)
    export_coordinates(snapshot, target / "小区坐标.csv", cancelled)
    if cancelled():
        raise Cancelled("导出已取消，未冻结项目。")
    with atomic_output(target / "项目快照.json") as pending:
        data = json.dumps(snapshot.to_dict(), ensure_ascii=False, indent=2, allow_nan=False)
        pending.write_text(data, encoding="utf-8")
        if cancelled():
            raise Cancelled("导出已取消，未冻结项目。")
    return target
