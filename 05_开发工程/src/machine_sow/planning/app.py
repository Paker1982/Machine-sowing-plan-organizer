from __future__ import annotations

import sys

from PySide6.QtCore import QEvent, QTimer, Qt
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
    QStackedWidget,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from .canvas import FieldCanvas, mode_hint
from .desktop_style import apply_desktop_style
from .dialogs import LegacyDialog
from .file_actions import FileActionsMixin
from .geometry import block_label, preserve_plot_numbers, statistics
from .geometry_actions import GeometryActionsMixin
from .imagery import crs_label
from .map_render import render_map
from .map_toolbar import MapToolbar
from .models import Project
from .panels import RegionPanel, WorkflowPanel
from .project_bar import ProjectBar
from .record_table import RecordTable
from .start_panel import StartPanel
from .region_actions import RegionActionsMixin
from .table_panel import TablePanel
from .tasks import TaskRunnerMixin
from .trial_report import plot_trial_labels


class MainWindow(TaskRunnerMixin, FileActionsMixin, GeometryActionsMixin, RegionActionsMixin, QMainWindow):
    """Main planning window. Panels build widgets; the mixins hold file, geometry and task commands."""

    def __init__(self):
        super().__init__()
        apply_desktop_style(self)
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
        screen = self.screen().availableGeometry()
        self.resize(min(1440, screen.width() - 32), min(920, screen.height() - 52))
        self._selecting_from_map = False
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        self._build_menus()
        central = QWidget()
        central.setObjectName("workspace")
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(central)
        self.project_bar = ProjectBar(self)
        self.banner = self.project_bar.message
        root.addWidget(self.project_bar)
        self.pages = QStackedWidget()
        root.addWidget(self.pages, 1)
        self.editor = QWidget()
        self.editor.setObjectName("stage")
        editor_layout = QVBoxLayout(self.editor)
        editor_layout.setContentsMargins(12, 10, 12, 10)
        editor_layout.setSpacing(10)
        self.pages.addWidget(self.editor)
        split = QSplitter()
        self.splitter = split
        split.setChildrenCollapsible(False)
        split.setHandleWidth(10)
        editor_layout.addWidget(split, 1)
        self.tabs = QTabWidget()
        self.canvas = FieldCanvas()
        self.left_panel = RegionPanel(self)
        split.addWidget(self.left_panel)
        self.tabs.addTab(self.canvas, "地图")
        self.table = RecordTable()
        self.table.setSelectionBehavior(RecordTable.SelectRows)
        self.table.selectionModel().selectionChanged.connect(self.table_selected)
        self.plot_panel = TablePanel(self, self.table)
        self.tabs.addTab(self.plot_panel, "小区与材料")
        self.events = RecordTable()
        self.event_panel = TablePanel(self, self.events, events=True)
        self.tabs.addTab(self.event_panel, "装种顺序预览")
        split.addWidget(self.tabs)
        self.workflow = WorkflowPanel(self)
        self.workflow.setMinimumWidth(300)
        split.addWidget(self.workflow)
        split.setStretchFactor(1, 1)
        split.setSizes([215, 830, 344])
        self.map_toolbar = MapToolbar(self)
        editor_layout.insertWidget(0, self.map_toolbar)
        self.start_panel = StartPanel(self)
        self.pages.addWidget(self.start_panel)
        self.canvas.modeChanged.connect(self.show_workspace)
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
        self.summary.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setProperty("role", "hint")
        self.statusBar().addPermanentWidget(self.summary)
        self.summary.setContentsMargins(0, 0, 12, 0)
        self.statusBar().showMessage(mode_hint("pan"))
        self.summary.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.statusBar().setSizeGripEnabled(False)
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

    def open_legacy(self):
        LegacyDialog(self).exec()

    def show_workspace(self, *args):
        home = not (
            self.project.boundary
            or self.project.image
            or self.project.regions
            or self.project.exclusions
            or self.canvas.mode != "pan"
        )
        self.pages.setCurrentWidget(self.start_panel if home else self.editor)
        self.statusBar().setVisible(not home)
        if home:
            self.banner.setText(f"离线桌面版   ·   V{__version__}")
        elif not self.pending:
            self.banner.setText(self._project_status())
        self.project_bar.sync(home)

    def _project_status(self):
        saved = "未保存" if self.dirty else ("已保存" if self.store else "尚未另存")
        return (
            f"布局 v{self.project.revision}   ·   {'已冻结' if self.project.published else '草稿'}   ·   {saved}"
            + ("   ·   待重算" if any(r.stale for r in self.project.regions) else "")
        )

    def showEvent(self, event):
        super().showEvent(event)
        self.show_workspace()
        if self.project.boundary or self.project.image:
            QTimer.singleShot(0, self.canvas.fit_all)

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
            self.tools_menu.addAction("原机播模块", self.open_legacy)
            self.help_menu = self.menuBar().addMenu("帮助")
            self.help_menu.addAction("操作说明", self.help)
        else:
            self.menuBar().addAction("原机播模块", self.open_legacy)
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
            self.tabs.setCurrentIndex(0)
            self.canvas.fit_all()
            if self.isVisible():
                QTimer.singleShot(0, self.canvas.fit_all)

    def _refresh_controls(self):
        current = self.selected_uid
        self.left_panel.populate(self.project)
        index = next(
            (i for i, r in enumerate(self.project.regions) if r.uid == current),
            0 if self.project.regions else -1,
        )
        self.regions.setCurrentRow(index)
        self.selected_uid = self.project.regions[index].uid if index >= 0 else None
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
                    "材料ID": (p.material or {}).get("material_id", ""),
                }
                for r in self.project.regions
                for p in r.plots
            ]
            self._plot_rows = {record["小区ID"]: i for i, record in enumerate(records)}
            if layout_changed:
                # Row positions can now refer to other plots, or another project.
                self.table.selectionModel().clear()
            self.table.replace(records)
            for record in records:
                if record.get("安排状态") == "缺种预留":
                    uid = record["小区ID"]
                    plot = self.canvas.plot_items[uid]
                    tip = f"{record['分区']} / 小区 {record['小区编号']}\n缺种预留 · 计划材料 {record['计划材料']}"
                    plot.setToolTip(tip)
                    if uid in self.canvas.label_items:
                        self.canvas.label_items[uid].setToolTip(tip)
        self.events.replace([], keep_headers=True)

    def _refresh_status(self):
        stats = self._layout_stats
        areas = " | ".join(
            f"{region.name}：占地 {row['占地面积_m2']:.1f} m²，未利用 {row['未利用面积_m2']:.1f} m²"
            for region, row in zip(self.project.regions, stats["regions"])
        )
        planted = sum(row["占地面积_m2"] for row in stats["regions"])
        remaining = sum(row["未利用面积_m2"] for row in stats["regions"])
        self.summary.setText(
            f"{stats['rows']:,} 条种植行    ·    占地 {planted:,.1f} m²    ·    未利用 {remaining:,.1f} m²"
            if stats["regions"]
            else ""
        )
        self.summary.setToolTip(areas.replace(" | ", "\n"))
        self.show_workspace()
        self.coordinate_label.setText(
            self.project.coordinate_source
            + "\n"
            + (crs_label(self.project.crs) if self.project.scale_ready else "未标定图片坐标")
            + ("\n尚未标定，不能计算米制容量" if not self.project.scale_ready else "")
        )
        self.setWindowTitle(
            f"{'* ' if self.dirty else ''}{self.project.name} — 田间机播规划 V{__version__}"
        )
        self.workflow.update_steps(self.project, self.region(), self.pending, self.dirty)
        self.workflow.set_pending(self.pending)
        if self.pending:
            self.banner.setText(self.PENDING_MESSAGE)
            self.banner.setToolTip(self.PENDING_MESSAGE)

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
            "1. 首页点“快速建田”，填入尺寸和行距。也可点“载入底图”，先标定普通图片再画田界。初次使用可直接打开双点示例。\n\n"
            "2. 在左侧选分区，右侧展开“分区参数”。走道、退让、起点与模板在下方折叠栏中。核对机具行距后，点“比较排布方案”或“一键排列当前分区”。\n\n"
            "3. 展开“材料”。已有顺序可直接导入，需设置多点、重复、对照或缺种时选择“田间试验设计”。在表内搜材料或输入 #12，双击有编号的记录定位地图。\n\n"
            "4. 从“检查与导出”预览装种顺序。保存工程，核对结果后导出定稿。请将工程和同目录附件一起保留。\n\n"
            "地图操作   左键加点，右键或 Enter 完成，退格撤回一点，Esc 取消。点击地图后可用 V 平移、B 画田界、R 画分区、E 编辑分区、M 测距、F 适应全图。\n"
            "方向   0° 沿 +X，90° 沿 +Y。原机播模块中，上下为种植方向，左右为横向。\n"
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
