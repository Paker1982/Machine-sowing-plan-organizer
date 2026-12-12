"""Interactive field-trial setup, preview and one-step commit."""

from __future__ import annotations

import secrets
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, Qt, Signal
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
    QSpinBox,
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
            return self.sites[section - 4][1] + "缺种"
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
        if column < 3 and role == Qt.DisplayRole:
            return row[column]
        if column == 3 and role in (Qt.DisplayRole, Qt.EditRole):
            return self.controls.get(row[0], "")
        if column >= 4 and role == Qt.CheckStateRole:
            missing = self.missing.get(self.sites[column - 4][0], ())
            return Qt.Checked if row[0] in missing else Qt.Unchecked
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


def _label(text):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    return label


class TrialDesignDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.original = window.project.clone()
        self.source = None
        self.plan = None
        self.setWindowTitle("田间试验设计")
        self.resize(1000, 730)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        title = _label("每个地点独立随机排列，同一清单、地点名、种子与设置可复现。")
        title.setStyleSheet("font-weight:600;color:#175b48;")
        layout.addWidget(title)
        file_bar = QHBoxLayout()
        layout.addLayout(file_bar)
        choose = QPushButton("选择材料表")
        choose.clicked.connect(self._choose)
        file_bar.addWidget(choose)
        self.filename = _label("选择 Excel 工作表或 UTF-8 CSV，每种材料一行。")
        file_bar.addWidget(self.filename, 1)
        self.name = QComboBox()
        self.identity = QComboBox()
        self.replicates = QSpinBox()
        self.replicates.setRange(1, 1_000_000)
        self.replicates.setValue(2)
        self.seed = QSpinBox()
        self.seed.setRange(0, 2_147_483_647)
        self.seed.setValue(2026)
        settings = QHBoxLayout()
        layout.addLayout(settings)
        for label, control in [
            ("材料名称", self.name),
            ("材料 ID", self.identity),
            ("重复数", self.replicates),
            ("随机种子", self.seed),
        ]:
            settings.addWidget(QLabel(label))
            settings.addWidget(control, 1)
        randomize = QPushButton("换种子")
        randomize.clicked.connect(lambda: self.seed.setValue(secrets.randbelow(2_147_483_648)))
        settings.addWidget(randomize)

        layout.addWidget(
            _label("勾选试验分区，双击地点名可修改。每个地点按小区编号升序连续划分重复，请核对区组是否连片。")
        )
        self.sites = QTableWidget(len(self.original.regions), 4)
        self.sites.setHorizontalHeaderLabels(["选用分区", "地点名", "小区容量", "分区状态"])
        self.sites.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.sites.verticalHeader().hide()
        self.sites.setMaximumHeight(min(148, 40 + len(self.original.regions) * 32))
        self.sites.setMinimumHeight(95)
        self._site_rows = {}
        for i, region in enumerate(self.original.regions):
            self._site_rows[region.uid] = i
            ready = not (region.locked or region.stale or not region.plots)
            status = "已锁定" if region.locked else ("可用" if ready else "需排列")
            for j, text in enumerate([region.name, region.name, str(len(region.plots)), status]):
                item = QTableWidgetItem(text)
                if j != 1:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if j == 0:
                    item.setCheckState(
                        Qt.Checked if ready and region.uid == window.selected_uid else Qt.Unchecked
                    )
                if not ready:
                    item.setFlags(Qt.NoItemFlags)
                self.sites.setItem(i, j, item)
        layout.addWidget(self.sites)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        inputs = QWidget(self)
        content = QVBoxLayout(inputs)
        content.addWidget(
            _label(
                "双击“固定位置”填写每个重复内的对照位置，从 1 开始。留空的材料随机排列。"
                "勾选某地点缺种后，该点各重复原位留空，其他材料和地点顺序不变。"
            )
        )
        self.model = _Treatments(self)
        self.materials = QTableView()
        self.materials.setModel(self.model)
        self.materials.verticalHeader().hide()
        self.materials.setAlternatingRowColors(True)
        self.materials.horizontalHeader().setMinimumSectionSize(92)
        self.materials.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        content.addWidget(self.materials)
        self.tabs.addTab(inputs, "固定对照与缺种")
        self.table = RecordTable()
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.tabs.addTab(self.table, "试验排列预览")
        self.status = _label("请选择材料表并核对分区。")
        self.status.setStyleSheet("background:#e7f2ec;color:#184f3a;padding:8px;")
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        buttons.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        self.preview_button = QPushButton("生成预览")
        self.preview_button.clicked.connect(self.preview)
        self.apply_button = QPushButton("应用设计")
        self.apply_button.setStyleSheet(
            "QPushButton:enabled{background:#287a5c;color:white;padding:7px 18px;border-radius:5px;}"
        )
        self.apply_button.clicked.connect(self.apply)
        for button in (cancel, self.preview_button, self.apply_button):
            button.setAutoDefault(False)
            buttons.addWidget(button)
        self.apply_button.setEnabled(False)
        self.model.changed.connect(self._invalidate)
        self.sites.itemChanged.connect(self._update_rows)
        self.name.currentIndexChanged.connect(self._update_rows)
        self.identity.currentIndexChanged.connect(self._update_rows)
        self.seed.valueChanged.connect(self._invalidate)
        self.replicates.valueChanged.connect(self._invalidate)

    def _selected(self):
        return {
            key: self.sites.item(i, 1).text().strip()
            for key, i in self._site_rows.items()
            if self.sites.item(i, 0).checkState() == Qt.Checked
        }

    def _id_column(self):
        return self.identity.currentText() if self.identity.currentIndex() > 0 else ""

    def _invalidate(self):
        self.plan = None
        self.apply_button.setEnabled(False)
        self.table.replace([])
        self.tabs.setCurrentIndex(0)
        if self.source:
            n = len(self.source["rows"])
            self.status.setText(
                f"每地点需 {n} 份材料 × {self.replicates.value()} 重复，共 {n * self.replicates.value()} 个小区。"
                "更改设置后请重新生成预览。"
            )

    def _update_rows(self):
        rows = self.source["rows"] if self.source else []
        self.model.reset_rows(rows, self.name.currentText(), self._id_column(), self._selected())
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
                    sheet, ok = QInputDialog.getItem(self, "选择工作表", "材料工作表", names, editable=False)
                    if not ok:
                        return
            self.load_source(path, sheet)
        except Exception as exc:  # noqa: BLE001 - show third-party workbook parse failures in the dialog
            self._invalidate()
            self.status.setText(f"未载入新材料表。{exc}")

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
        self.filename.setText(f"{Path(path).name}  ·  {self.source['sheet']}  ·  {len(rows)} 份材料")
        self._update_rows()

    def preview(self):
        self._invalidate()
        if not self.source:
            self.status.setText("请先选择材料表。")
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
            self.status.setText(str(exc))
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
        widths = (96, 84, 86, 64, 98, 100, 145, 96, 96, 76)
        for column, width in enumerate(widths):
            self.table.setColumnWidth(column, width)
        self.tabs.setCurrentIndex(1)
        self.apply_button.setEnabled(True)
        self.status.setText(self._summary())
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
            self.status.setText(str(exc))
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
