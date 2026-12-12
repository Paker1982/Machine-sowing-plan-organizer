"""Interactive field-trial setup, preview and one-step commit."""

from __future__ import annotations

import secrets
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStyledItemDelegate,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .materials import read_source
from .record_table import RecordTable
from .store import checksum
from .trial_design import iter_trial_records, preview_trial_design


class _TrialCells(QStyledItemDelegate):
    """Keep status text legible even when the view highlights a selected row."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if index.column() < 3:
            return
        column = index.model().headerData(index.column(), Qt.Horizontal)
        fixed = (column == "类型" and option.text == "固定对照") or (
            column == "固定位置" and option.text.startswith("对照 · ")
        )
        missing = option.text == "缺种预留" and column.endswith(("缺种", "状态"))
        if fixed or missing:
            option.backgroundBrush = QColor("#fff0d9" if missing else "#e5f3ed")
            option.palette.setColor(QPalette.Text, QColor("#894710" if missing else "#106b58"))
            option.font.setBold(True)


class _Treatments(QAbstractTableModel):
    """Only edited control positions and per-site omissions need extra storage."""

    changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.controls = {}
        self.missing = {}
        self.records = []
        self.sites = []

    def reset_rows(self, rows, name, identity, sites):
        self.beginResetModel()
        self.records = [
            (r["source_row"], r["fields"].get(identity, ""), r["fields"].get(name, "")) for r in rows
        ]
        self.sites = list(sites.items())
        self.endResetModel()

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.records)

    def columnCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else 4 + len(self.sites)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            if section < 4:
                return ["原表行", "材料 ID", "材料名称", "固定位置"][section]
            return self.sites[section - 4][1] + " · 缺种"
        return None

    def flags(self, index):
        result = super().flags(index)
        if index.column() == 3:
            result |= Qt.ItemIsEditable
        elif index.column() >= 4:
            result |= Qt.ItemIsUserCheckable
        return result

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        row = self.records[index.row()]
        column = index.column()
        if column < 3 and role in (Qt.DisplayRole, Qt.ToolTipRole):
            return row[column]
        if column == 3:
            fixed = self.controls.get(row[0], "")
            if role == Qt.EditRole:
                return fixed
            if role == Qt.DisplayRole:
                return f"对照 · {fixed}" if fixed else "随机"
            if role == Qt.ToolTipRole:
                return "双击输入每个重复内的固定位置，清空后恢复随机排列。"
            if not fixed and role == Qt.ForegroundRole:
                return QColor("#586e66")
        if column >= 4:
            site, name = self.sites[column - 4]
            missing = row[0] in self.missing.get(site, ())
            if role == Qt.CheckStateRole:
                return Qt.Checked if missing else Qt.Unchecked
            if role == Qt.DisplayRole and missing:
                return "缺种预留"
            if role == Qt.ToolTipRole:
                return f"勾选后，{name} 的各重复留空，其他地点不变。"
        return None

    def setData(self, index, value, role=Qt.EditRole):
        if not index.isValid():
            return False
        number = self.records[index.row()][0]
        column = index.column()
        if column == 3 and role == Qt.EditRole:
            text = str(value).strip()
            if text:
                self.controls[number] = text
            else:
                self.controls.pop(number, None)
        elif column >= 4 and role == Qt.CheckStateRole:
            selected = self.missing.setdefault(self.sites[column - 4][0], set())
            if value in (Qt.Checked, Qt.Checked.value):
                selected.add(number)
            else:
                selected.discard(number)
        else:
            return False
        self.dataChanged.emit(index, index)
        self.changed.emit()
        return True


def _label(text, role="hint"):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    label.setProperty("role", role)
    return label


def _section(layout, title):
    panel = QWidget()
    panel.setObjectName("trialSection")
    layout.addWidget(panel)
    body = QVBoxLayout(panel)
    body.setContentsMargins(12, 8, 12, 10)
    body.setSpacing(6)
    heading = QHBoxLayout()
    heading.addWidget(_label(title, "heading"))
    body.addLayout(heading)
    return body, heading


def _prepare_table(view):
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(31)
    view.horizontalHeader().setMinimumHeight(30)
    view.horizontalHeader().setMinimumSectionSize(52)
    view.setAlternatingRowColors(True)
    view.setShowGrid(False)
    view.setHorizontalScrollMode(QTableView.ScrollPerPixel)
    if not isinstance(view, QTableWidget):
        view.setItemDelegate(_TrialCells(view))


class TrialDesignDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.original = window.project.clone()
        self.source = None
        self.plan = None
        self.setWindowTitle("田间试验设计")
        screen = window.screen().availableGeometry()
        self.resize(min(1080, screen.width() - 36), min(730, screen.height() - 52))
        self.setStyleSheet("""
            TrialDesignDialog { background: #f4f7f6; }
            QWidget#trialSection { background: white; border: 1px solid #d6e2dd; border-radius: 8px; }
            QLabel#trialStep { color: #106b58; background: #e5f3ed; font-weight: 600;
                               border-radius: 6px; padding: 4px 10px; }
            QLabel#trialEmpty { color: #47645b; background: #f4f7f6; border-radius: 6px;
                                font-size: 14px; padding: 8px; }
            QTableView { alternate-background-color: #f7faf9; }
            QTableView::item { padding: 2px 6px; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(9)
        self._build_settings(layout)
        self._build_sites(layout)
        self._build_tables(layout)
        self._build_actions(layout)
        self.model.changed.connect(self._invalidate)
        self.sites.itemChanged.connect(self._update_rows)
        self.name.currentIndexChanged.connect(self._update_rows)
        self.identity.currentIndexChanged.connect(self._update_rows)
        self.seed.valueChanged.connect(self._invalidate)
        self.replicates.valueChanged.connect(self._invalidate)
        self._update_rows()

    def _build_settings(self, layout):
        body, heading = _section(layout, "材料与重复")
        heading.addSpacing(8)
        heading.addWidget(_label("各地点独立随机。清单、地点名、种子和设置相同，排列可复现。"), 1)
        self.step = QLabel()
        self.step.setObjectName("trialStep")
        heading.addWidget(self.step)
        file_bar = QHBoxLayout()
        body.addLayout(file_bar)
        choose = QPushButton("选择材料表")
        choose.setProperty("role", "accent")
        choose.clicked.connect(self._choose)
        file_bar.addWidget(choose)
        self.filename = _label("支持 Excel（.xlsx）或 UTF-8 CSV，每种材料一行。")
        self.filename.setWordWrap(False)
        self.filename.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        file_bar.addWidget(self.filename, 1)
        self.name = QComboBox()
        self.identity = QComboBox()
        for combo in (self.name, self.identity):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(4)
            combo.setPlaceholderText("待载入")
        self.replicates = QSpinBox()
        self.replicates.setRange(1, 1_000_000)
        self.replicates.setValue(2)
        self.seed = QSpinBox()
        self.seed.setRange(0, 2_147_483_647)
        self.seed.setValue(2026)
        settings = QHBoxLayout()
        settings.setSpacing(5)
        body.addLayout(settings)
        for label, control, stretch in [
            ("材料名称", self.name, 3),
            ("材料 ID", self.identity, 3),
            ("重复数", self.replicates, 1),
            ("随机种子", self.seed, 2),
        ]:
            settings.addWidget(QLabel(label))
            settings.addWidget(control, stretch)
            control.setAccessibleName(label)
        randomize = QPushButton("换种子")
        randomize.clicked.connect(lambda: self.seed.setValue(secrets.randbelow(2_147_483_648)))
        settings.addWidget(randomize)

    def _build_sites(self, layout):
        body, heading = _section(layout, "试验地点")
        heading.addSpacing(8)
        heading.addWidget(
            _label("勾选分区，双击修改地点名。按小区编号升序划分重复，请核对区组是否连片。"), 1
        )
        self.sites = QTableWidget(len(self.original.regions), 4)
        self.sites.setHorizontalHeaderLabels(["选用分区", "地点名", "小区容量", "分区状态"])
        _prepare_table(self.sites)
        self.sites.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        body.addWidget(self.sites)
        self.sites.ensurePolished()
        heading_height = max(30, self.sites.horizontalHeader().sizeHint().height())
        row_height = self.sites.verticalHeader().defaultSectionSize()
        self.sites.setFixedHeight(heading_height + 4 + min(3, self.sites.rowCount()) * row_height)
        self._site_rows = {}
        for i, region in enumerate(self.original.regions):
            self._site_rows[region.uid] = i
            ready = not (region.locked or region.stale or not region.plots)
            for j, text in enumerate([region.name, region.name, str(len(region.plots)), ""]):
                item = QTableWidgetItem(text)
                if j != 1:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if j == 0:
                    item.setCheckState(
                        Qt.Checked if ready and region.uid == self.window.selected_uid else Qt.Unchecked
                    )
                if not ready:
                    item.setFlags(Qt.NoItemFlags)
                self.sites.setItem(i, j, item)

    def _build_tables(self, layout):
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        inputs = QWidget(self)
        content = QVBoxLayout(inputs)
        content.setContentsMargins(10, 6, 10, 8)
        self.instructions = _label(
            "双击“固定位置”填写每个重复内的对照位置（从 1 开始），留空随机。勾选缺种后，仅该地点各重复原位留空。"
        )
        content.addWidget(self.instructions)
        self.empty = _label("选择材料表后，在这里核对材料、设置固定对照和各地点缺种。")
        self.empty.setObjectName("trialEmpty")
        self.empty.setAlignment(Qt.AlignCenter)
        content.addWidget(self.empty, 1)
        self.model = _Treatments(self)
        self.materials = QTableView()
        self.materials.setModel(self.model)
        _prepare_table(self.materials)
        content.addWidget(self.materials)
        self.tabs.addTab(inputs, "固定对照与缺种")
        self.table = RecordTable()
        _prepare_table(self.table)
        self.table.setSelectionBehavior(QTableView.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.tabs.addTab(self.table, "试验排列预览")

    def _build_actions(self, layout):
        self.status = _label("")
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        buttons.addWidget(_label("预览不改工程。应用后将替换所选分区的材料，可一次撤销。"), 1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        self.preview_button = QPushButton("生成预览")
        self.preview_button.setProperty("role", "accent")
        self.preview_button.clicked.connect(self.preview)
        self.apply_button = QPushButton("应用设计")
        self.apply_button.setProperty("role", "primary")
        self.apply_button.clicked.connect(self.apply)
        for button in (cancel, self.preview_button, self.apply_button):
            button.setAutoDefault(False)
            button.setMinimumWidth(96)
            buttons.addWidget(button)

    def _message(self, text, warning=False):
        bg, fg = ("#fff0d9", "#7c410d") if warning else ("#e5f3ed", "#173b34")
        self.status.setStyleSheet(f"background:{bg}; color:{fg}; padding:8px 10px; border-radius:6px;")
        self.status.setText(text)

    def _selected(self):
        return {
            key: self.sites.item(i, 1).text().strip()
            for key, i in self._site_rows.items()
            if self.sites.item(i, 0).checkState() == Qt.Checked
        }

    def _id_column(self):
        return self.identity.currentText() if self.identity.currentIndex() > 0 else ""

    def _capacity(self, sites, required):
        """Show potential shortages before preview, without triggering another edit."""
        short = []
        with QSignalBlocker(self.sites):
            for i, region in enumerate(self.original.regions):
                item = self.sites.item(i, 3)
                remaining = len(region.plots) - required
                color = "#526961"
                if region.locked:
                    state = "已锁定"
                elif region.stale or not region.plots:
                    state = "需排列"
                elif not required:
                    state = "可用"
                elif remaining < 0:
                    state, color = f"不足 {-remaining} 区", "#894710"
                    if region.uid in sites:
                        short.append(sites[region.uid])
                else:
                    state, color = f"可用 · 余 {remaining} 区", "#106b58"
                item.setText(state)
                item.setForeground(QColor(color))
        return short

    def _invalidate(self):
        self.plan = None
        self.apply_button.setEnabled(False)
        self.table.replace([])
        self.tabs.setCurrentIndex(0)
        self.tabs.setTabEnabled(1, False)
        sites = self._selected()
        n = len(self.model.records)
        required = n * self.replicates.value()
        short = self._capacity(sites, required)
        self.preview_button.setEnabled(bool(n and sites))
        if not n:
            self.step.setText("1 / 3   选择材料")
            self._message("请先选择材料表。材料名称有重复时，请指定唯一的材料 ID 列。")
        elif not sites:
            self.step.setText("2 / 3   选择地点")
            self._message("请勾选至少一个可用分区。", True)
        else:
            self.step.setText("2 / 3   核对设置")
            text = f"已选 {len(sites)} 个地点  ·  每点 {n} 份材料 × {self.replicates.value()} 重复，需 {required} 个小区。"
            if short:
                self._message(text + f" {short[0]} 容量不足，缺种也保留位置。", True)
            else:
                missing = sum(len(self.model.missing.get(uid, ())) for uid in sites)
                self._message(
                    text + f" 固定对照 {len(self.model.controls)} 份，"
                    f"缺种预留 {missing * self.replicates.value()} 区。请生成预览。"
                )

    def _update_rows(self):
        rows = self.source["rows"] if self.source else []
        self.model.reset_rows(rows, self.name.currentText(), self._id_column(), self._selected())
        self.name.setEnabled(bool(rows))
        self.identity.setEnabled(bool(rows))
        self.instructions.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        self.materials.setVisible(bool(rows))
        header = self.materials.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        for column, width in enumerate((80, 130, 155, 130)):
            self.materials.setColumnWidth(column, width)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setMinimumSectionSize(80)
        for index, (_, site) in enumerate(self.model.sites, 4):
            width = header.fontMetrics().horizontalAdvance(site + " · 缺种") + 28
            self.materials.setColumnWidth(index, max(134, min(250, width)))
        self._invalidate()

    def set_site(self, region_uid, site, selected=True):
        i = self._site_rows[region_uid]
        self.sites.item(i, 1).setText(site)
        self.sites.item(i, 0).setCheckState(Qt.Checked if selected else Qt.Unchecked)

    def set_control(self, source_row, position):
        index = next(i for i, row in enumerate(self.model.records) if row[0] == source_row)
        self.model.setData(self.model.index(index, 3), "" if position is None else str(position))

    def set_missing(self, region_uid, source_row, missing=True):
        index = next(i for i, row in enumerate(self.model.records) if row[0] == source_row)
        column = list(self._selected()).index(region_uid) + 4
        self.model.setData(
            self.model.index(index, column), Qt.Checked if missing else Qt.Unchecked, Qt.CheckStateRole
        )

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择试验材料表", "", "材料 (*.xlsx *.csv)")
        if not path:
            return
        try:
            sheet = None
            if Path(path).suffix.lower() == ".xlsx":
                from openpyxl import load_workbook

                wb = load_workbook(path, read_only=True)
                try:
                    names = wb.sheetnames
                finally:
                    wb.close()
                if len(names) > 1:
                    sheet, ok = QInputDialog.getItem(
                        self, "选择工作表", "材料工作表", names, editable=False
                    )
                    if not ok:
                        return
            self.load_source(path, sheet)
        except Exception as exc:  # noqa: BLE001 - show third-party workbook parse failures in the dialog
            self._invalidate()
            self._message(f"未载入新材料表。{exc}", True)

    def load_source(self, path, sheet=None):
        columns, rows, self.source = read_source(path, sheet)
        self.model.controls.clear()
        self.model.missing.clear()
        for control, choices, defaults in (
            (self.name, columns, ("材料名称", "材料", "material_name", "名称")),
            (self.identity, ["不指定", *columns], ("材料编号", "材料ID", "材料 ID", "material_id", "ID")),
        ):
            control.blockSignals(True)
            control.clear()
            control.addItems(choices)
            control.setCurrentText(next((name for name in defaults if name in columns), choices[0]))
            control.blockSignals(False)
        self.filename.setToolTip(str(path))
        self.filename.setText(f"{Path(path).name}  ·  {self.source['sheet']}  ·  {len(rows)} 份材料")
        self._update_rows()

    def preview(self):
        self._invalidate()
        if not self.source:
            self._message("请先选择材料表。", True)
            return False
        sites = self._selected()
        try:
            controls = {}
            for number, value in self.model.controls.items():
                if not value.isdecimal():
                    raise ValueError(f"原表第 {number} 行的固定位置须为正整数。")
                controls[number] = int(value)
            self.plan = preview_trial_design(
                self.original,
                self.source,
                sites=sites,
                name_column=self.name.currentText(),
                id_column=self._id_column(),
                replicates=self.replicates.value(),
                seed=self.seed.value(),
                controls=controls,
                missing_by_site={key: self.model.missing.get(key, set()) for key in sites},
            )
        except ValueError as exc:
            self._message(str(exc), True)
            return False
        records = []
        for item in iter_trial_records(self.plan.project):
            material = item["material"]
            trial = material["trial"]
            if trial["design_uid"] != self.plan.event["design_uid"]:
                continue
            records.append(
                {
                    "地点": trial["site"],
                    "分区": item["region"].name,
                    "小区编号": item["plot"].number,
                    "重复": trial["replicate"],
                    "区组内位置": trial["position"],
                    "材料 ID": material["material_id"],
                    "材料名称": material["name"],
                    "类型": "固定对照" if trial["is_control"] else "参试材料",
                    "状态": "缺种预留" if trial["missing"] else "播种",
                    "原表行": material["source_row"],
                }
            )
        self.table.replace(records)
        widths = (90, 88, 86, 62, 100, 100, 158, 94, 94, 76)
        for column, width in enumerate(widths):
            self.table.setColumnWidth(column, width)
        self.tabs.setTabEnabled(1, True)
        self.tabs.setCurrentIndex(1)
        self.step.setText("3 / 3   确认预览")
        self.apply_button.setEnabled(True)
        self._message(self._summary())
        return True

    def _summary(self):
        event = self.plan.event
        sites = event["sites"]
        n = event["replicates"] * event["treatment_count"] * len(sites)
        missing = sum(len(site["reserved"]) for site in sites)
        spare = sum(site["capacity"] for site in sites) - n
        replaced = sum(site["replaced"] for site in sites)
        cleared = sum(site["cleared"] for site in sites)
        text = (
            f"{event['method']}，{len(sites)} 地点，每点 {event['replicates']} 重复。"
            f"共播种 {n - missing} 区，缺种预留 {missing} 区，余下 {spare} 区留空。"
            f"将替换 {replaced} 个原分配，清空 {cleared} 个原分配。"
        )
        if event["treatment_count"] - len(event["controls"]) < 2:
            text += " 仅一份材料可动，改变种子不会改变顺序。"
        return text

    def apply(self):
        if not self.plan:
            return False
        question = self._summary() + "\n将整体替换所选分区，其他分区保持原样。可一次撤销。是否应用？"
        if (
            QMessageBox.question(
                self, "确认试验设计", question, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            != QMessageBox.Yes
        ):
            return False
        window = self.window
        try:
            if window.pending or window.thread or window.project != self.original:
                raise ValueError("工程已改变，请关闭试验设计并重新打开。")
            if checksum(Path(self.source["path"])) != self.source["sha256"]:
                raise ValueError("材料表已改变，请重新选择材料表。")
        except (ValueError, OSError) as exc:
            self._invalidate()
            self._message(str(exc), True)
            return False
        window.checkpoint()
        window.project = self.plan.project
        window.refresh()
        window.tabs.setCurrentIndex(1)
        self.accept()
        return True


def open_trial_design(window):
    if window.thread or window.pending:
        window.error("请先结束当前任务或应用待生效的分区参数，再进行试验设计。")
        return False
    if not any(r.plots and not r.stale and not r.locked for r in window.project.regions):
        window.error("请先排列至少一个分区并解除锁定。")
        return False
    dialog = TrialDesignDialog(window)
    try:
        return dialog.exec() == QDialog.Accepted
    finally:
        dialog.deleteLater()
