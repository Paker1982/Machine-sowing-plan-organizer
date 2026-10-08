from __future__ import annotations

from dataclasses import asdict
import csv
import json
import math
import os
from pathlib import Path
import sys
import threading

from affine import Affine
from PySide6.QtCore import Qt, QObject, Signal, Slot, QThread, QTimer, QRectF, QEvent
from PySide6.QtGui import QAction, QKeySequence, QImage, QPainter, QColor, QPageSize, QPageLayout, QPdfWriter
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QSplitter,QListWidget,QLabel,
    QPushButton,QFormLayout,QDoubleSpinBox,QSpinBox,QComboBox,QCheckBox,QScrollArea,QTableWidget,QTableWidgetItem,
    QTabWidget,QFileDialog,QMessageBox,QInputDialog,QDialog,QDialogButtonBox,QPlainTextEdit,QLineEdit,QProgressDialog,QToolBar,QSizePolicy)
from shapely import from_wkt, affinity
from shapely.geometry import box

from .. import __version__
from .models import Project,Region,LayoutParameters,uid
from .geometry import polygon,validate_regions,generate_layout,apply_layout,statistics,Cancelled
from .imagery import inspect_image,read_preview,calibrate_distance,calibrate_control_points,crs_label
from .store import ProjectStore,checksum
from .materials import read_source,allocate,apply_allocation
from .sowing import generate_plan_from_layout,validate_for_export
from .export import export_workbook,export_coordinates
from .canvas import FieldCanvas
from .dialogs import ImportDialog,LegacyDialog
from .platform_ui import ui_font


