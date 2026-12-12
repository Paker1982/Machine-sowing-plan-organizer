from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..core import CORNER_DISPLAY
from .materials import read_source


class ImportDialog(QDialog):
    def __init__(self, columns, rows, source, parent=None):
        super().__init__(parent)
        self.setWindowTitle("材料预览与列映射")
        self.resize(850, 520)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.name = QComboBox()
        self.name.addItems(columns)
        self.identity = QComboBox()
        self.identity.addItems(["不指定"] + columns)
        self.number = QComboBox()
        self.number.addItems(["按清单顺序"] + columns)
        for name in ("材料名称", "material_name", "材料"):
            if name in columns:
                self.name.setCurrentText(name)
                break
        for name in ("材料编号", "material_id", "材料ID"):
            if name in columns:
                self.identity.setCurrentText(name)
                break
        form.addRow("材料名称列", self.name)
        form.addRow("材料 ID 列", self.identity)
        form.addRow("按小区编号匹配列", self.number)
        layout.addWidget(
            QLabel(
                f"来源：{source['sheet']}；共 {len(rows)} 条。原始字段全部保留。仅替换当前分区的材料分配。"
            )
        )
        table = QTableWidget(min(100, len(rows)), len(columns))
        table.setHorizontalHeaderLabels(columns)
        for i, row in enumerate(rows[:100]):
            for j, col in enumerate(columns):
                table.setItem(i, j, QTableWidgetItem(row["fields"][col]))
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(table)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class LegacyDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("原机播模块 · 矩形模式")
        self.resize(1000, 700)
        self.rows = None
        self.source = None
        self.result = None
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.length = QSpinBox()
        self.length.setRange(1, 10000)
        self.length.setValue(10)
        self.width = QSpinBox()
        self.width.setRange(1, 10000)
        self.width.setValue(10)
        self.field_start = QComboBox()
        self.field_start.addItems(list(CORNER_DISPLAY.values()))
        self.machine_start = QComboBox()
        self.machine_start.addItems(list(CORNER_DISPLAY.values()))
        self.mode = QComboBox()
        self.mode.addItems(["蛇形", "单向逐行"])
        self.ports = QComboBox()
        self.ports.addItems(["2", "4"])
        self.material_mode = QComboBox()
        self.material_mode.addItems(["不导入材料", "按清单顺序", "按田间编号"])
        self.name = QComboBox()
        self.number = QComboBox()
        for label, widget in [
            ("地块行数（沿机播方向材料数）", self.length),
            ("地块列数", self.width),
            ("田间编号起点", self.field_start),
            ("编号方式", self.mode),
            ("机播起点", self.machine_start),
            ("投种口", self.ports),
            ("材料模式", self.material_mode),
            ("材料名称列", self.name),
            ("田间编号列", self.number),
        ]:
            form.addRow(label, widget)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        for title, callback in [
            ("导入材料", self.import_material),
            ("生成预览", self.generate),
            ("导出九工作表", self.export),
        ]:
            b = QPushButton(title)
            b.clicked.connect(callback)
            actions.addWidget(b)
        self.status = QLabel("四角起点、编号与虚拟列规则沿用原模块。修改参数后导出会重新计算。")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableWidget()
        layout.addWidget(self.table)

    def import_material(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入材料", "", "材料 (*.xlsx *.csv)")
        if not path:
            return
        try:
            cols, rows, source = read_source(path)
            self.rows = rows
            self.source = source
            self.result = None
            self.table.setRowCount(0)
            self.name.clear()
            self.name.addItems(cols)
            self.number.clear()
            self.number.addItems(cols)
            if "材料名称" in cols:
                self.name.setCurrentText("材料名称")
            if "田间编号" in cols:
                self.number.setCurrentText("田间编号")
            self.material_mode.setCurrentIndex(1)
            self.status.setText(f"读取 {len(rows)} 条材料，标识字段按文本保留。")
        except Exception as exc:
            self.rows = None
            self.source = None
            self.name.clear()
            self.number.clear()
            self.result = None
            self.table.setRowCount(0)
            self.status.setText("导入失败，请检查原文件后重新导入。")
            self.material_mode.setCurrentIndex(1)
            QMessageBox.warning(self, "导入失败", str(exc))

    def generate(self):
        try:
            import pandas as pd

            from ..plan import generate_plan

            mode = self.material_mode.currentIndex()
            if mode and self.rows is None:
                raise ValueError("选择了材料导入，请先成功读取文件，或明确选择不导入材料。")
            df = pd.DataFrame([r["fields"] for r in self.rows]) if mode else None
            if mode and any(not str(v).strip() for v in df[self.name.currentText()]):
                raise ValueError("材料名称存在空值，请检查原始记录。")
            if self.length.value() * self.width.value() > 100000:
                raise ValueError("此交互模式最多 10 万个位置，请分区处理。")
            self.result = generate_plan(
                length=self.length.value(),
                width=self.width.value(),
                field_start=self.field_start.currentText(),
                field_traversal_mode="serpentine" if self.mode.currentIndex() == 0 else "row_restart",
                machine_start=self.machine_start.currentText(),
                port_count=int(self.ports.currentText()),
                material_df=df,
                material_mode=("sequential" if mode == 1 else "by_field_id") if mode else None,
                material_name_col=self.name.currentText(),
                field_id_col=self.number.currentText(),
            )
            records = self.result.layout_df.iloc[:1000]
            self.table.setRowCount(len(records))
            self.table.setColumnCount(len(records.columns))
            self.table.setHorizontalHeaderLabels(list(records.columns))
            for i, record in enumerate(records.itertuples(index=False)):
                for j, v in enumerate(record):
                    self.table.setItem(i, j, QTableWidgetItem("" if pd.isna(v) else str(v)))
            self.status.setText(
                f"容量 {len(self.result.layout_df)}；未安排 {len(self.result.unassigned_df)}；"
                + "；".join(i.message for i in self.result.issues)
            )
            return True
        except Exception as exc:
            self.result = None
            self.table.setRowCount(0)
            self.status.setText("未能生成预览，请检查参数或材料。")
            QMessageBox.warning(self, "无法生成", str(exc))
            return False

    def export(self):
        if not self.generate():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出旧模式工作簿", "矩形_机播方案.xlsx", "Excel (*.xlsx)"
        )
        if path:
            try:
                from ..excel_io import save_workbook

                source = self.source["path"] if self.source else None
                output = save_workbook(self.result, path, material_source=source)
                self.status.setText("已导出：" + str(output))
            except Exception as exc:
                QMessageBox.warning(self, "导出失败", str(exc))
