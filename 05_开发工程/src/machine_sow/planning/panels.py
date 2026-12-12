"""Region list and guided workflow for the planning window."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .canvas import COLORS
from .trial_design import active_sites

PARAMETER_SPECS = [
    ("row_length", "行长（米）", 0, 100000, 0),
    ("row_spacing", "行距（米）", 0, 1000, 0),
    ("rows_per_plot", "每小区行数", 1, 100, 2),
    ("end_gap", "行端走道（米）", 0, 10000, 0),
    ("side_gap", "附加走道（米）", 0, 10000, 0),
    ("margin", "边界退让（米）", 0, 10000, 0),
    ("angle", "方向（度）", -360, 360, 0),
    ("offset_x", "纵向偏移（米）", -10000, 10000, 0),
    ("offset_y", "横向偏移（米）", -10000, 10000, 0),
]
CORNERS = ["左上", "右上", "左下", "右下"]


def _button(title, callback, layout=None, tip="", role=""):
    button = QPushButton(title)
    button.clicked.connect(callback)
    if tip:
        button.setToolTip(tip)
    if role:
        button.setProperty("role", role)
    if layout is not None:
        layout.addWidget(button)
    return button


def _label(text="", role="hint", wrap=True):
    label = QLabel(text)
    label.setProperty("role", role)
    label.setTextFormat(Qt.PlainText)
    if wrap:
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return label


def _toggle(text):
    button = QToolButton()
    button.setCheckable(True)
    button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    button.setArrowType(Qt.RightArrow)
    button.setText(text)
    button.setMinimumHeight(26)
    button.toggled.connect(lambda on: button.setArrowType(Qt.DownArrow if on else Qt.RightArrow))
    button.setStyleSheet("""
        QToolButton {border:1px solid transparent;text-align:left;color:#195345;font-weight:600;padding:2px;}
        QToolButton:hover {background:#e9f4ef;border-radius:5px;}
        QToolButton:focus {border-color:#39957c;border-radius:5px;}
    """)
    return button


class StepSection(QFrame):
    """The active step follows the task, but any section can be reopened."""

    def __init__(self, number, title):
        super().__init__()
        self.number, self.title, self.state = number, title, "todo"
        self.setObjectName("step")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(11, 7, 11, 8)
        layout.setSpacing(3)
        self.header = _toggle(title)
        layout.addWidget(self.header)
        self.note = _label()
        layout.addWidget(self.note)
        self.body_widget = QWidget()
        self.body = QVBoxLayout(self.body_widget)
        self.body.setContentsMargins(1, 7, 1, 3)
        self.body.setSpacing(8)
        layout.addWidget(self.body_widget)
        self.header.toggled.connect(self.body_widget.setVisible)
        self.body_widget.hide()

    def expand(self, expanded):
        self.header.setChecked(expanded)

    def set_state(self, state, note):
        self.state = state
        prefix = {"current": "●", "done": "✓", "todo": "○"}[state]
        self.header.setText(f"{prefix}  {self.number}   {self.title}")
        self.header.setAccessibleName(f"第 {self.number} 步，{self.title}")
        self.note.setText(note)
        self.note.setVisible(bool(note))
        if self.property("phase") != state:
            self.setProperty("phase", state)
            border = "#76baa3" if state == "current" else "#d6e2dd"
            self.setStyleSheet(
                f"QFrame#step{{border:1px solid {border};border-radius:9px;background:white;}}"
            )


class _RegionRow(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(140, 55)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        rect = option.rect.adjusted(0, 2, -1, -2)
        active = bool(option.state & QStyle.State_Selected)
        painter.setPen(Qt.NoPen)
        painter.setBrush(
            QColor(
                "#e1f2eb" if active else "#f4f7f6" if option.state & QStyle.State_MouseOver else "#ffffff"
            )
        )
        painter.drawRoundedRect(rect, 7, 7)
        painter.setBrush(QColor(COLORS[index.row() % len(COLORS)]))
        painter.drawRoundedRect(rect.x() + 10, rect.y() + 11, 5, 29, 2, 2)
        area = rect.adjusted(24, 4, -6, -4)
        painter.setPen(QColor("#134e40" if active else "#24483d"))
        font = QFont(option.font)
        font.setWeight(QFont.DemiBold)
        font.setPixelSize(14)
        painter.setFont(font)
        title = painter.fontMetrics().elidedText(index.data(Qt.UserRole), Qt.ElideRight, area.width())
        painter.drawText(area, Qt.AlignTop | Qt.AlignLeft, title)
        font.setPixelSize(12)
        font.setWeight(QFont.Normal)
        painter.setFont(font)
        painter.setPen(QColor("#45675b"))
        painter.drawText(
            area,
            Qt.AlignBottom | Qt.AlignLeft,
            painter.fontMetrics().elidedText(index.data(Qt.UserRole + 1), Qt.ElideRight, area.width()),
        )
        painter.restore()


class RegionPanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setMinimumWidth(192)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)
        pane = QFrame()
        pane.setProperty("role", "panel")
        form = QVBoxLayout(pane)
        form.setContentsMargins(12, 13, 12, 12)
        form.setSpacing(8)
        outer.addWidget(pane, 3)
        header = QHBoxLayout()
        form.addLayout(header)
        header.addWidget(_label("田间分区", "heading", False))
        header.addStretch()
        self.count = _label("0", "badge", False)
        header.addWidget(self.count)
        self.regions = QListWidget()
        self.regions.setItemDelegate(_RegionRow(self.regions))
        self.regions.setMouseTracking(True)
        self.regions.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.regions.setStyleSheet("QListWidget{border:none;outline:none}")
        self.regions.currentRowChanged.connect(window.select_region)
        form.addWidget(self.regions, 1)
        self.empty = _label("划分区域后，可分别设置行距、方向和材料。")
        form.addWidget(self.empty)
        self.whole = _button("整个田块作为分区", window.region_from_field, form, role="accent")
        self.draw_button = _button("＋  画分区", lambda: window.draw("region"), form)
        self.locked = QCheckBox("锁定当前分区")
        self.locked.toggled.connect(window.lock_region)
        form.addWidget(self.locked)
        row = QHBoxLayout()
        form.addLayout(row)
        self.rename = _button("重命名", window.rename_region, row)
        self.remove = _button("删除", window.delete_region, row, "删除当前分区（可撤销）", "remove")

        reserved = QFrame()
        reserved.setProperty("role", "panel")
        outer.addWidget(reserved, 2)
        area = QVBoxLayout(reserved)
        area.setContentsMargins(12, 12, 12, 12)
        area.setSpacing(8)
        h = QHBoxLayout()
        area.addLayout(h)
        h.addWidget(_label("预留区", "heading", False))
        h.addStretch()
        self.add_reserved = QPushButton("添加")
        self.add_reserved.setProperty("role", "quiet")
        menu = QMenu(self.add_reserved)
        for kind in ("禁种区", "道路", "地头"):
            menu.addAction(kind, lambda checked=False, m=kind: window.draw(m))
        self.add_reserved.setMenu(menu)
        h.addWidget(self.add_reserved)
        self.exclusions = QListWidget()
        self.exclusions.setStyleSheet(
            "QListWidget{border:none;}QListWidget::item{padding:7px;border-radius:5px;}"
        )
        self.no_reserved = _label("可画出道路、地头或禁种区，排列时会避开这些位置。")
        area.addWidget(self.no_reserved)
        area.addWidget(self.exclusions, 1)
        row = QHBoxLayout()
        area.addLayout(row)
        self.edit_reserved = _button("编辑所选", window.edit_exclusion, row)
        self.delete_reserved = _button("删除所选", window.delete_exclusion, row, role="remove")
        self.exclusions.currentRowChanged.connect(self._selected_exclusion)

    def _selected_exclusion(self, index):
        self.edit_reserved.setEnabled(index >= 0)
        self.delete_reserved.setEnabled(index >= 0)

    def populate(self, project):
        self.regions.clear()
        self.count.setText(str(len(project.regions)))
        for region in project.regions:
            n = len(region.plots)
            info = (
                "待重新排列"
                if region.stale
                else f"{n} 小区    已分配 {sum(bool(p.material) for p in region.plots)}"
            )
            title = region.name + ("  ·  已锁定" if region.locked else "")
            item = QListWidgetItem(title + "    " + info)
            item.setData(Qt.UserRole, title)
            item.setData(Qt.UserRole + 1, info)
            item.setToolTip(title + "\n" + info)
            self.regions.addItem(item)
        present = bool(project.regions)
        self.empty.setVisible(not present)
        self.whole.setVisible(not present)
        for button in (self.whole, self.draw_button, self.add_reserved):
            button.setEnabled(bool(project.boundary))
        for button in (self.rename, self.remove, self.locked):
            button.setVisible(present)
        self.exclusions.clear()
        for i, e in enumerate(project.exclusions):
            self.exclusions.addItem(f"{i + 1}.  {e['kind']}")
        self.no_reserved.setVisible(not project.exclusions)
        self._selected_exclusion(-1)
        for button in (self.edit_reserved, self.delete_reserved):
            button.setVisible(bool(project.exclusions))


class WorkflowPanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self._current = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("workflowContent")
        content.setStyleSheet("QWidget#workflowContent {background:#f4f7f6}")
        self.scroll.setWidget(content)
        outer.addWidget(self.scroll, 1)
        stages = QVBoxLayout(content)
        stages.setContentsMargins(0, 0, 1, 0)
        stages.setSpacing(7)
        self.sections = [
            StepSection(i, title)
            for i, title in enumerate(("田块与坐标", "分区参数", "材料", "检查与导出"), 1)
        ]
        self.step_field, self.step_params, self.step_material, self.step_export = self.sections
        for section in self.sections:
            section.header.clicked.connect(lambda on, s=section: self.open_step(s) if on else None)
            stages.addWidget(section)
        stages.addStretch()
        body = self.step_field.body
        row = QHBoxLayout()
        body.addLayout(row)
        self.image_button = _button("载入底图", window.load_image, row)
        self.rectangle_button = _button("矩形田块", window.rectangle, row)
        _button("画田界", lambda: window.draw("field"), row)
        self.coordinate_label = _label()
        body.addWidget(self.coordinate_label)
        grid = QGridLayout()
        body.addLayout(grid)
        grid.addWidget(_button("两点尺度标定", lambda: self.pair("scale")), 0, 0)
        grid.addWidget(_button("控制点配准", window.control_points), 0, 1)
        grid.addWidget(_button("重新定位底图", window.relocate_image), 1, 0)
        self.coordinate_button = _button("坐标详情", window.coordinate_details)
        grid.addWidget(self.coordinate_button, 1, 1)

        body = self.step_params.body
        self.new_region = _button("整个田块作为分区", window.region_from_field, body, role="accent")
        self.parameters = QWidget()
        form = QVBoxLayout(self.parameters)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        body.addWidget(self.parameters)
        self.inputs = {}
        for key, title, minimum, maximum, value in PARAMETER_SPECS:
            spin = QSpinBox() if key == "rows_per_plot" else QDoubleSpinBox()
            spin.setRange(minimum, maximum)
            if isinstance(spin, QDoubleSpinBox):
                spin.setDecimals(3)
                spin.setSingleStep(0.1)
            spin.setValue(value)
            spin.setAccessibleName(title)
            spin.valueChanged.connect(window.parameters_changed)
            self.inputs[key] = spin
        self.inputs["angle"].setToolTip("从项目 +X 方向逆时针量取。0° 沿 +X，90° 沿 +Y。")
        self.width_label = _label("", "smallHeading", False)
        self.ports = QComboBox()
        self.ports.addItems(["2", "4"])
        self.spacing = QDoubleSpinBox()
        self.spacing.setRange(0, 1000)
        self.spacing.setDecimals(3)
        self.spacing.setSingleStep(0.1)
        self.spacing.valueChanged.connect(window.parameters_changed)
        self.machine_start = QComboBox()
        self.machine_start.addItems(CORNERS)
        self.field_start = QComboBox()
        self.field_start.addItems(CORNERS)
        self.field_mode = QComboBox()
        self.field_mode.addItems(["蛇形", "单向逐行"])
        for combo in [self.ports, self.machine_start, self.field_start, self.field_mode]:
            combo.currentIndexChanged.connect(window.parameters_changed)

        def form_layout(parent):
            table = QFormLayout()
            table.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            table.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
            table.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            table.setVerticalSpacing(6)
            table.setHorizontalSpacing(10)
            parent.addLayout(table)
            return table

        basic = form_layout(form)
        for key, title, *_ in PARAMETER_SPECS[:3]:
            basic.addRow(title, self.inputs[key])
        basic.addRow("小区宽度", self.width_label)
        basic.addRow("方向（度）", self.inputs["angle"])
        basic.addRow("投种口数", self.ports)
        spacing_row = QHBoxLayout()
        spacing_row.addWidget(self.spacing, 1)
        self.same_spacing = _button("同行距", self.sync_spacing, spacing_row, "把机具行距设为当前种植行距")
        basic.addRow("机具行距（米）", spacing_row)
        self.spacing_note = _label()
        self.spacing_note.setStyleSheet("color:#965013;")
        form.addWidget(self.spacing_note)
        self.advanced = _toggle("走道、退让与起排偏移")
        form.addWidget(self.advanced)
        offsets = QWidget()
        offsets_form = QVBoxLayout(offsets)
        offsets_form.setContentsMargins(0, 0, 0, 0)
        additional = form_layout(offsets_form)
        for key, title, *_ in PARAMETER_SPECS[3:]:
            if key != "angle":
                additional.addRow(title, self.inputs[key])
        _button("图上两点设置方向", lambda: self.pair("direction"), offsets_form)
        offsets.hide()
        form.addWidget(offsets)
        self.advanced.toggled.connect(offsets.setVisible)
        self.numbering = _toggle("编号、作业起点与模板")
        form.addWidget(self.numbering)
        modes = QWidget()
        mode_layout = QVBoxLayout(modes)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        details = form_layout(mode_layout)
        details.addRow("机播起点", self.machine_start)
        details.addRow("新增编号起点", self.field_start)
        details.addRow("新增编号方式", self.field_mode)
        _button("设置各作业块起点", window.block_start, mode_layout)
        row = QHBoxLayout()
        mode_layout.addLayout(row)
        _button("保存为模板", window.save_template, row)
        _button("套用模板", window.load_template, row)
        modes.hide()
        form.addWidget(modes)
        self.numbering.toggled.connect(modes.setVisible)

        body = self.step_material.body
        self.trial_button = _button("田间试验设计", window.design_trial, body, role="accent")
        body.addWidget(_label("每种材料一行，可设置多点、重复、对照和缺种。"))
        self.import_button = _button("导入材料到当前分区", window.import_material, body)
        body.addWidget(_label("已有种植顺序时，按清单或小区编号分配。"))
        self.clear_failure_button = _button("撤回失败的导入状态", window.clear_import_failure, body)
        self.preview = _button("预览装种顺序", window.preview_events, self.step_export.body, role="accent")
        self.step_export.body.addWidget(_label("核对每趟的投种口、缺种预留和空口，再导出定稿。"))

        self.pending_hint = _label("参数已改，地图仍显示原布局。请重新排列或撤销。")
        self.pending_hint.setStyleSheet(
            "color:#894510;background:#fff1da;border:1px solid #f0d8aa;border-radius:6px;padding:7px;"
        )
        outer.addWidget(self.pending_hint)
        self.pending_hint.hide()
        row = QHBoxLayout()
        outer.addLayout(row)
        self.compare_button = _button(
            "比较排布方案", window.compare_layouts, row, "先比较多个方向和偏移，确认后才应用", "accent"
        )
        self.calculate_button = _button(
            "一键排列当前分区", window.calculate, row, "使用当前参数重新排列", "primary"
        )
        self.export_button = _button(
            "导出定稿结果", window.export_results, outer, "保存工程并导出装种表、坐标和规划图"
        )
        for b in (self.calculate_button, self.compare_button, self.export_button):
            b.setMinimumHeight(34)

    def pair(self, mode):
        self.host.tabs.setCurrentIndex(0)
        self.host.canvas.set_mode(mode)
        self.host.canvas.setFocus()

    def sync_spacing(self):
        self.spacing.setValue(self.inputs["row_spacing"].value())

    def set_pending(self, pending):
        self.pending_hint.setVisible(pending)

    def open_step(self, section):
        for step in self.sections:
            step.expand(step is section)
        self.scroll.verticalScrollBar().setValue(0)

    def update_steps(self, project, region, pending, dirty):
        plots = region.plots if region else []
        n = len(plots)
        assigned = sum(bool(p.material) for p in plots)
        field_ready = bool(project.boundary and project.scale_ready)
        ready = bool(region and n and not region.stale and not pending)
        assigned_all = bool(n and assigned == n)
        trial_note = ""
        if ready:
            for r, event, site in active_sites(project):
                if r.uid != region.uid:
                    continue
                expected = event["replicates"] * event["treatment_count"]
                reserved = sum(p.uid in site["reserved"] for p in plots)
                assigned_all = assigned + reserved == expected
                trial_note = (
                    f"试验位置 {assigned + reserved}/{expected}，缺种预留 {reserved} 个"
                    if assigned_all
                    else "试验位置不全，请核对并重新设计"
                )
                break
        done = [
            field_ready,
            ready,
            bool(ready and assigned_all and project.import_state != "failed"),
            bool(project.published and not dirty and not pending),
        ]
        current = next((i for i, ok in enumerate(done) if not ok), 3)
        if done[3]:
            current = 3
        field_note = "田界已确定" if field_ready else "载入底图或建立矩形田块。"
        if project.image:
            field_note = "请在图上画田界。" if not field_ready else "底图与田界已就绪"
        if not project.scale_ready:
            field_note = "请先完成尺度标定或控制点配准。"
        params_note = "先将整块田设为分区，或在图上画分区。"
        if region:
            params_note = f"当前分区：{region.name}" + ("（已锁定）" if region.locked else "")
            params_note += "  ·  " + ("待重算" if region.stale or pending else f"{n} 个小区")
        material_note = trial_note or (f"已分配 {assigned} / {n} 个小区" if n else "排列后即可安排材料")
        if project.import_state == "failed":
            material_note += "  ·  上次导入失败"
        elif project.unassigned:
            material_note += f"  ·  未安排 {len(project.unassigned)} 条"
        notes = [
            field_note,
            params_note,
            material_note,
            f"布局 v{project.revision} 已冻结" if done[3] else "预览装种顺序并核对结果",
        ]
        for i, section in enumerate(self.sections):
            section.set_state("done" if done[i] else "current" if i == current else "todo", notes[i])
        key = (project.uid, region.uid if region else None, current)
        if key != self._current:
            self.open_step(self.sections[current])
            self._current = key
        self.new_region.setVisible(not region and field_ready)
        self.parameters.setVisible(region is not None)
        self.image_button.setEnabled(not project.boundary)
        self.rectangle_button.setEnabled(not project.boundary)
        self.clear_failure_button.setVisible(project.import_state == "failed")
        editable = bool(region and not region.locked)
        self.same_spacing.setEnabled(editable)
        self.spacing_note.setVisible(
            bool(region and abs(self.inputs["row_spacing"].value() - self.spacing.value()) > 1e-6)
        )
        self.spacing_note.setText("行距不一致，请核实机具规格或点“同行距”。")
        self.compare_button.setEnabled(editable and field_ready)
        self.calculate_button.setEnabled(editable and field_ready)
        self.import_button.setEnabled(ready)
        self.trial_button.setEnabled(
            not pending and any(r.plots and not r.stale and not r.locked for r in project.regions)
        )
        available = any(r.plots for r in project.regions)
        self.preview.setEnabled(available)
        self.export_button.setEnabled(available)