class Worker(QObject):
    completed=Signal(object)
    failed=Signal(str)
    finished=Signal()
    def __init__(self,function):
        super().__init__();self.function=function;self.cancelled=threading.Event()
    def run(self):
        try:self.completed.emit(self.function(self.cancelled.is_set))
        except Exception as exc:self.failed.emit(str(exc))
        finally:self.finished.emit()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.project=Project();self.store=None;self.dirty=False;self.undo_stack=[];self.redo_stack=[]
        self.loading=False;self.pending=False;self.selected_uid=None;self.thread=None;self.worker=None;self.progress=None
        self.setWindowTitle(f"田间机播规划 · V{__version__}");self.resize(1440,920)
        self._build_ui();self.refresh()

    def _build_ui(self):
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
        tool=QToolBar("地图操作");self.addToolBar(tool)
        for title,callback in [("载入底图",self.load_image),("矩形田块",self.rectangle),("平移/选择",lambda:self.canvas.set_mode("pan")),
            ("画田界",lambda:self.draw("field")),("画分区",lambda:self.draw("region")),("禁种区",lambda:self.draw("禁种区")),
            ("道路",lambda:self.draw("道路")),("地头",lambda:self.draw("地头")),("完成绘制",lambda:self.canvas.finish()),
            ("退一点",self.back_point),("编辑分区",self.edit_nodes),("编辑田界",self.edit_field),("测距",lambda:self.canvas.set_mode("measure")),("适应全图",lambda:self.canvas.fit_all())]:
            a=tool.addAction(title);a.triggered.connect(callback)
        central=QWidget();root=QVBoxLayout(central);self.setCentralWidget(central)
        self.banner=QLabel();self.banner.setWordWrap(True);self.banner.setStyleSheet("padding:8px;background:#e2eee8;color:#164f44;");root.addWidget(self.banner)
        split=QSplitter();root.addWidget(split,1)
        left=QWidget();ll=QVBoxLayout(left);ll.addWidget(QLabel("分区 · 独立参数与材料"))
        self.regions=QListWidget();self.regions.currentRowChanged.connect(self.select_region);ll.addWidget(self.regions)
        for title,callback in [("整个田块作为分区",self.region_from_field),("重命名分区",self.rename_region),("删除当前分区",self.delete_region)]:
            b=QPushButton(title);b.clicked.connect(callback);ll.addWidget(b)
        self.locked=QCheckBox("锁定当前分区");self.locked.toggled.connect(self.lock_region);ll.addWidget(self.locked)
        ll.addWidget(QLabel("禁种区 / 道路 / 地头"));self.exclusions=QListWidget();ll.addWidget(self.exclusions)
        for title,callback in [("编辑所选预留区",self.edit_exclusion),("删除所选预留区",self.delete_exclusion)]:
            b=QPushButton(title);b.clicked.connect(callback);ll.addWidget(b)
        split.addWidget(left)
        self.tabs=QTabWidget();self.canvas=FieldCanvas();self.tabs.addTab(self.canvas,"地图")
        self.table=QTableWidget();self.table.setSelectionBehavior(QTableWidget.SelectRows);self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.table_selected);self.tabs.addTab(self.table,"小区与材料")
        self.events=QTableWidget();self.events.setEditTriggers(QTableWidget.NoEditTriggers);self.tabs.addTab(self.events,"装种顺序预览")
        split.addWidget(self.tabs)
        right=QWidget();rl=QVBoxLayout(right)
        for title,callback in [("两点尺度标定",lambda:self.canvas.set_mode("scale")),("控制点配准",self.control_points),("重新定位缺失底图",self.relocate_image)]:
            b=QPushButton(title);b.clicked.connect(callback);rl.addWidget(b)
        self.coordinate_label=QLabel();self.coordinate_label.setWordWrap(True);rl.addWidget(self.coordinate_label)
        self.coordinate_label.setTextFormat(Qt.PlainText)
        self.coordinate_label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.coordinate_button=QPushButton("查看完整坐标详情");self.coordinate_button.clicked.connect(self.coordinate_details);rl.addWidget(self.coordinate_button)
        form=QFormLayout();rl.addLayout(form);self.inputs={}
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        specs=[("row_length","行长 m",0,100000,0), ("row_spacing","行距 m",0,1000,0),("rows_per_plot","每小区行数",1,100,2),
               ("end_gap","行端走道 m",0,10000,0),("side_gap","横向附加走道 m",0,10000,0),("margin","边界退让 m",0,10000,0),
               ("angle","方向 °（从 +X 逆时针）",-360,360,0),("offset_x","起排纵向偏移 m",-10000,10000,0),("offset_y","起排横向偏移 m",-10000,10000,0)]
        for key,label,minimum,maximum,value in specs:
            spin=QSpinBox() if key=="rows_per_plot" else QDoubleSpinBox()
            spin.setRange(minimum,maximum);spin.setValue(value)
            if isinstance(spin,QDoubleSpinBox):spin.setDecimals(3);spin.setSingleStep(.1)
            spin.valueChanged.connect(self.parameters_changed);form.addRow(label,spin);self.inputs[key]=spin
        self.width_label=QLabel();form.addRow("小区占地宽度",self.width_label)
        self.ports=QComboBox();self.ports.addItems(["2","4"]);self.ports.currentIndexChanged.connect(self.parameters_changed);form.addRow("机具投种口",self.ports)
        self.spacing=QDoubleSpinBox();self.spacing.setRange(0,1000);self.spacing.setDecimals(3);self.spacing.valueChanged.connect(self.parameters_changed);form.addRow("机具实际行距 m",self.spacing)
        self.machine_start=QComboBox();self.machine_start.addItems(["左上","右上","左下","右下"]);self.machine_start.currentIndexChanged.connect(self.parameters_changed);form.addRow("机播起点（局部网格）",self.machine_start)
        self.field_start=QComboBox();self.field_start.addItems(["左上","右上","左下","右下"]);self.field_start.currentIndexChanged.connect(self.parameters_changed);form.addRow("新增小区编号起点",self.field_start)
        self.field_mode=QComboBox();self.field_mode.addItems(["蛇形","单向逐行"]);self.field_mode.currentIndexChanged.connect(self.parameters_changed);form.addRow("新增小区编号方式",self.field_mode)
        for title,callback in [("图上两点设置方向",lambda:self.canvas.set_mode("direction")),("应用参数",self.apply_parameters),("一键排列当前分区",self.calculate),
            ("设置各作业块起点",self.block_start),("保存参数模板",self.save_template),("套用参数模板",self.load_template),
            ("导入材料到当前分区",self.import_material),("撤回失败的导入状态",self.clear_import_failure),("预览装种顺序",self.preview_events),
            ("导出定稿结果",self.export_results)]:
            b=QPushButton(title);b.clicked.connect(callback);rl.addWidget(b)
        self.label_choice=QComboBox();self.label_choice.addItems(["编号","材料"]);self.label_choice.currentTextChanged.connect(self.change_labels);form.addRow("地图标签",self.label_choice)
        rl.addStretch();scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(right);split.addWidget(scroll);split.setSizes([200,900,310])
        scroll.setMinimumWidth(280);self.parameter_scroll=scroll
        self.summary=QLabel();root.addWidget(self.summary)
        self.canvas.polygonFinished.connect(self.accept_polygon);self.canvas.geometryEdited.connect(self.accept_edit)
        self.canvas.pairFinished.connect(self.accept_pair);self.canvas.plotSelected.connect(self.map_selected)
        self.canvas.positionChanged.connect(lambda x,y:self.statusBar().showMessage(f"X {x:.3f}  Y {y:.3f} {'m' if self.project.scale_ready else '像素参照'}  |  绘制：左键加点，右键/Enter 完成，退格退一点，Esc 取消"))
        self.tile_timer=QTimer(self);self.tile_timer.setSingleShot(True);self.tile_timer.setInterval(300);self.tile_timer.timeout.connect(self.reload_tile)
        self.canvas.viewportChanged.connect(lambda:self.tile_timer.start())
        for control in self.findChildren(QDoubleSpinBox)+self.findChildren(QSpinBox)+self.findChildren(QComboBox):
            control.installEventFilter(self)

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

    def refresh(self,fit=False):
        self.loading=True
        current=self.selected_uid
        self.regions.clear()
        for r in self.project.regions:self.regions.addItem(f"{r.name} · {len(r.plots)} 区"+(" 🔒" if r.locked else "")+(" *待重算" if r.stale else ""))
        index=next((i for i,r in enumerate(self.project.regions) if r.uid==current),0 if self.project.regions else -1)
        self.regions.setCurrentRow(index);self.selected_uid=self.project.regions[index].uid if index>=0 else None
        self.exclusions.clear()
        for i,e in enumerate(self.project.exclusions):self.exclusions.addItem(f"{i+1}. {e['kind']}")
        self.populate_parameters()
        self.canvas.refresh(self.project)
        records=[]
        for r in self.project.regions:
            for p in r.plots:records.append({"分区":r.name,"小区编号":p.number,"作业块":p.block,"材料":p.material["name"] if p.material else "未分配","种植行数":len(p.row_lines),"空间行":p.grid_row,"空间列":p.grid_col,"小区ID":p.uid})
        self.fill_table(self.table,records);self.events.setRowCount(0)
        stats=statistics(self.project)
        self.summary.setText(f"合计 {stats['plots']} 个小区 / {stats['rows']} 条种植行；未安排材料 {len(self.project.unassigned)} 条。 "+" | ".join(f"{r['分区']}：占地 {r['占地面积_m2']:.1f} m²，未利用 {r['未利用面积_m2']:.1f} m²" for r in stats['regions']))
        self.banner.setText(f"{self.project.name} · 布局 v{self.project.revision} · {'已冻结' if self.project.published else '草稿'} · {'未保存' if self.dirty else '已保存/新建'}"+(" · 有分区待重算" if any(r.stale for r in self.project.regions) else ""))
        self.coordinate_label.setText(self.project.coordinate_source+"\n"+(crs_label(self.project.crs) if self.project.scale_ready else "未标定图片坐标")+("\n尚未标定，不能计算米制容量" if not self.project.scale_ready else ""))
        self.setWindowTitle(f"{'* ' if self.dirty else ''}{self.project.name} — 田间机播规划 V{__version__}")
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

    @staticmethod
    def fill_table(table,records):
        table.blockSignals(True);table.setSortingEnabled(False);table.setUpdatesEnabled(False)
        columns=list(records[0]) if records else []
        table.setColumnCount(len(columns));table.setRowCount(len(records));table.setHorizontalHeaderLabels(columns)
        for i,row in enumerate(records):
            for j,col in enumerate(columns):table.setItem(i,j,QTableWidgetItem(str(row[col] if row[col] is not None else "")))
        table.blockSignals(False);table.setUpdatesEnabled(True)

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
        self.loading=True;self.populate_parameters();self.loading=False

    def parameters_changed(self,*args):
        if self.loading:return
        self.pending=True
        width=self.inputs['row_spacing'].value()*self.inputs['rows_per_plot'].value()
        self.width_label.setText(f"{width:.3f} m")
        self.banner.setText("参数已编辑，尚未应用。切换分区或计算前将应用；旧图当前不代表新参数。")

    def apply_parameters(self):
        r=self.region()
        if not r:self.error("请先创建并选择分区。");return False
        if not self.pending:return True
        if r.locked:self.error("当前分区已锁定，请先解锁。");return False
        try:
            params=LayoutParameters(**{key:widget.value() for key,widget in self.inputs.items()});params.validate()
        except ValueError as exc:self.error(exc);return False
        self.checkpoint()
        if params!=r.parameters:r.stale=True
        r.parameters=params;r.port_count=int(self.ports.currentText());r.machine_spacing=self.spacing.value();r.machine_start=self.machine_start.currentText()
        r.field_start=self.field_start.currentText();r.field_mode="serpentine" if self.field_mode.currentIndex()==0 else "row_restart"
        self.pending=False;self.refresh();return True

    def draw(self,mode):
        if mode!="field" and not self.project.boundary:self.error("请先画田界或建立矩形田块。");return
        self.tabs.setCurrentIndex(0);self.canvas.set_mode(mode)

    def back_point(self):
        if self.canvas.points:self.canvas.points.pop();self.canvas.draw_preview()

    def accept_polygon(self,mode,points):
        try:
            wkt=polygon(points);candidate=self.project.clone()
            if mode=="field":
                if any(r.locked for r in candidate.regions):raise ValueError("修改田界前请解锁相关分区。")
                candidate.boundary=wkt
                for r in candidate.regions:r.stale=True
            elif mode=="region":
                name,ok=QInputDialog.getText(self,"新建分区","分区名称",text=chr(65+len(candidate.regions)) if len(candidate.regions)<26 else f"区{len(candidate.regions)+1}")
                if not ok:return
                if not name.strip() or any(r.name==name.strip() for r in candidate.regions):raise ValueError("分区名称不能为空或重复。")
                region=Region(name.strip(),wkt);candidate.regions.append(region);self.selected_uid=region.uid
            else:
                affected=[r for r in candidate.regions if from_wkt(r.boundary).intersects(from_wkt(wkt))]
                if any(r.locked for r in affected):raise ValueError("预留区影响已锁定分区，请先解锁。")
                candidate.exclusions.append({"uid":uid(),"kind":mode,"geometry":wkt})
                for r in affected:r.stale=True
            validate_regions(candidate);self.checkpoint();candidate.revision=self.project.revision;candidate.published=False;self.project=candidate;self.refresh()
        except Exception as exc:self.error(exc)

    def rectangle(self):
        if self.project.boundary:
            self.error("当前已有田界。可编辑节点；需要另一块田时请新建项目。");return
        length,ok=QInputDialog.getDouble(self,"矩形田块","沿 +X 长度（米）",20,.01,100000,3)
        if not ok:return
        width,ok=QInputDialog.getDouble(self,"矩形田块","沿 +Y 宽度（米）",10,.01,100000,3)
        if not ok:return
        if self.project.image and not self.project.scale_ready:self.error("底图尚未标定，请先标定或新建无图项目。");return
        x,y=0,0
        if self.project.image:
            from .imagery import image_polygon
            x,y,_,_=image_polygon(self.project.image).bounds
        self.checkpoint();self.project.boundary=box(x,y,x+length,y+width).wkt;self.refresh(True)

    def region_from_field(self):
        if not self.project.boundary:self.error("请先创建田块。");return
        self.accept_polygon("region",list(from_wkt(self.project.boundary).exterior.coords))

    def rename_region(self):
        r=self.region()
        if not r:return
        name,ok=QInputDialog.getText(self,"重命名","分区名称",text=r.name)
        if ok and name.strip():
            if any(q.uid!=r.uid and q.name==name.strip() for q in self.project.regions):self.error("分区名称重复。");return
            self.checkpoint();r.name=name.strip();self.refresh()

    def delete_region(self):
        r=self.region()
        if not r:return
        if r.locked:self.error("请先解锁。");return
        if QMessageBox.question(self,"删除分区",f"删除 {r.name} 的 {len(r.plots)} 个小区？已分配材料会转到未安排列表，可撤销。")!=QMessageBox.Yes:return
        self.checkpoint();self.project.unassigned.extend({**p.material,"reason":"删除分区","removed_plot_uid":p.uid} for p in r.plots if p.material)
        self.project.regions.remove(r);self.refresh()

    def lock_region(self,locked):
        if self.loading or not self.region():return
        if locked and self.pending and not self.apply_parameters():
            self.loading=True;self.locked.setChecked(False);self.loading=False;return
        self.checkpoint();self.region().locked=locked;self.refresh()

    def edit_nodes(self):
        r=self.region()
        if r:
            if r.locked:self.error("请先解锁。");return
            self.canvas.edit_polygon(r.uid,r.boundary)
        elif self.project.boundary:self.canvas.edit_polygon("field",self.project.boundary)

    def edit_field(self):
        if any(r.locked for r in self.project.regions):self.error("修改田界前请解锁分区。");return
        if self.project.boundary:self.canvas.edit_polygon("field",self.project.boundary)

    def edit_exclusion(self):
        index=self.exclusions.currentRow()
        if index>=0:
            e=self.project.exclusions[index];self.canvas.edit_polygon(e["uid"],e["geometry"])

    def accept_edit(self,key,points):
        try:
            candidate=self.project.clone();wkt=polygon(points)
            if key=="field":
                if any(r.locked for r in candidate.regions):raise ValueError("请先解锁分区。")
                candidate.boundary=wkt
                for r in candidate.regions:r.stale=True
            else:
                region=next((r for r in candidate.regions if r.uid==key),None)
                if region:
                    if region.locked:raise ValueError("请先解锁。");
                    region.boundary=wkt;region.stale=True
                else:
                    e=next(e for e in candidate.exclusions if e["uid"]==key)
                    for r in candidate.regions:
                        if from_wkt(r.boundary).intersects(from_wkt(e["geometry"])) or from_wkt(r.boundary).intersects(from_wkt(wkt)):
                            if r.locked:raise ValueError("此编辑影响锁定分区，请先解锁。");
                            r.stale=True
                    e["geometry"]=wkt
            validate_regions(candidate);self.checkpoint();candidate.revision=self.project.revision;candidate.published=False;self.project=candidate;self.refresh()
        except Exception as exc:self.error(exc);self.refresh()

    def delete_exclusion(self):
        index=self.exclusions.currentRow()
        if index<0:return
        e=self.project.exclusions[index]
        affected=[r for r in self.project.regions if from_wkt(r.boundary).intersects(from_wkt(e["geometry"]))]
        if any(r.locked for r in affected):self.error("请先解锁受影响的分区。");return
        self.checkpoint();self.project.exclusions.pop(index)
        for r in affected:r.stale=True
        self.refresh()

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

    def run_task(self,title,function,done):
        if self.thread:self.error("已有任务正在执行。");return
        self._task_done=done;self._task_result=None;self._task_error=None;self._task_completed=False
        self.progress=QProgressDialog(title,"取消",0,0,self);self.progress.setWindowModality(Qt.WindowModal);self.progress.setMinimumDuration(0)
        self.thread=QThread(self);self.worker=Worker(function);self.worker.moveToThread(self.thread)
        self.progress.canceled.connect(self.worker.cancelled.set)
        # A plain Python closure can run in the emitting worker thread. Receive
        # results on this GUI QObject, and wait for cleanup before showing dialogs.
        self.worker.completed.connect(self.task_completed,Qt.QueuedConnection)
        self.worker.failed.connect(self.task_failed,Qt.QueuedConnection)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater);self.thread.finished.connect(self.finish_task)
        self.thread.started.connect(self.worker.run);self.thread.start()

    @Slot(object)
    def task_completed(self,result):
        self._task_result=result;self._task_completed=True

    @Slot(str)
    def task_failed(self,message):
        self._task_error=message

    @Slot()
    def finish_task(self):
        done,result,error,completed=self._task_done,self._task_result,self._task_error,self._task_completed
        if self.progress:self.progress.close();self.progress.deleteLater();self.progress=None
        self.thread.deleteLater();self.thread=None;self.worker=None
        self._task_done=None;self._task_result=None;self._task_error=None;self._task_completed=False
        if error is not None:self.error(error)
        elif completed:
            try:done(result)
            except Exception as exc:self.error(exc)

    def load_image(self):
        if self.project.boundary:self.error("请在绘制田界前载入底图；已有项目可使用“重新定位缺失底图”。");return
        path,_=QFileDialog.getOpenFileName(self,"载入影像","","影像 (*.tif *.tiff *.jpg *.jpeg *.png)")
        if not path:return
        def work(stop):
            ref=inspect_image(path);pixels,t=read_preview(ref)
            if stop():raise Cancelled("载入已取消。")
            return ref,pixels,t
        def done(result):
            ref,pixels,t=result;self.checkpoint();self.project.image=ref;self.project.crs=ref["working_crs"]
            self.project.scale_ready=bool(ref["source_crs"]);self.project.coordinate_source=ref["calibration"] or "普通图片，尺度未标定"
            self.canvas.set_image(pixels,t);self.refresh(True)
        self.run_task("读取影像元数据与缩略图…",work,done)

    def reload_tile(self):
        if not self.project.image or self.thread:return
        ref=self.project.image
        if not Path(ref["path"]).exists():return
        rect=self.canvas.mapToScene(self.canvas.viewport().rect()).boundingRect()
        try:
            pixels,t=read_preview(ref,(rect.left(),rect.top(),rect.right(),rect.bottom()),max_size=1600)
            self.canvas.set_image(pixels,t,tile=True)
        except (ValueError,OSError):pass

    def accept_pair(self,mode,points):
        a,b=points;distance=math.dist(a,b)
        if mode=="measure":
            QMessageBox.information(self,"测距",f"{distance:.3f} {'米' if self.project.scale_ready else '像素参照单位（未标定）'}");return
        if mode=="direction":
            self.inputs["angle"].setValue(math.degrees(math.atan2(b[1]-a[1],b[0]-a[0])));return
        if not self.project.image:self.error("请先载入普通图片。");return
        if self.project.image.get("source_crs"):self.error("当前 GeoTIFF 已有地理参照；不要用两点估算覆盖其坐标。");return
        real,ok=QInputDialog.getDouble(self,"实际距离","两点之间实测距离（米）",0,.001,100000,3)
        if not ok:return
        angle,ok=QInputDialog.getDouble(self,"方向","两点连线相对项目 +X 方向的角度（度，逆时针）",0,-360,360,3)
        if not ok:return
        inverse=~Affine(*self.project.image["transform"])
        try:self.apply_reference(calibrate_distance(self.project.image,inverse*tuple(a),inverse*tuple(b),real,angle))
        except Exception as exc:self.error(exc)

    def control_points(self):
        if not self.project.image:self.error("请先载入图片。");return
        if self.project.image.get("source_crs"):self.error("GeoTIFF 已带地理参照；控制点配准用于无地理参照的图片。");return
        dialog=QDialog(self);dialog.setWindowTitle("控制点仿射配准");dialog.resize(650,450);layout=QVBoxLayout(dialog)
        layout.addWidget(QLabel("每行：原图像素 x,y,目标 X,Y（逗号分隔）。至少三个非共线点。\n经纬度时 X=经度、Y=纬度；空坐标系表示目标值已是局部米。"))
        crs=QLineEdit();crs.setPlaceholderText("例如 EPSG:4326 或 EPSG:32650；局部米制留空");layout.addWidget(crs)
        editor=QPlainTextEdit();editor.setPlaceholderText("0,0,0,20\n1000,0,20,20\n0,1000,0,0");layout.addWidget(editor)
        button=QPushButton("导入控制点 CSV（可带一行表头）");layout.addWidget(button)
        def read_csv():
            path,_=QFileDialog.getOpenFileName(dialog,"选择控制点","","CSV (*.csv)")
            if path:
                try:editor.setPlainText(Path(path).read_text(encoding="utf-8-sig"))
                except Exception as exc:self.error(exc)
        button.clicked.connect(read_csv)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec()!=QDialog.Accepted:return
        try:
            lines=[r for r in csv.reader(editor.toPlainText().splitlines()) if r]
            if lines:
                try:[float(v) for v in lines[0]]
                except ValueError:lines=lines[1:]
            points=[[float(v) for v in row] for row in lines]
            ref=calibrate_control_points(self.project.image,points,crs.text().strip() or None)
            message=f"拟合 RMSE：{ref['rmse_m']:.6f} 米\n各点残差："+", ".join(f"{v:.4f}" for v in ref['residuals_m'])+"\n"+ref['calibration']+"\n是否应用？"
            if QMessageBox.question(self,"配准检查",message)==QMessageBox.Yes:self.apply_reference(ref)
        except Exception as exc:self.error(exc)

    def apply_reference(self,reference):
        if any(r.locked for r in self.project.regions):raise ValueError("改变尺度前请解锁分区。")
        if self.project.all_plots():
            if QMessageBox.question(self,"尺度变化", "尺度变化后所有分区须重算，原小区及材料保留到确认重算时。是否继续？")!=QMessageBox.Yes:return
        old=Affine(*self.project.image["transform"]);new=Affine(*reference["transform"]);mapping=new*(~old)
        coeff=[mapping.a,mapping.b,mapping.d,mapping.e,mapping.c,mapping.f]
        candidate=self.project.clone()
        if candidate.boundary:candidate.boundary=affinity.affine_transform(from_wkt(candidate.boundary),coeff).wkt
        for r in candidate.regions:
            r.boundary=affinity.affine_transform(from_wkt(r.boundary),coeff).wkt;r.stale=True
            # Keep old plot geometry until recalculation so changed physical positions get new IDs.
        for e in candidate.exclusions:e["geometry"]=affinity.affine_transform(from_wkt(e["geometry"]),coeff).wkt
        candidate.image=reference;candidate.crs=reference.get("working_crs");candidate.scale_ready=True;candidate.coordinate_source=reference["calibration"]
        pixels,t=read_preview(reference)
        self.checkpoint();candidate.revision=self.project.revision;candidate.published=False;self.project=candidate
        if self.canvas.tile:self.canvas.scene().removeItem(self.canvas.tile);self.canvas.tile=None
        self.canvas.set_image(pixels,t);self.refresh(True)

    def relocate_image(self):
        if not self.project.image:return
        path,_=QFileDialog.getOpenFileName(self,"定位同一底图","","影像 (*.tif *.tiff *.jpg *.jpeg *.png)")
        if not path:return
        try:
            old=self.project.image;expected=old.get("sha256")
            if not expected and Path(old["path"]).exists():expected=checksum(Path(old["path"]))
            if expected and checksum(Path(path))!=expected:raise ValueError("此文件与原始底图校验值不同，不能直接替换。请在新项目重新标定。")
            reference={**old,"path":path};pixels,t=read_preview(reference)
            self.checkpoint();self.project.image=reference;self.canvas.set_image(pixels,t);self.refresh(True)
        except Exception as exc:self.error(exc)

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
            self.checkpoint();apply_allocation(self.project,r.uid,allocation);self.refresh()
        except Exception as exc:
            self.checkpoint();self.project.import_state="failed";self.project.import_errors=[str(exc)];self.refresh();self.error(exc)

    def clear_import_failure(self):
        if self.project.import_state!="failed":return
        self.checkpoint();self.project.history.append({"撤回失败导入":self.project.import_errors});self.project.import_state="loaded" if self.project.sources else "not_requested";self.project.import_errors=[];self.refresh()

    def preview_events(self):
        if not self.apply_parameters():return
        try:
            records=generate_plan_from_layout(self.project);self.fill_table(self.events,records);self.tabs.setCurrentIndex(2)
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
        if ok:self.checkpoint();r.block_starts[key]=value;self.refresh()

    def save_template(self):
        if not self.apply_parameters():return
        name,ok=QInputDialog.getText(self,"保存模板","模板名称")
        if ok and name.strip():self.checkpoint();self.project.templates[name.strip()]=asdict(self.region().parameters);self.refresh()

    def load_template(self):
        if not self.region():return
        if not self.project.templates:self.error("当前项目还没有参数模板。");return
        name,ok=QInputDialog.getItem(self,"套用模板","模板",list(self.project.templates),editable=False)
        if ok:
            self.loading=True
            for key,value in self.project.templates[name].items():self.inputs[key].setValue(value)
            self.loading=False;self.parameters_changed()

    def change_labels(self,value):
        self.canvas.label_mode=value
        if not self.loading:self.canvas.refresh(self.project)

    def map_selected(self,uid):
        self.table.blockSignals(True)
        for i in range(self.table.rowCount()):
            if self.table.item(i,7).text()==uid:self.table.selectRow(i);break
        self.table.blockSignals(False)

    def table_selected(self):
        row=self.table.currentRow()
        if row>=0 and self.table.columnCount()>7:self.canvas.select_plot(self.table.item(row,7).text())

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
            self.store.save(self.project);self.project=self.store.load();self.dirty=False;self.refresh();return True
        except Exception as exc:self.error(exc);return False

    def save_as(self):
        if self.pending and not self.apply_parameters():return False
        path,_=QFileDialog.getSaveFileName(self,"另存工程",self.project.name+".sqlite","机播工程 (*.sqlite)")
        if not path:return False
        if self.store and self.store.path==Path(path).resolve():return self.save()
        store=None
        try:
            if Path(path).exists():raise ValueError("另存请使用新文件名，避免覆盖已有工程。")
            store=ProjectStore(path);store.save(self.project)
            if self.store:store.copy_snapshots_from(self.store)
            if self.store:self.store.close()
            self.store=store;self.project=store.load();self.dirty=False;self.refresh();return True
        except Exception as exc:
            if store and store is not self.store:store.close()
            self.error(exc);return False

    def restore_backup(self):
        if not self.can_discard():return
        path,_=QFileDialog.getOpenFileName(self,"读取备份","","项目备份 (*.backup.sqlite *.sqlite)")
        if not path:return
        try:
            with ProjectStore(path) as source:project=source.load()
            old_project,old_store=self.project,self.store
            self.project=project;self.store=None;self.dirty=True
            if self.save_as():
                if old_store:old_store.close()
                self.sync_image();self.refresh(True)
            else:self.project=old_project;self.store=old_store;self.refresh()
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
        from datetime import datetime
        target=Path(directory)/(f"机播结果_v{self.project.revision}_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
        target.mkdir(exist_ok=False)
        snapshot=self.project.clone();snapshot.published=True
        def work(stop):
            export_workbook(snapshot,target/"分区_机播方案.xlsx",stop)
            if stop():raise Cancelled("导出已取消，未冻结项目。")
            export_coordinates(snapshot,target/"小区坐标.csv")
            (target/"项目快照.json").write_text(json.dumps(snapshot.to_dict(),ensure_ascii=False,indent=2),encoding="utf-8")
            return target
        def done(folder):
            try:
                self.render_map(folder/"规划图.png",folder/"规划图.pdf")
                snapshot.history.append({"导出目录":str(folder),"布局版本":snapshot.revision})
                # Each export is immutable; repeating an unchanged export preserves its saved snapshot.
                if self.project.published:snapshot.history=self.project.history
                self.store.save(snapshot);self.project=self.store.load();self.dirty=False;self.refresh()
                (folder/"导出完成.txt").write_text(f"项目 {snapshot.uid}\n布局 v{snapshot.revision}\n所有结果来自同一布局快照。\n",encoding="utf-8")
                QMessageBox.information(self,"已导出并冻结",str(folder))
            except Exception as exc:self.error("结果未完成，未写入完成标记："+str(exc))
        self.run_task("生成装种表和坐标表…",work,done)

    def render_map(self,png,pdf):
        from PySide6.QtGui import QTransform,QPolygonF,QPen,QBrush
        from PySide6.QtCore import QPointF,QSizeF
        from .canvas import COLORS
        image=QImage(1800,1200,QImage.Format_RGB32);image.fill(QColor("white"));painter=QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        # Measure the same wrapped text we draw, then reserve its actual height.
        painter.setPen(QColor("#164f44"));header_bottom=18.0;header_bounds=[]
        for text,size in [(f"{self.project.name} · 布局 v{self.project.revision} · {len(self.project.all_plots())} 个小区",16),
                          (self.project.coordinate_source+" | "+crs_label(self.project.crs),10)]:
            painter.setFont(ui_font(size))
            flags=Qt.AlignLeft|Qt.TextWrapAnywhere
            bounds=painter.boundingRect(QRectF(25,header_bottom,1750,600),flags,text)
            if bounds.bottom()>500:
                painter.end();raise ValueError("规划图标题或坐标来源说明过长，请缩短项目名称或来源说明后导出。完整坐标定义无需修改。")
            painter.drawText(bounds,flags,text);header_bounds.append(bounds)
            header_bottom=bounds.bottom()+8
        map_top=max(110,header_bottom+12);map_height=1050-map_top
        xmin,ymin,xmax,ymax=from_wkt(self.project.boundary).bounds
        scale=min(1660/(xmax-xmin),map_height/(ymax-ymin))
        transform=QTransform(scale,0,0,-scale,70+(1660-(xmax-xmin)*scale)/2-xmin*scale,map_top+(map_height-(ymax-ymin)*scale)/2+ymax*scale)
        painter.save();painter.setClipRect(QRectF(70,map_top,1660,map_height))
        painter.setWorldTransform(transform)
        if self.project.image:
            arr,t=read_preview(self.project.image,(xmin,ymin,xmax,ymax),max_size=2400)
            h,w,_=arr.shape;bitmap=QImage(arr.data,w,h,arr.strides[0],QImage.Format_RGBA8888).copy()
            a,b,c,d,e,f=t;painter.save();painter.setWorldTransform(QTransform(a,d,b,e,c,f),True);painter.drawImage(QPointF(0,0),bitmap);painter.restore()
        def draw(wkt,color,alpha,width=1):
            shape=from_wkt(wkt);p=QPen(QColor(color));p.setWidthF(width);p.setCosmetic(True)
            fill=QColor(color);fill.setAlpha(alpha);painter.setPen(p);painter.setBrush(QBrush(fill))
            painter.drawPolygon(QPolygonF([QPointF(x,y) for x,y in shape.exterior.coords]))
        draw(self.project.boundary,"#314e40",0,3)
        for e in self.project.exclusions:draw(e["geometry"],"#b64040",100,2)
        for index,r in enumerate(self.project.regions):
            color=COLORS[index%len(COLORS)]
            draw(r.boundary,color,0,2)
            for plot in r.plots:
                draw(plot.geometry,color,85)
                for start,end in plot.row_lines:painter.drawLine(QPointF(*start),QPointF(*end))
                shape=from_wkt(plot.geometry)
                bounds=shape.bounds
                if min(bounds[2]-bounds[0],bounds[3]-bounds[1])*scale>=13:
                    center=transform.map(QPointF(shape.centroid.x,shape.centroid.y))
                    painter.save();painter.resetTransform();painter.setFont(ui_font(8));painter.setPen(QColor("#142620"))
                    painter.drawText(QRectF(center.x()-40,center.y()-8,80,16),Qt.AlignCenter,str(plot.number));painter.restore()
        painter.restore();painter.setPen(QColor("#164f44"));painter.setFont(ui_font(10))
        painter.drawText(25,1110," | ".join(f"{r.name}：{len(r.plots)} 小区 / {r.parameters.rows_per_plot} 行区" for r in self.project.regions))
        distance=10**math.floor(math.log10((xmax-xmin)/5))
        painter.drawLine(25,1140,int(25+distance*scale),1140);painter.drawText(int(35+distance*scale),1145,f"{distance:g} m")
        painter.drawText(25,1175,"小区内细线为实际种植行；红色为禁种/道路/地头。+X 向右，+Y 向上。转场与掉头须现场核对。")
        painter.end()
        if not image.save(str(png)):raise OSError("无法保存规划图 PNG。")
        writer=QPdfWriter(str(pdf));writer.setPageSize(QPageSize(QPageSize.A3));writer.setPageOrientation(QPageLayout.Landscape);writer.setResolution(150)
        painter=QPainter(writer);rect=writer.pageLayout().paintRectPixels(150)
        fitted=image.size();fitted.scale(rect.size(),Qt.KeepAspectRatio)
        painter.drawImage(QRectF(rect.x()+(rect.width()-fitted.width())/2,rect.y()+(rect.height()-fitted.height())/2,fitted.width(),fitted.height()),image);painter.end()
        return {"header_bounds":header_bounds,"map_bounds":QRectF(70,map_top,1660,map_height),"coordinate_text":self.project.coordinate_source+" | "+crs_label(self.project.crs)}

    def help(self):
        QMessageBox.information(self,"操作说明",
            "1. 新建项目，载入底图并标定，或直接建立米制矩形田块。\n"
            "2. 逐点画田界，再画 A/B 分区；右键或 Enter 完成，退格退一点，Esc 取消。\n"
            "3. 选择分区，填写行长、行距、几行区、走道和机具实际行距；应用并排列。\n"
            "4. 分区锁定后不受其他分区重算影响。编辑节点后右键应用。\n"
            "5. 导入材料到当前分区；每小区一份材料，自动展开到各实际种植行。\n"
            "6. 预览装种顺序，保存工程，再导出定稿。需保留工程及同目录附件。\n\n"
            "方向约定：角度 0° 的种植行沿 +X；90° 沿 +Y。旧机播的局部网格上→下对应种植方向，左→右对应横向。\n"
            "普通图片标尺与控制点拟合不代表测绘精度。本版不生成导航指令。")

    def closeEvent(self,event):
        if not self.can_discard():event.ignore();return
        if self.store:self.store.close()
        event.accept()
