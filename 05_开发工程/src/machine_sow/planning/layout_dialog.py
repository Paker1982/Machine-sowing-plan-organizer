"""Review and apply an isolated background layout comparison."""

from __future__ import annotations

import math
from dataclasses import replace

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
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

_AVAILABLE = "#a5dbc4"
_ASSIGNED = "#78b9ee"
_MISSING = "#f2bf60"
_EXCLUDED = "#e99383"
_STYLE = """
QDialog#layoutComparison { background: #f4f7f6; color: #173b34; }
QDialog#layoutComparison QLabel { background: transparent; color: #173b34; border: none; font-size: 13px; }
QDialog#layoutComparison QLabel[role="heading"] { font-size: 16px; font-weight: bold; }
QDialog#layoutComparison QLabel[role="hint"] { color: #526c65; font-size: 12px; }
QDialog#layoutComparison QFrame[panel="true"] {
    background: white; border: 1px solid #d6e2dd; border-radius: 9px;
}
QDialog#layoutComparison QTableWidget {
    background: white; alternate-background-color: #f8fbfa; color: #173b34; font-size: 13px;
    border: 1px solid #d6e2dd; border-radius: 7px; gridline-color: #e7eeeb;
    selection-background-color: #d9efe6; selection-color: #104d40; outline: none;
}
QDialog#layoutComparison QTableWidget::item:selected { background: #d9efe6; color: #104d40; }
QDialog#layoutComparison QHeaderView::section {
    background: #eaf2ef; color: #365c51; padding: 4px 2px; border: none;
    border-bottom: 1px solid #d6e2dd; font-size: 12px; font-weight: bold;
}
QDialog#layoutComparison QPushButton {
    border: 1px solid #c9d9d2; border-radius: 6px; background: white; color: #173b34;
    padding: 0px 12px; min-height: 30px; font-size: 13px;
}
QDialog#layoutComparison QPushButton:hover { background: #e5f3ed; border-color: #7fb7a6; }
QDialog#layoutComparison QPushButton[role="accent"] { background: #e5f3ed; color: #106b58; }
QDialog#layoutComparison QPushButton[role="accent"]:hover { background: #d4eade; }
QDialog#layoutComparison QPushButton[role="primary"] {
    font-weight: bold; background: #106b58; color: white; border-color: #106b58;
    min-height: 36px; min-width: 118px;
}
QDialog#layoutComparison QPushButton[role="primary"]:hover { background: #0a5646; }
QDialog#layoutComparison QPushButton:disabled { color: #73887f; background: #edf2f0; border-color: #d6e2dd; }
QDialog#layoutComparison QPushButton:focus { border: 2px solid #65b59e; }
"""


