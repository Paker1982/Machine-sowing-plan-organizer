from __future__ import annotations

import sys

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from .canvas import FieldCanvas, mode_hint
from .dialogs import LegacyDialog
from .file_actions import FileActionsMixin
from .geometry import block_label, preserve_plot_numbers, statistics
from .geometry_actions import GeometryActionsMixin
from .imagery import crs_label
from .map_render import render_map
from .map_toolbar import MapToolbar
from .models import Project
from .panels import RegionPanel, WorkflowPanel
from .record_table import RecordTable
from .region_actions import RegionActionsMixin
from .tasks import TaskRunnerMixin
from .trial_report import plot_trial_labels


class MainWindow(TaskRunnerMixin, FileActionsMixin, GeometryActionsMixin, RegionActionsMixin, QMainWindow):
    """Main planning window. Panels build widgets; the mixins hold file, geometry and task commands."""

    def __init__(self):
        super().__init__()
        self.project = Project()
        self.store = None
        self.dirty = False
        self.undo_stack = []
        self.redo_stack = []
        self.loading = False
        self.pending = False
        self.selected_uid = None
        self.thread = None
        self.worker = None
        self.progress = None
        self.setWindowTitle(f"田间机播规划 · V{__version__}")
        self.resize(1440, 920)
        self._selecting_from_map = False
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        self._build_menus()
        central = QWidget()
        root = QVBoxLayout(central)
        self.setCentralWidget(central)
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet("padding:8px;background:#e2eee8;color:#164f44;")
        root.addWidget(self.banner)
        split = QSplitter()
        root.addWidget(split, 1)
        self.tabs = QTabWidget()
        self.canvas = FieldCanvas()
        self.left_panel = RegionPanel(self)
        split.addWidget(self.left_panel)
        self.tabs.addTab(self.canvas, "地图")
        self.table = RecordTable()
        self.table.setSelectionBehavior(RecordTable.SelectRows)
        self.table.selectionModel().selectionChanged.connect(self.table_selected)
        self.tabs.addTab(self.table, "小区与材料")
        self.events = RecordTable()
        self.tabs.addTab(self.events, "装种顺序预览")
        split.addWidget(self.tabs)
        self.workflow = WorkflowPanel(self)
        self.workflow.setMinimumWidth(300)
        split.addWidget(self.workflow)
        split.setSizes([200, 880, 330])
        self.map_toolbar = MapToolbar(self)
        self.addToolBar(self.map_toolbar)
        # Older code and tests address these widgets on the window directly.
        for name in ("regions", "locked", "exclusions"):
            setattr(self, name, getattr(self.left_panel, name))
        for name in (
            "inputs",
            "width_label",
            "ports",
            "spacing",
            "machine_start",
            "field_start",
            "field_mode",
            "coordinate_label",
            "coordinate_button",
        ):
            setattr(self, name, getattr(self.workflow, name))
        self.parameter_scroll = self.workflow.scroll
        self.label_choice = self.map_toolbar.label_choice
        self.label_choice.currentTextChanged.connect(self.change_labels)
        self.summary = QLabel()
        root.addWidget(self.summary)
        self.canvas.polygonFinished.connect(self.accept_polygon)
        self.canvas.geometryEdited.connect(self.accept_edit)
        self.canvas.pairFinished.connect(self.accept_pair)
        self.canvas.plotSelected.connect(self.map_selected)
        self.canvas.positionChanged.connect(
            lambda x, y: self.statusBar().showMessage(
                f"X {x:.3f}  Y {y:.3f} {'m' if self.project.scale_ready else '像素参照'}  |  {mode_hint(self.canvas.mode)}"
            )
        )
        self.canvas.modeChanged.connect(lambda mode: self.statusBar().showMessage(mode_hint(mode)))
        self.tile_timer = QTimer(self)
        self.tile_timer.setSingleShot(True)
        self.tile_timer.setInterval(300)
        self.tile_timer.timeout.connect(self.reload_tile)
        self._tile_generation = 0
        self._tile_request = None
        self._tile_queued = False
        self._last_tile = None
        self.canvas.viewportChanged.connect(self.schedule_tile)
        for control in (
            self.findChildren(QDoubleSpinBox) + self.findChildren(QSpinBox) + self.findChildren(QComboBox)
        ):
            control.installEventFilter(self)

    def _build_menus(self):
        file_menu = self.menuBar().addMenu("项目")
        for title, callback, shortcut in [
            ("新建", self.new_project, QKeySequence.New),
            ("打开工程", self.open_project, QKeySequence.Open),
            ("保存", self.save, QKeySequence.Save),
            ("另存为", self.save_as, QKeySequence.SaveAs),
            ("从备份另存恢复", self.restore_backup, None),
            ("导出便携项目包", self.portable, None),
        ]:
            action = file_menu.addAction(title)
            action.triggered.connect(callback)
            if shortcut is not None:
                action.setShortcuts(QKeySequence.keyBindings(shortcut))
        edit = self.menuBar().addMenu("编辑")
        for title, callback, shortcut in [
            ("撤销", self.undo, QKeySequence.Undo),
            ("重做", self.redo, QKeySequence.Redo),
        ]:
            a = edit.addAction(title)
            a.triggered.connect(callback)
            a.setShortcuts(QKeySequence.keyBindings(shortcut))
        self.tools_menu = self.menuBar().addMenu("工具")
        self.tools_menu.addAction("比较排布方案", self.compare_layouts)
        self.tools_menu.addAction("田间试验设计", self.design_trial)
        if sys.platform == "darwin":
            # Native macOS menu bars expose menus, not standalone top-level commands.
            self.tools_menu.addSeparator()
            self.tools_menu.addAction("原机播模块", lambda: LegacyDialog(self).exec())
            self.help_menu = self.menuBar().addMenu("帮助")
            self.help_menu.addAction("操作说明", self.help)
        else:
            self.menuBar().addAction("原机播模块", lambda: LegacyDialog(self).exec())
            self.menuBar().addAction("操作说明", self.help)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Wheel and isinstance(watched, (QDoubleSpinBox, QSpinBox, QComboBox)):
            # Scrolling the parameter panel must not silently edit agronomic data.
            event.ignore()
            return True
        return super().eventFilter(watched, event)

    def region(self):
        return next((r for r in self.project.regions if r.uid == self.selected_uid), None)

    def error(self, message):
        QMessageBox.warning(self, "请检查", str(message))

    def checkpoint(self):
        self.undo_stack.append(self.project.clone())
        self.undo_stack = self.undo_stack[-30:]
        self.redo_stack = []
        self.project.begin_edit()
        self.dirty = True

    def refresh(self, fit=False, *, layout_changed=True, appearance_region=None):
        self.loading = True
        try:
            self._refresh_controls()
            self._refresh_layout(layout_changed, appearance_region)
            self._refresh_status()
        finally:
            self.loading = False
        if fit:
            self.canvas.fit_all()

    def _refresh_controls(self):
        current = self.selected_uid
        self.regions.clear()
        for r in self.project.regions:
            self.regions.addItem(
                f"{r.name} · {len(r.plots)} 区"
                + (" 🔒" if r.locked else "")
                + (" *待重算" if r.stale else "")
            )
        index = next(
            (i for i, r in enumerate(self.project.regions) if r.uid == current),
            0 if self.project.regions else -1,
        )
        self.regions.setCurrentRow(index)
        self.selected_uid = self.project.regions[index].uid if index >= 0 else None
        self.exclusions.clear()
        for i, e in enumerate(self.project.exclusions):
            self.exclusions.addItem(f"{i + 1}. {e['kind']}")
        # Redrawing the same region must not discard a pending form edit.
        if not self.pending or current != self.selected_uid or self.selected_uid is None:
            self.populate_parameters()

    def _refresh_layout(self, layout_changed, appearance_region):
        if layout_changed:
            self.canvas.refresh(self.project)
            self._layout_stats = statistics(self.project)
        else:
            self.canvas.reset_interaction()
            if appearance_region is not None:
                self.canvas.update_region_appearance(self.project, appearance_region)
        if layout_changed or appearance_region is not None:
            labels, empty = plot_trial_labels(self.project)
            records = [
                {
                    "分区": r.name,
                    "小区编号": p.number,
                    "作业块": block_label(r, p),
                    "材料": p.material["name"] if p.material else "未分配",
                    **labels.get(p.uid, empty),
                    "种植行数": len(p.row_lines),
                    "空间行": p.grid_row,
                    "空间列": p.grid_col,
                    "小区ID": p.uid,
                }
                for r in self.project.regions
                for p in r.plots
            ]
            self._plot_rows = {record["小区ID"]: i for i, record in enumerate(records)}
            if layout_changed:
                # Row positions can now refer to other plots, or another project.
                self.table.selectionModel().clear()
            self.table.replace(records)
        self.events.replace([], keep_headers=True)

    def _refresh_status(self):
        stats = self._layout_stats
        areas = " | ".join(
            f"{region.name}：占地 {row['占地面积_m2']:.1f} m²，未利用 {row['未利用面积_m2']:.1f} m²"
            for region, row in zip(self.project.regions, stats["regions"])
        )
        self.summary.setText(
            f"合计 {stats['plots']} 个小区 / {stats['rows']} 条种植行；未安排材料 {len(self.project.unassigned)} 条。 "
            + areas
        )
        self.banner.setText(
            f"{self.project.name} · 布局 v{self.project.revision} · {'已冻结' if self.project.published else '草稿'} · {'未保存' if self.dirty else '已保存/新建'}"
            + (" · 有分区待重算" if any(r.stale for r in self.project.regions) else "")
        )
        self.coordinate_label.setText(
            self.project.coordinate_source
            + "\n"
            + (crs_label(self.project.crs) if self.project.scale_ready else "未标定图片坐标")
            + ("\n尚未标定，不能计算米制容量" if not self.project.scale_ready else "")
        )
        self.setWindowTitle(f"{'* ' if self.dirty else ''}{self.project.name} — 田间机播规划 V{__version__}")
        self.workflow.update_steps(self.project, self.region(), self.pending, self.dirty)
        self.workflow.set_pending(self.pending)
        if self.pending:
            self.banner.setText(self.PENDING_MESSAGE)

    def coordinate_details(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("完整坐标详情")
        dialog.resize(720, 480)
        layout = QVBoxLayout(dialog)
        editor = QPlainTextEdit()
        editor.setReadOnly(True)
        image = self.project.image or {}
        text = (
            f"坐标来源：{self.project.coordinate_source}\n"
            f"计算单位：{'米' if self.project.scale_ready else '未标定像素参照'}\n\n"
            f"工程完整坐标定义（原样保存）：\n{self.project.crs or '无地理参照，仅局部坐标'}\n\n"
            f"影像源坐标定义：\n{image.get('source_crs') or '无'}\n\n"
            f"控制点目标坐标定义：\n{image.get('control_crs') or '无'}\n\n"
            "简短名称仅供阅读；坐标转换始终使用工程内完整定义。像元大小或拟合残差不代表绝对定位精度。"
        )
        editor.setPlainText(text)
        layout.addWidget(editor)
        copy = QPushButton("复制全部详情")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(text))
        layout.addWidget(copy)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def change_labels(self, value):
        self.canvas.label_mode = value
        if not self.loading:
            self.canvas.reset_interaction()
            self.canvas.update_labels(self.project)

    def map_selected(self, uid):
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

    def _restore_edit(self, source, destination):
        if self.thread or not source:
            return
        destination.append(self.project.clone())
        restored = source.pop()
        preserve_plot_numbers(self.project, restored)
        # Either command can follow an export. Frozen numbers cannot be reused.
        restored.revision = max(restored.revision, self.project.revision + int(self.project.published))
        restored.published = False
        self.project = restored
        self.dirty = True
        self.sync_image()
        self.refresh()

    def undo(self):
        if self.thread:
            return
        if self.pending:
            self.pending = False
            self.refresh(layout_changed=False)
            return
        self._restore_edit(self.undo_stack, self.redo_stack)

    def redo(self):
        if not self.pending:
            self._restore_edit(self.redo_stack, self.undo_stack)

    def help(self):
        QMessageBox.information(
            self,
            "操作说明",
            "1. 新建项目，载入底图并标定，或直接建立米制矩形田块。\n"
            "2. 逐点画田界，再画 A/B 分区；右键或 Enter 完成，退格退一点，Esc 取消。\n"
            "3. 选择分区，在右侧②填写行长、行距、几行区、走道和机具实际行距；可在②“比较排布方案”预览后选择，或直接点“一键排列当前分区”。\n"
            "4. 分区锁定后不受其他分区重算影响。编辑节点后右键应用。\n"
            "5. 在③导入材料，或用“田间试验设计”按地点设置重复、对照和缺种预留。请先核对预览。\n"
            "6. 预览装种顺序，保存工程，再导出定稿。需保留工程及同目录附件。\n"
            "右侧四个步骤的 ✓ / ● / ○ 表示已完成、当前该做、未开始。地图快捷键（先点一下地图）：V 平移、B 画田界、R 画分区、E 编辑分区、M 测距、F 适应全图。\n\n"
            "方向约定：角度 0° 的种植行沿 +X；90° 沿 +Y。旧机播的局部网格上→下对应种植方向，左→右对应横向。\n"
            "普通图片标尺与控制点拟合不代表测绘精度。本版不生成导航指令。",
        )

    def closeEvent(self, event):
        if not self.can_discard():
            event.ignore()
            return
        self.tile_timer.stop()
        self._tile_generation += 1
        self._tile_queued = False
        if self.store:
            self.store.close()
        event.accept()

    def render_map(self, png, pdf):
        return render_map(self.project, png, pdf)
