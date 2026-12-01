from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import sys

from PySide6.QtCore import QTimer, QEvent
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QSplitter,QLabel,QPushButton,QDoubleSpinBox,QSpinBox,
    QComboBox,QTabWidget,QFileDialog,QMessageBox,QInputDialog,QDialog,QDialogButtonBox,QPlainTextEdit)

from .. import __version__
from .models import Project,LayoutParameters
from .geometry import generate_layout,apply_layout,statistics
from .imagery import crs_label
from .materials import read_source,allocate,apply_allocation
from .sowing import generate_plan_from_layout
from .canvas import FieldCanvas,mode_hint
from .dialogs import ImportDialog,LegacyDialog
from .map_render import render_map
from .map_toolbar import MapToolbar
from .record_table import RecordTable
from .panels import RegionPanel,WorkflowPanel
from .tasks import TaskRunnerMixin
from .file_actions import FileActionsMixin
from .geometry_actions import GeometryActionsMixin


class MainWindow(TaskRunnerMixin,FileActionsMixin,GeometryActionsMixin,QMainWindow):
    """Main planning window. Panels build widgets; the mixins hold file, geometry and task commands."""

    def __init__(self):
        super().__init__()
        self.project=Project();self.store=None;self.dirty=False;self.undo_stack=[];self.redo_stack=[]
        self.loading=False;self.pending=False;self.selected_uid=None;self.thread=None;self.worker=None;self.progress=None
        self.setWindowTitle(f"田间机播规划 · V{__version__}");self.resize(1440,920)
        self._selecting_from_map = False
        self._build_ui();self.refresh()

    def _build_ui(self):
        self._build_menus()
        central=QWidget();root=QVBoxLayout(central);self.setCentralWidget(central)
        self.banner=QLabel();self.banner.setWordWrap(True);self.banner.setStyleSheet("padding:8px;background:#e2eee8;color:#164f44;");root.addWidget(self.banner)
        split=QSplitter();root.addWidget(split,1)
        self.tabs=QTabWidget();self.canvas=FieldCanvas()
        self.left_panel=RegionPanel(self);split.addWidget(self.left_panel)
        self.tabs.addTab(self.canvas,"地图")
        self.table = RecordTable()
        self.table.setSelectionBehavior(RecordTable.SelectRows)
        self.table.selectionModel().selectionChanged.connect(self.table_selected)
        self.tabs.addTab(self.table,"小区与材料")
        self.events = RecordTable()
        self.tabs.addTab(self.events,"装种顺序预览")
        split.addWidget(self.tabs)
        self.workflow=WorkflowPanel(self);self.workflow.setMinimumWidth(300);split.addWidget(self.workflow);split.setSizes([200,880,330])
        self.map_toolbar=MapToolbar(self);self.addToolBar(self.map_toolbar)
        # Older code and tests address these widgets on the window directly.
        for name in ("regions","locked","exclusions"):setattr(self,name,getattr(self.left_panel,name))
        for name in ("inputs","width_label","ports","spacing","machine_start","field_start","field_mode","coordinate_label","coordinate_button"):
            setattr(self,name,getattr(self.workflow,name))
        self.parameter_scroll=self.workflow.scroll;self.label_choice=self.map_toolbar.label_choice
        self.label_choice.currentTextChanged.connect(self.change_labels)
        self.summary=QLabel();root.addWidget(self.summary)
        self.canvas.polygonFinished.connect(self.accept_polygon);self.canvas.geometryEdited.connect(self.accept_edit)
        self.canvas.pairFinished.connect(self.accept_pair);self.canvas.plotSelected.connect(self.map_selected)
        self.canvas.positionChanged.connect(lambda x,y:self.statusBar().showMessage(f"X {x:.3f}  Y {y:.3f} {'m' if self.project.scale_ready else '像素参照'}  |  {mode_hint(self.canvas.mode)}"))
        self.canvas.modeChanged.connect(lambda mode:self.statusBar().showMessage(mode_hint(mode)))
        self.tile_timer=QTimer(self);self.tile_timer.setSingleShot(True);self.tile_timer.setInterval(300);self.tile_timer.timeout.connect(self.reload_tile)
        self._tile_generation = 0
        self._tile_request = None
        self._tile_queued = False
        self._last_tile = None
        self.canvas.viewportChanged.connect(self.schedule_tile)
        for control in self.findChildren(QDoubleSpinBox)+self.findChildren(QSpinBox)+self.findChildren(QComboBox):
            control.installEventFilter(self)

    def _build_menus(self):
        file_menu=self.menuBar().addMenu("项目")
        for title,callback,shortcut in [("新建",self.new_project,QKeySequence.New),("打开工程",self.open_project,QKeySequence.Open),("保存",self.save,QKeySequence.Save),
            ("另存为",self.save_as,QKeySequence.SaveAs),("从备份另存恢复",self.restore_backup,None),("导出便携项目包",self.portable,None)]:
            action=file_menu.addAction(title);action.triggered.connect(callback)
            if shortcut is not None:action.setShortcuts(QKeySequence.keyBindings(shortcut))
        edit=self.menuBar().addMenu("编辑")
        for title,callback,shortcut in [("撤销",self.undo,QKeySequence.Undo),("重做",self.redo,QKeySequence.Redo)]:
            a=edit.addAction(title);a.triggered.connect(callback);a.setShortcuts(QKeySequence.keyBindings(shortcut))
        if sys.platform == "darwin":
            # Native macOS menu bars expose menus, not standalone top-level commands.
            self.tools_menu=self.menuBar().addMenu("工具")
            self.tools_menu.addAction("原机播模块",lambda:LegacyDialog(self).exec())
            self.help_menu=self.menuBar().addMenu("帮助")
            self.help_menu.addAction("操作说明",self.help)
        else:
            self.menuBar().addAction("原机播模块",lambda:LegacyDialog(self).exec())
            self.menuBar().addAction("操作说明",self.help)

    def eventFilter(self,watched,event):
        if event.type()==QEvent.Wheel and isinstance(watched,(QDoubleSpinBox,QSpinBox,QComboBox)):
            # Scrolling the parameter panel must not silently edit agronomic data.
            event.ignore()
            return True
        return super().eventFilter(watched,event)

    def region(self):
        return next((r for r in self.project.regions if r.uid==self.selected_uid),None)

    def error(self,message):QMessageBox.warning(self,"请检查",str(message))

    def checkpoint(self):
        self.undo_stack.append(self.project.clone());self.undo_stack=self.undo_stack[-30:];self.redo_stack=[]
        self.project.begin_edit();self.dirty=True

    def refresh(self,fit=False, *, layout_changed=True, appearance_region=None):
        self.loading=True
        current=self.selected_uid
        self.regions.clear()
        for r in self.project.regions:self.regions.addItem(f"{r.name} · {len(r.plots)} 区"+(" 🔒" if r.locked else "")+(" *待重算" if r.stale else ""))
        index=next((i for i,r in enumerate(self.project.regions) if r.uid==current),0 if self.project.regions else -1)
        self.regions.setCurrentRow(index);self.selected_uid=self.project.regions[index].uid if index>=0 else None
        self.exclusions.clear()
        for i,e in enumerate(self.project.exclusions):self.exclusions.addItem(f"{i+1}. {e['kind']}")
        self.populate_parameters()
        if layout_changed:
            self.canvas.refresh(self.project)
            self._layout_stats = statistics(self.project)
        else:
            self.canvas.reset_interaction()
            if appearance_region is not None:
                self.canvas.update_region_appearance(self.project, appearance_region)
        if layout_changed or appearance_region is not None:
            records = [{"分区":r.name,"小区编号":p.number,"作业块":p.block,
                        "材料":p.material["name"] if p.material else "未分配","种植行数":len(p.row_lines),
                        "空间行":p.grid_row,"空间列":p.grid_col,"小区ID":p.uid}
                       for r in self.project.regions for p in r.plots]
            self._plot_rows = {record["小区ID"]: i for i, record in enumerate(records)}
            self.table.replace(records)
        self.events.replace([], keep_headers=True)
        stats = self._layout_stats
        areas = " | ".join(f"{region.name}：占地 {row['占地面积_m2']:.1f} m²，未利用 {row['未利用面积_m2']:.1f} m²"
                           for region, row in zip(self.project.regions, stats["regions"]))
        self.summary.setText(f"合计 {stats['plots']} 个小区 / {stats['rows']} 条种植行；未安排材料 {len(self.project.unassigned)} 条。 "+areas)
        self.banner.setText(f"{self.project.name} · 布局 v{self.project.revision} · {'已冻结' if self.project.published else '草稿'} · {'未保存' if self.dirty else '已保存/新建'}"+(" · 有分区待重算" if any(r.stale for r in self.project.regions) else ""))
        self.coordinate_label.setText(self.project.coordinate_source+"\n"+(crs_label(self.project.crs) if self.project.scale_ready else "未标定图片坐标")+("\n尚未标定，不能计算米制容量" if not self.project.scale_ready else ""))
        self.setWindowTitle(f"{'* ' if self.dirty else ''}{self.project.name} — 田间机播规划 V{__version__}")
        self.workflow.update_steps(self.project,self.region(),self.pending,self.dirty);self.workflow.set_pending(self.pending)
        self.loading=False
        if fit:self.canvas.fit_all()

    def coordinate_details(self):
        dialog=QDialog(self);dialog.setWindowTitle("完整坐标详情");dialog.resize(720,480)
        layout=QVBoxLayout(dialog);editor=QPlainTextEdit();editor.setReadOnly(True)
        image=self.project.image or {}
        text=(f"坐标来源：{self.project.coordinate_source}\n"
              f"计算单位：{'米' if self.project.scale_ready else '未标定像素参照'}\n\n"
              f"工程完整坐标定义（原样保存）：\n{self.project.crs or '无地理参照，仅局部坐标'}\n\n"
              f"影像源坐标定义：\n{image.get('source_crs') or '无'}\n\n"
              f"控制点目标坐标定义：\n{image.get('control_crs') or '无'}\n\n"
              "简短名称仅供阅读；坐标转换始终使用工程内完整定义。像元大小或拟合残差不代表绝对定位精度。")
        editor.setPlainText(text);layout.addWidget(editor)
        copy=QPushButton("复制全部详情");copy.clicked.connect(lambda:QApplication.clipboard().setText(text));layout.addWidget(copy)
        buttons=QDialogButtonBox(QDialogButtonBox.Close);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        dialog.exec()

    def populate_parameters(self):
        r=self.region();self.pending=False
        if not r:return
        for key,widget in self.inputs.items():widget.setValue(getattr(r.parameters,key))
        self.ports.setCurrentText(str(r.port_count));self.spacing.setValue(r.machine_spacing);self.machine_start.setCurrentText(r.machine_start)
        self.field_start.setCurrentText(r.field_start);self.field_mode.setCurrentIndex(0 if r.field_mode=="serpentine" else 1)
        self.locked.setChecked(r.locked);self.width_label.setText(f"{r.parameters.plot_width:.3f} m")
        for widget in [*self.inputs.values(),self.ports,self.spacing,self.machine_start,self.field_start,self.field_mode]:widget.setEnabled(not r.locked)

    def select_region(self,index):
        if self.loading:return
        if self.pending and self.region():
            if not self.apply_parameters():
                self.loading=True;self.regions.setCurrentRow(next(i for i,r in enumerate(self.project.regions) if r.uid==self.selected_uid));self.loading=False;return
        self.selected_uid=self.project.regions[index].uid if index>=0 else None
        self.loading = True
        self.regions.setCurrentRow(index)
        self.populate_parameters()
        self.loading = False
        if self.canvas.mode == "nodes":
            self.canvas.set_mode("pan")
        self.workflow.update_steps(self.project, self.region(), self.pending, self.dirty)

    def parameters_changed(self,*args):
        if self.loading or not self.region():return
        self.pending=True
        width=self.inputs['row_spacing'].value()*self.inputs['rows_per_plot'].value()
        self.width_label.setText(f"{width:.3f} m")
        self.banner.setText("参数已修改，尚未生效：点右下“一键排列当前分区”应用并重排；切换分区时也会先应用。地图仍是旧参数的结果。")
        self.workflow.set_pending(True);self.workflow.update_steps(self.project,self.region(),True,self.dirty)

    def apply_parameters(self):
        r=self.region()
        if not r:self.error("请先创建并选择分区。");return False
        if not self.pending:return True
        if r.locked:self.error("当前分区已锁定，请先解锁。");return False
        try:
            params=LayoutParameters(**{key:widget.value() for key,widget in self.inputs.items()});params.validate()
        except ValueError as exc:self.error(exc);return False
        self.checkpoint()
        geometry_changed = params != r.parameters
        if geometry_changed:r.stale=True
        r.parameters=params;r.port_count=int(self.ports.currentText());r.machine_spacing=self.spacing.value();r.machine_start=self.machine_start.currentText()
        r.field_start=self.field_start.currentText();r.field_mode="serpentine" if self.field_mode.currentIndex()==0 else "row_restart"
        self.pending=False;self.refresh(layout_changed=geometry_changed);return True

    def calculate(self):
        if not self.apply_parameters():return
        r=self.region()
        if not r:return
        snapshot=self.project.clone()
        def done(result):
            region,changes=result
            if changes["removed"] and any(p.material for p in self.region().plots):
                if QMessageBox.question(self,"确认布局变化",f"保留 {changes['retained']}，新增 {changes['added']}，删除 {changes['removed']} 个小区。\n{len(changes['unassigned'])} 条材料转入未安排；其余分区保持原样。是否应用？")!=QMessageBox.Yes:return
            self.checkpoint();apply_layout(self.project,region,changes);self.refresh()
        self.run_task("正在排列完整小区…",lambda stop:generate_layout(snapshot,r.uid,stop),done)

    def import_material(self):
        if not self.apply_parameters():return
        r=self.region()
        path,_=QFileDialog.getOpenFileName(self,"导入材料到 "+r.name,"","材料 (*.xlsx *.csv)")
        if not path:return
        try:
            sheet=None
            if Path(path).suffix.lower()==".xlsx":
                from openpyxl import load_workbook
                wb=load_workbook(path,read_only=True);names=wb.sheetnames;wb.close()
                if len(names)>1:
                    sheet,ok=QInputDialog.getItem(self,"材料工作表","选择工作表",names,editable=False)
                    if not ok:return
            columns,rows,source=read_source(path,sheet)
            dialog=ImportDialog(columns,rows,source,self)
            if dialog.exec()!=QDialog.Accepted:return
            allocation=allocate(self.project,r.uid,rows,source,dialog.name.currentText(),dialog.identity.currentText() if dialog.identity.currentIndex() else "",dialog.number.currentText() if dialog.number.currentIndex() else "")
            if QMessageBox.question(self,"确认材料分配",f"将分配 {len(allocation['assignments'])} 个小区，{len(allocation['unassigned'])} 条未安排。\n当前分区旧分配将保留在历史替换记录中。是否应用？")!=QMessageBox.Yes:return
            self.checkpoint();apply_allocation(self.project,r.uid,allocation);self.refresh(layout_changed=False, appearance_region=r)
        except Exception as exc:
            self.checkpoint();self.project.import_state="failed";self.project.import_errors=[str(exc)];self.refresh(layout_changed=False);self.error(exc)

    def clear_import_failure(self):
        if self.project.import_state!="failed":return
        self.checkpoint();self.project.history.append({"撤回失败导入":self.project.import_errors});self.project.import_state="loaded" if self.project.sources else "not_requested";self.project.import_errors=[];self.refresh(layout_changed=False)

    def preview_events(self):
        if not self.apply_parameters():return
        try:
            records=generate_plan_from_layout(self.project);self.events.replace(records);self.tabs.setCurrentIndex(2)
        except Exception as exc:self.error(exc)

    def block_start(self):
        if not self.apply_parameters():return
        r=self.region()
        if not r:return
        keys=sorted({str(p.block)+(f".列{p.grid_col+1}" if r.parameters.side_gap else "") for p in r.plots})
        if not keys:self.error("请先生成小区。");return
        key,ok=QInputDialog.getItem(self,"作业块","选择作业块",keys,editable=False)
        if not ok:return
        value,ok=QInputDialog.getItem(self,"作业块起点","局部网格中的起点（+X 沿行长；+Y 横跨种植行）",["左上","右上","左下","右下"],editable=False)
        if ok:self.checkpoint();r.block_starts[key]=value;self.refresh(layout_changed=False)

    def save_template(self):
        if not self.apply_parameters():return
        name,ok=QInputDialog.getText(self,"保存模板","模板名称")
        if ok and name.strip():self.checkpoint();self.project.templates[name.strip()]=asdict(self.region().parameters);self.refresh(layout_changed=False)

    def load_template(self):
        if not self.region():return
        if not self.project.templates:self.error("当前项目还没有参数模板。");return
        name,ok=QInputDialog.getItem(self,"套用模板","模板",list(self.project.templates),editable=False)
        if ok:
            self.loading=True
            for key,value in self.project.templates[name].items():self.inputs[key].setValue(value)
            self.loading=False;self.parameters_changed()

    def change_labels(self,value):
        self.canvas.label_mode = value
        if not self.loading:
            self.canvas.reset_interaction()
            self.canvas.update_labels(self.project)

    def map_selected(self,uid):
        row = self._plot_rows.get(uid)
        if row is not None:
            # Avoid feeding a map click back into ensureVisible on the canvas.
            self._selecting_from_map = True
            try:
                self.table.selectRow(row)
            finally:
                self._selecting_from_map = False

    def table_selected(self):
        if self.loading or self._selecting_from_map:
            return
        row = self.table.currentRow()
        if row >= 0:
            self.canvas.select_plot(self.table.rows.records[row]["小区ID"])

    def undo(self):
        if self.thread or not self.undo_stack:return
        self.redo_stack.append(self.project.clone());previous=self.undo_stack.pop()
        previous.revision=max(previous.revision,self.project.revision)+(1 if self.project.published else 0);previous.published=False
        self.project=previous;self.dirty=True;self.pending=False;self.sync_image();self.refresh()

    def redo(self):
        if self.thread or not self.redo_stack:return
        self.undo_stack.append(self.project.clone());new=self.redo_stack.pop()
        new.revision=max(new.revision,self.project.revision);new.published=False
        self.project=new;self.dirty=True;self.pending=False;self.sync_image();self.refresh()

    def help(self):
        QMessageBox.information(self,"操作说明",
            "1. 新建项目，载入底图并标定，或直接建立米制矩形田块。\n"
            "2. 逐点画田界，再画 A/B 分区；右键或 Enter 完成，退格退一点，Esc 取消。\n"
            "3. 选择分区，在右侧②填写行长、行距、几行区、走道和机具实际行距；点右下“一键排列当前分区”（自动应用参数）。\n"
            "4. 分区锁定后不受其他分区重算影响。编辑节点后右键应用。\n"
            "5. 导入材料到当前分区；每小区一份材料，自动展开到各实际种植行。\n"
            "6. 预览装种顺序，保存工程，再导出定稿。需保留工程及同目录附件。\n"
            "右侧四个步骤的 ✓ / ● / ○ 表示已完成、当前该做、未开始。地图快捷键（先点一下地图）：V 平移、B 画田界、R 画分区、E 编辑分区、M 测距、F 适应全图。\n\n"
            "方向约定：角度 0° 的种植行沿 +X；90° 沿 +Y。旧机播的局部网格上→下对应种植方向，左→右对应横向。\n"
            "普通图片标尺与控制点拟合不代表测绘精度。本版不生成导航指令。")

    def closeEvent(self,event):
        if not self.can_discard():event.ignore();return
        self.tile_timer.stop()
        self._tile_generation += 1
        self._tile_queued = False
        if self.store:self.store.close()
        event.accept()

    def render_map(self,png,pdf):
        return render_map(self.project,png,pdf)