def _label(text: str, role: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    label.setProperty("role", role)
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
        self.setMinimumSize(238, 116)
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
            painter.fillRect(self.rect(), QColor("#f4f7f6"))
            painter.setRenderHint(QPainter.Antialiasing)
            bounds = self.boundary.boundingRect()
            scale = min((self.width() - 30) / bounds.width(), (self.height() - 49) / bounds.height())
            transform = QTransform().translate(self.width() / 2, (self.height() - 21) / 2)
            transform.scale(scale, -scale)
            transform.translate(-bounds.center().x(), -bounds.center().y())
            painter.setWorldTransform(transform)
            painter.setClipPath(self.boundary)
            painter.fillPath(self.boundary, QColor("#ffffff"))
            painter.fillPath(self.exclusions, QColor(_EXCLUDED))
            for path, fill in [
                (self.available, _AVAILABLE),
                (self.assigned, _ASSIGNED),
                (self.reserved, _MISSING),
            ]:
                painter.fillPath(path, QColor(fill))
                painter.strokePath(path, QPen(QColor("#326952"), 0))
            if scale * self.spacing >= 4:
                painter.strokePath(self.lines, QPen(QColor("#65326952"), 0))
            painter.setClipping(False)
            outline = QPen(QColor("#173b34"), 1.5)
            outline.setCosmetic(True)
            painter.strokePath(self.boundary, outline)
            painter.resetTransform()
            self._scale_bar(painter, scale)
        finally:
            painter.end()

    def _scale_bar(self, painter, scale):
        # Choose a round length that fits the map at its current screen size.
        limit = self.width() * 0.23 / scale
        unit = 10 ** math.floor(math.log10(limit))
        length = next((n * unit for n in (5, 2) if n * unit <= limit), unit)
        font = painter.font()
        font.setPixelSize(11)
        painter.setFont(font)
        painter.setPen(QColor("#47675e"))
        painter.drawText(10, self.height() - 9, "+X 向右    +Y 向上")
        label = f"{length:g} m"
        y = self.height() - 12
        right = self.width() - painter.fontMetrics().horizontalAdvance(label) - 19
        left = right - length * scale
        painter.drawText(right + 7, y + 3, label)
        painter.setPen(QPen(QColor("#365d51"), 1.5))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        for x in (left, right):
            painter.drawLine(QPointF(x, y - 4), QPointF(x, y + 1))


class LayoutComparisonDialog(QDialog):
    def __init__(self, project: Project, comparison: LayoutComparison, parent=None):
        super().__init__(parent)
        self.comparison = comparison
        self.baseline_row = next((i for i, option in enumerate(comparison.options) if option.baseline), -1)
        self._return_row = None
        self.setWindowTitle("比较排布方案")
        self.setObjectName("layoutComparison")
        self.setStyleSheet(_STYLE)
        area = self.screen().availableGeometry()
        self.resize(min(1160, area.width() - 32), min(690, area.height() - 58))
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(11)
        region = comparison.options[0].region
        header = QHBoxLayout()
        root.addLayout(header)
        title = _label(f"{region.name} 分区  ·  比较排布方案", "heading")
        title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        title.setToolTip(region.name)
        header.addWidget(title, 1)
        summary = f"{region.parameters.rows_per_plot} 行区    /    {region.port_count} 口机具    /    试算 {comparison.tested} 组，可选 {len(comparison.options)} 组"
        if comparison.tested < comparison.requested:
            summary += "（已减少试算）"
        summary_label = _label(summary, "hint")
        summary_label.setWordWrap(False)
        header.addWidget(summary_label)
        self.baseline_button = QPushButton("查看基准")
        self.baseline_button.setProperty("role", "accent")
        self.baseline_button.clicked.connect(self._switch_baseline)
        header.addWidget(self.baseline_button)
        self.info_button = QPushButton("试算说明")
        self.info_button.clicked.connect(self._explain)
        header.addWidget(self.info_button)

        self.metrics = {}
        strip = QFrame()
        strip.setProperty("panel", True)
        metrics = QHBoxLayout(strip)
        metrics.setContentsMargins(14, 9, 14, 9)
        metrics.setSpacing(13)
        for key, label in [
            ("plots", "完整小区"),
            ("empty_ports", "空口"),
            ("transfers", "预计转场"),
            ("moved_materials", "移出材料"),
        ]:
            if self.metrics:
                separator = QFrame()
                separator.setFixedWidth(1)
                separator.setStyleSheet("background:#d6e2dd;")
                metrics.addWidget(separator)
            column = QVBoxLayout()
            column.setSpacing(2)
            column.addWidget(_label(label, "hint"))
            line = QHBoxLayout()
            line.setSpacing(8)
            value = _label("")
            value.setWordWrap(False)
            delta = _label("", "hint")
            line.addWidget(value)
            line.addWidget(delta, 1)
            column.addLayout(line)
            self.metrics[key] = (value, delta)
            metrics.addLayout(column, 1)
        root.addWidget(strip)

        body = QHBoxLayout()
        body.setSpacing(12)
        root.addLayout(body, 1)
        self.table = self._build_table()
        body.addWidget(self.table, 5)
        card = QFrame()
        card.setProperty("panel", True)
        panel = QVBoxLayout(card)
        panel.setContentsMargins(13, 12, 13, 12)
        panel.setSpacing(9)
        body.addWidget(card, 3)
        self.heading = _label("", "heading")
        self.heading.setWordWrap(False)
        panel.addWidget(self.heading)
        self.position = _label("", "hint")
        panel.addWidget(self.position)
        self.preview = LayoutPreview(project, comparison)
        panel.addWidget(self.preview, 1)
        legend = QHBoxLayout()
        legend.setSpacing(5)
        entries = [(_AVAILABLE, "未分配"), (_ASSIGNED, "保留材料")]
        if comparison.reserved_ids:
            entries.append((_MISSING, "缺种预留"))
        if project.exclusions:
            entries.append((_EXCLUDED, "预留区"))
        for color, name in entries:
            dot = QFrame()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet(f"background:{color};border-radius:2px;")
            legend.addWidget(dot)
            caption = _label(name, "hint")
            caption.setWordWrap(False)
            legend.addWidget(caption)
            legend.addSpacing(5)
        legend.addStretch()
        panel.addLayout(legend)
        self.detail = _label("")
        panel.addWidget(self.detail)
        buttons = QHBoxLayout()
        root.addLayout(buttons)
        buttons.addWidget(
            _label(
                "按小区多、空口少、转场少、移出材料少排序。预计转场按作业块数减一计，需现场核对。", "hint"
            ),
            1,
        )
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        self.apply_button = QPushButton("应用所选方案")
        self.apply_button.setProperty("role", "primary")
        self.apply_button.clicked.connect(self._confirm)
        buttons.addWidget(self.apply_button)
        for button in [self.baseline_button, self.info_button, self.cancel_button, self.apply_button]:
            button.setAutoDefault(False)
        self.table.currentCellChanged.connect(self._update_selection)
        self.table.setCurrentCell(0, 0)
        self.table.selectRow(0)
        self.table.setFocus()

    def _build_table(self):
        headers = ["角度 °", "纵移 m", "横移 m", "小区", "种植行", "作业块", "空口", "预计转场", "移出材料"]
        table = QTableWidget(len(self.comparison.options), len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.verticalHeader().setDefaultSectionSize(29)
        table.verticalHeader().setMinimumWidth(28)
        table.setMinimumWidth(300)
        table.setHorizontalScrollMode(QTableWidget.ScrollPerPixel)
        for row, option in enumerate(self.comparison.options):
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
                if (
                    column == 3
                    or (option.baseline and column == 0)
                    or (column == 8 and option.moved_materials)
                ):
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                    item.setForeground(QColor("#94480b" if column == 8 else "#106b58"))
                table.setItem(row, column, item)
        table.horizontalHeader().setMinimumSectionSize(57)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        return table

    @property
    def selected_option(self) -> LayoutOption:
        return self.comparison.options[self.table.currentRow()]

    def _switch_baseline(self):
        target = self._return_row if self.selected_option.baseline else self.baseline_row
        if target is not None and target >= 0:
            self.table.selectRow(target)
            self.table.scrollToItem(self.table.item(target, 0))
            self.table.setFocus()

    def _explain(self):
        QMessageBox.information(
            self,
            "试算说明",
            "基准采用当前参数，包括尚未应用的编辑。按当前角度、±5°、±15° 和垂直方向试算，"
            "纵横偏移分别尝试原值和半个节距的调整。最多试算 24 组，大分区会减少试算。"
            "放不下完整小区的方案不列出。\n\n"
            "空口按装种顺序中的空口记录计数，缺种行另计。移出材料将转到未安排清单。\n\n"
            + TRANSFER_BASIS
            + "请现场核对转场和地头条件。",
        )

    def _update_metrics(self, option):
        baseline = self.comparison.options[self.baseline_row] if self.baseline_row >= 0 else None
        for key, (value, delta) in self.metrics.items():
            count = getattr(option, key)
            value.setText(str(count))
            color = "#94480b" if key == "moved_materials" and count else "#173b34"
            value.setStyleSheet(f"font-size:23px;font-weight:bold;color:{color};")
            tone = "#60776e"
            if baseline is None:
                text = "无可用基准"
            elif option.baseline:
                text = "当前基准"
            else:
                difference = count - getattr(baseline, key)
                text = f"较基准 {difference:+d}" if difference else "与基准相同"
                if difference:
                    better = difference > 0 if key == "plots" else difference < 0
                    tone = "#106b58" if better else "#94480b"
            delta.setText(text)
            delta.setStyleSheet(f"font-size:12px;color:{tone};")

    def _update_selection(self, row, column, previous_row, previous_column):
        self.apply_button.setEnabled(row >= 0)
        if row < 0 or row == previous_row:
            return
        option = self.selected_option
        if not option.baseline:
            self._return_row = row
        if self.baseline_row < 0:
            action = "基准放不下小区"
        elif option.baseline:
            action = f"返回方案 {self._return_row + 1}" if self._return_row is not None else "当前为基准"
        else:
            action = "查看基准"
        self.baseline_button.setText(action)
        self.baseline_button.setEnabled(self.baseline_row >= 0 and self._return_row is not None)
        self._update_metrics(option)
        changes = option.changes
        self.heading.setText(f"方案 {row + 1}  ·  分区预览" + ("  /  基准" if option.baseline else ""))
        self.position.setText(_position(option))
        self.preview.set_option(option)
        details = (
            f"原小区保留 {changes['retained']} 个，新增 {changes['added']} 个，移除 {changes['removed']} 个。\n"
            f"材料保留 {option.kept_materials} 条，转入未安排 {option.moved_materials} 条。"
        )
        if self.comparison.reserved_ids:
            details += f"\n{option.removed_reservations} 处缺种预留失去原位置。"
        warning = option.moved_materials or option.removed_reservations
        colors = "background:#fff1d9;color:#814309;" if warning else "background:#e5f3ed;color:#195346;"
        self.detail.setStyleSheet(colors + "padding:9px;border-radius:6px;")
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
