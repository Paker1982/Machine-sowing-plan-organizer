"""Review and apply an isolated background layout comparison."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from shapely import from_wkt

from .layout_options import (
    TRANSFER_BASIS,
    LayoutComparison,
    LayoutOption,
    apply_comparison,
    compare_layouts,
)
from .models import Project


def _label(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    return label


def _position(option: LayoutOption) -> str:
    p = option.region.parameters
    return f"方向 {p.angle:.9g}°，纵移 {p.offset_x:.9g} m，横移 {p.offset_y:.9g} m"


def _polygon(path: QPainterPath, shape) -> None:
    for ring in [shape.exterior, *shape.interiors]:
        points = iter(ring.coords)
        path.moveTo(*next(points))
        for point in points:
            path.lineTo(*point)
        path.closeSubpath()


class LayoutPreview(QWidget):
    """Draw the actual candidate polygons, clipped to the selected region."""

    def __init__(self, project: Project, comparison: LayoutComparison):
        super().__init__()
        self.setMinimumSize(238, 150)
        self.boundary = QPainterPath()
        self.exclusions = QPainterPath()
        self.exclusions.setFillRule(Qt.WindingFill)
        self.reserved_ids = comparison.reserved_ids
        _polygon(self.boundary, from_wkt(comparison.options[0].region.boundary))
        for exclusion in project.exclusions:
            _polygon(self.exclusions, from_wkt(exclusion["geometry"]))

    def set_option(self, option: LayoutOption):
        self.available = QPainterPath()
        self.assigned = QPainterPath()
        self.reserved = QPainterPath()
        self.lines = QPainterPath()
        self.spacing = option.region.parameters.row_spacing
        for plot in option.region.plots:
            target = self.assigned if plot.material else self.available
            _polygon(self.reserved if plot.uid in self.reserved_ids else target, from_wkt(plot.geometry))
            for start, end in plot.row_lines:
                self.lines.moveTo(*start)
                self.lines.lineTo(*end)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor("#f1f6f3"))
            painter.setRenderHint(QPainter.Antialiasing)
            bounds = self.boundary.boundingRect()
            scale = min((self.width() - 28) / bounds.width(), (self.height() - 28) / bounds.height())
            transform = QTransform().translate(self.width() / 2, self.height() / 2)
            transform.scale(scale, -scale)
            transform.translate(-bounds.center().x(), -bounds.center().y())
            painter.setWorldTransform(transform)
            painter.setClipPath(self.boundary)
            painter.fillPath(self.boundary, QColor("#ffffff"))
            painter.fillPath(self.exclusions, QColor("#edb6aa"))
            for path, fill in [
                (self.available, "#b9dec9"),
                (self.assigned, "#98c5ec"),
                (self.reserved, "#f6d895"),
            ]:
                painter.fillPath(path, QColor(fill))
                painter.strokePath(path, QPen(QColor("#326952"), 0))
            if scale * self.spacing >= 4:
                painter.strokePath(self.lines, QPen(QColor("#65326952"), 0))
            painter.setClipping(False)
            painter.strokePath(self.boundary, QPen(QColor("#133e34"), 0))
        finally:
            painter.end()


class LayoutComparisonDialog(QDialog):
    def __init__(self, project: Project, comparison: LayoutComparison, parent=None):
        super().__init__(parent)
        self.comparison = comparison
        self.setWindowTitle("比较排布方案")
        self.resize(1060, 640)
        root = QVBoxLayout(self)
        first = comparison.options[0]
        region = first.region
        title = _label(
            f"{region.name} 分区  ·  {len(comparison.options)} 组可选方案  ·  "
            f"每小区 {region.parameters.rows_per_plot} 行，机具 {region.port_count} 口"
        )
        title.setStyleSheet("font-size:17px;font-weight:bold;padding:4px 0;")
        root.addWidget(title)
        limited = "分区较大，已减少试算组数。" if comparison.tested < comparison.requested else ""
        root.addWidget(
            _label(
                f"按当前参数试算 {comparison.tested} 组，略去放不下完整小区的方案。{limited}"
                "依次优先选小区多、空口少、预计转场少、移出材料少的方案。点击表格查看分区预览。"
            )
        )
        body = QHBoxLayout()
        root.addLayout(body, 1)
        headers = ["角度 °", "纵移 m", "横移 m", "小区", "种植行", "作业块", "空口", "预计转场", "移出材料"]
        self.table = QTableWidget(len(comparison.options), len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setMinimumWidth(460)
        body.addWidget(self.table, 2)
        for row, option in enumerate(comparison.options):
            p = option.region.parameters
            values = [
                f"{p.angle:.9g}" + (" 基准" if option.baseline else ""),
                f"{p.offset_x:.9g}",
                f"{p.offset_y:.9g}",
                option.plots,
                option.rows,
                option.blocks,
                option.empty_ports,
                option.transfers,
                option.moved_materials,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(Qt.AlignCenter)
                item.setToolTip(_position(option))
                self.table.setItem(row, column, item)
        self.table.horizontalHeader().setMinimumSectionSize(65)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        panel = QVBoxLayout()
        body.addLayout(panel, 1)
        self.heading = _label("")
        self.heading.setStyleSheet("font-weight:bold;")
        panel.addWidget(self.heading)
        self.preview = LayoutPreview(project, comparison)
        panel.addWidget(self.preview, 1)
        legend = "绿色为未分配小区，蓝色为保留材料的小区，红色为预留区。"
        if comparison.reserved_ids:
            legend += "黄色为缺种预留。"
        panel.addWidget(_label(legend + "图上 +X 向右，+Y 向上。"))
        self.detail = _label("")
        self.detail.setMinimumHeight(76)
        panel.addWidget(self.detail)
        root.addWidget(
            _label(
                "在当前角度、±5°、±15° 和垂直方向试算，纵横偏移分别尝试原值与半个节距的调整。"
                "空口按装种顺序中的空口记录计数，不含缺种行。"
            )
        )
        root.addWidget(_label(TRANSFER_BASIS + "候选方案仅供比较，请现场核对转场与地头条件。"))
        buttons = QHBoxLayout()
        root.addLayout(buttons)
        buttons.addStretch()
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        self.apply_button = QPushButton("应用所选方案")
        self.apply_button.clicked.connect(self._confirm)
        self.apply_button.setStyleSheet("background:#206850;color:white;border-radius:5px;padding:7px 16px;")
        buttons.addWidget(self.apply_button)
        self.table.currentCellChanged.connect(self._update_selection)
        self.table.setCurrentCell(0, 0)
        self.table.selectRow(0)

    @property
    def selected_option(self) -> LayoutOption:
        return self.comparison.options[self.table.currentRow()]

    def _update_selection(self, row, column, previous_row, previous_column):
        self.apply_button.setEnabled(row >= 0)
        if row < 0 or row == previous_row:
            return
        option = self.selected_option
        changes = option.changes
        self.heading.setText(f"方案 {row + 1}  ·  {_position(option)}")
        self.preview.set_option(option)
        details = (
            f"保留 {changes['retained']} 个原小区，新增 {changes['added']} 个，移除 {changes['removed']} 个。\n"
            f"原材料保留 {option.kept_materials} 条，转入未安排 {option.moved_materials} 条。"
        )
        if self.comparison.reserved_ids:
            details += f"\n另有 {option.removed_reservations} 处缺种预留失去原位置。"
        warning = option.moved_materials or option.removed_reservations
        self.detail.setStyleSheet(
            "background:#fff1d9;color:#814309;padding:8px;border-radius:5px;" if warning else ""
        )
        self.detail.setText(details)

    def _confirm(self):
        option = self.selected_option
        text = (
            f"分区 {option.region.name}，{_position(option)}。\n"
            f"共 {option.plots} 个完整小区，{option.rows} 条种植行，{option.blocks} 个作业块，"
            f"{option.empty_ports} 个空口，预计转场 {option.transfers} 次。\n"
            f"{self.detail.text()}\n"
        )
        if option.moved_materials:
            numbers = [str(item["removed_plot_number"]) for item in option.changes["unassigned"][:8]]
            text += (
                "移出材料的原小区编号为 "
                + "、".join(numbers)
                + (" 等。" if option.moved_materials > 8 else "。")
                + "\n"
            )
        if self.comparison.has_trial:
            text += "重排可能移除设计位置或缺种预留。请重新核对试验设计，再定稿。\n"
        text += "将一并应用当前参数。请核对作业块起点，其他分区保持原样。确认应用？"
        if (
            QMessageBox.question(
                self, "确认应用排布方案", text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            == QMessageBox.Yes
        ):
            self.accept()


def open_layout_comparison(window) -> None:
    """Only a confirmed result changes the project or the pending form."""
    if window.thread:
        window.error("已有任务正在执行。")
        return
    if window.editable_region() is None:
        return
    try:
        form = window.region_from_form()
    except ValueError as exc:
        window.error(exc)
        return
    before = window.project.clone()
    pending = window.pending
    snapshot = replace(before, regions=[form if r.uid == form.uid else r for r in before.regions])

    def unchanged():
        if (
            window.project != before
            or window.selected_uid != form.uid
            or window.pending != pending
            or window.region_from_form() != form
        ):
            window.error("比较期间工程或参数已改变，请重新比较。")
            return False
        return True

    def done(comparison):
        if not unchanged():
            return
        dialog = LayoutComparisonDialog(snapshot, comparison, window)
        try:
            if dialog.exec() != QDialog.Accepted or not unchanged():
                return
            updated = before.clone()
            apply_comparison(updated, comparison, dialog.selected_option)
            window.checkpoint()
            window.project = updated
            window.pending = False
            window.refresh()
        finally:
            dialog.deleteLater()

    window.run_task(
        "正在比较当前分区的方向、偏移与装种顺序…",
        lambda stop: compare_layouts(snapshot, form.uid, stop),
        done,
    )
