"""Project file commands: new, open, save, backup restore, portable package and export."""
from __future__ import annotations

import json
from datetime import datetime
from itertools import count
from pathlib import Path

from PySide6.QtWidgets import QFileDialog,QInputDialog,QMessageBox

from .models import Project
from .geometry import Cancelled
from .imagery import read_preview
from .store import ProjectStore
from .sowing import validate_for_export
from .export import export_workbook,export_coordinates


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

    def can_discard(self):
        if self.thread:self.error("请先完成或取消当前任务。");return False
        if not self.dirty and not self.pending:return True
        answer=QMessageBox.question(self,"未保存修改","是否保存当前项目？",QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel)
        if answer==QMessageBox.Save:return self.save()
        return answer==QMessageBox.Discard

    def new_project(self):
        if not self.can_discard():return
        name,ok=QInputDialog.getText(self,"新建项目","项目名称（年份 / 地点 / 田块）")
        if not ok:return
        if self.store:self.store.close();self.store=None
        self.project=Project(name=name.strip() or "未命名项目");self.selected_uid=None;self.undo_stack=[];self.redo_stack=[];self.dirty=False;self.pending=False
        self.sync_image();self.refresh(True)

    def open_project(self):
        if not self.can_discard():return
        path,_=QFileDialog.getOpenFileName(self,"打开工程","","机播工程 (*.sqlite)")
        if path:self.open_path(path)

    def open_path(self,path):
        if self.store and self.store.path==Path(path).resolve():return
        store=None
        try:
            store=ProjectStore(path);project=store.load()
            if self.store:self.store.close()
            self.store=store;self.project=project;self.dirty=False;self.pending=False;self.undo_stack=[];self.redo_stack=[];self.selected_uid=None
            self.sync_image();self.refresh(True)
        except Exception as exc:
            if store and store is not self.store:store.close()
            self.error(exc)

    def sync_image(self):
        for item in (self.canvas.base_image,self.canvas.tile):
            if item and item.scene():self.canvas.scene().removeItem(item)
        self.canvas.base_image=None;self.canvas.tile=None
        if self.project.image:
            try:
                pixels,t=read_preview(self.project.image);self.canvas.set_image(pixels,t)
            except Exception as exc:self.error("底图不可读取，几何及材料仍保留。可重新定位同一底图。\n"+str(exc))

    def save(self):
        if self.pending and not self.apply_parameters():return False
        if not self.store:return self.save_as()
        try:
            self.store.save(self.project);self.project=self.store.load();self.dirty=False;self.refresh(layout_changed=False);return True
        except Exception as exc:self.error(exc);return False

    def save_as(self):
        if self.pending and not self.apply_parameters():return False
        return self._save_copy(self.project, self.store)

    def _save_copy(self, project, source, *, restoring=False):
        path,_=QFileDialog.getSaveFileName(self,"另存工程",project.name+".sqlite","机播工程 (*.sqlite)")
        if not path:return False
        if not restoring and self.store and self.store.path==Path(path).resolve():return self.save()
        store=None
        try:
            store=ProjectStore(path)
            store.save_new_copy(project, source)
            saved=store.load()
        except Exception as exc:
            if store:store.close()
            self.error(exc);return False
        if self.store:self.store.close()
        self.store=store;self.project=saved;self.dirty=False;self.pending=False
        if restoring:
            self.undo_stack.clear();self.redo_stack.clear();self.selected_uid=None
            self.sync_image()
        self.refresh(fit=restoring)
        return True

    def restore_backup(self):
        if not self.can_discard():return
        path,_=QFileDialog.getOpenFileName(self,"读取备份","","项目备份 (*.backup.sqlite *.sqlite)")
        if not path:return
        try:
            with ProjectStore(path) as source:
                self._save_copy(source.load(), source, restoring=True)
        except Exception as exc:self.error(exc)

    def portable(self):
        if not self.save():return
        path,_=QFileDialog.getSaveFileName(self,"导出便携项目包",self.project.name+"_项目.zip","ZIP (*.zip)")
        if path:
            try:self.store.portable(path);QMessageBox.information(self,"便携包已保存","完整解压后打开其中的 .sqlite 文件，附件保持同目录。")
            except Exception as exc:self.error(exc)

    def export_results(self):
        if self.pending and not self.apply_parameters():return
        try:validate_for_export(self.project)
        except Exception as exc:self.error(exc);return
        if not self.save():return
        directory=QFileDialog.getExistingDirectory(self,"选择结果存放目录")
        if not directory:return
        try:target=_result_directory(directory, self.project.revision)
        except OSError as exc:self.error(exc);return
        snapshot=self.project.clone();snapshot.published=True
        def work(stop):
            export_workbook(snapshot,target/"分区_机播方案.xlsx",stop)
            if stop():raise Cancelled("导出已取消，未冻结项目。")
            export_coordinates(snapshot,target/"小区坐标.csv")
            if stop():raise Cancelled("导出已取消，未冻结项目。")
            (target/"项目快照.json").write_text(json.dumps(snapshot.to_dict(),ensure_ascii=False,indent=2),encoding="utf-8")
            return target
        def done(folder):
            try:
                self.render_map(folder/"规划图.png",folder/"规划图.pdf")
                snapshot.history.append({"导出目录":str(folder),"布局版本":snapshot.revision})
                # Each export is immutable; repeating an unchanged export preserves its saved snapshot.
                if self.project.published:snapshot.history=self.project.history
                self.store.save(snapshot);self.project=self.store.load();self.dirty=False;self.refresh(layout_changed=False)
                (folder/"导出完成.txt").write_text(f"项目 {snapshot.uid}\n布局 v{snapshot.revision}\n所有结果来自同一布局快照。\n",encoding="utf-8")
                QMessageBox.information(self,"已导出并冻结",str(folder))
            except Exception as exc:self.error("结果未完成，未写入完成标记："+str(exc))
        self.run_task("生成装种表和坐标表…",work,done)
