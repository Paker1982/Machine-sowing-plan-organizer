"""First-run choices and an editable example that has no external files."""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from shapely.geometry import box

from .geometry import MAX_CANDIDATES, apply_layout, generate_layout
from .models import LayoutParameters, Project, Region
from .tool_icons import tool_icon


def label(text, style=""):
    result = QLabel(text)
    result.setTextFormat(Qt.PlainText)
    if style:
        result.setStyleSheet(style)
    return result


class FieldMark(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(36, 36)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#106b58"))
            p.drawRoundedRect(self.rect(), 9, 9)
            p.setBrush(QColor("#f7cd75"))
            p.drawEllipse(QPointF(22, 11), 4, 4)
            p.setPen(QPen(QColor("#edf9e8"), 2, Qt.SolidLine, Qt.RoundCap))
            for a, b in [
                ((7, 14), (28, 22)),
                ((7, 19), (27, 27)),
                ((7, 24), (15, 27)),
                ((19, 18.5), (29, 15)),
            ]:
                p.drawLine(QPointF(*a), QPointF(*b))


class FieldLandscape(QWidget):
    """Scalable field illustration for the welcome screen."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(218)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(self.rect()), 17, 17)
            p.setClipPath(clip)
            p.fillRect(self.rect(), QColor("#e3f2ea"))
            # Keep the landscape pinned to the right as the window narrows.
            scale = min(1.0, max(0.5, (self.width() - 400) / 615))
            p.translate(self.width() - 580 * scale, 218 * (1 - scale))
            p.scale(scale, scale)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#f1bd58"))
            p.drawEllipse(QPointF(405, 69), 32, 32)
            for x, y, size in [(253, 64, 9), (487, 43, 6), (332, 47, 5)]:
                p.setBrush(QColor("#fafffc"))
                for dx, dy, r in [(0, 0, 0.75), (1, -0.35, 1), (2.1, 0, 0.7)]:
                    p.drawEllipse(QPointF(x + dx * size, y + dy * size), r * size, r * size)
            for y, color, control in [
                (146, "#bcdeca", (228, 112, 273, 72, 363, 101, 448, 126, 493, 70, 590, 79)),
                (159, "#87bfa6", (180, 147, 248, 82, 340, 120, 448, 150, 481, 82, 590, 113)),
                (185, "#609f86", (150, 169, 240, 117, 337, 136, 433, 150, 483, 105, 590, 140)),
            ]:
                wave = QPainterPath(QPointF(0, 215))
                wave.cubicTo(80, 190, 105, y + 16, 143, y)
                wave.cubicTo(*control[:6])
                wave.cubicTo(*control[6:])
                wave.lineTo(590, 245)
                wave.lineTo(0, 245)
                wave.closeSubpath()
                p.fillPath(wave, QColor(color))

            def parcel(points, base, stripe, n):
                a, b, c, d = (QPointF(*pt) for pt in points)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(base))
                p.drawPolygon(QPolygonF([a, b, c, d]))
                p.setPen(QPen(QColor(stripe), 2))
                for i in range(1, n):
                    u = i / n
                    p.drawLine(a * (1 - u) + b * u, d * (1 - u) + c * u)

            parcel([(243, 139), (343, 134), (166, 223), (-54, 223)], "#8abc78", "#a9d294", 14)
            parcel([(352, 134), (414, 137), (395, 223), (180, 223)], "#327f60", "#60a07b", 14)
            parcel([(422, 137), (507, 130), (695, 223), (411, 223)], "#edbc61", "#f8d782", 17)
            parcel([(517, 129), (597, 119), (691, 201), (683, 206)], "#29795e", "#5b9c80", 8)
            for x, y, r in [
                (210, 141, 8),
                (229, 139, 11),
                (249, 138, 7),
                (478, 128, 8),
                (494, 126, 12),
                (549, 119, 8),
            ]:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#206650"))
                p.drawEllipse(QPointF(x, y - r * 1.8), r, r * 1.9)
                p.setPen(QPen(QColor("#255d4c"), 2))
                p.drawLine(x, y - 6, x, y + 3)
            # A surveyed plot with four control points.
            nodes = [QPointF(352, 144), QPointF(403, 146), QPointF(389, 197), QPointF(252, 197)]
            p.setBrush(QColor(245, 255, 241, 30))
            p.setPen(QPen(QColor("#ffffff"), 1.5, Qt.DashLine))
            p.drawPolygon(QPolygonF(nodes))
            p.setBrush(QColor("#106b58"))
            p.setPen(QPen(QColor("white"), 1.8))
            for pt in nodes:
                p.drawEllipse(pt, 3.5, 3.5)


def example_project():
    """A small synthetic two-region exercise, always created afresh."""
    result = Project(name="双点试验示例", boundary=box(0, 0, 20, 10).wkt)
    for name, y in (("鹤壁", 0), ("济南", 5)):
        r = Region(
            name,
            box(0, y, 20, y + 5).wkt,
            parameters=LayoutParameters(5, 0.5, 2),
            port_count=4,
            machine_spacing=0.5,
        )
        result.regions.append(r)
        apply_layout(result, *generate_layout(result, r.uid))
    return result


class QuickFieldDialog(QDialog):
    """Collect a rectangle and its first region together, with an exact count."""

    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("新建矩形田块")
        self.setMinimumWidth(416)
        body = QVBoxLayout(self)
        body.setContentsMargins(24, 22, 24, 22)
        body.setSpacing(14)
        title = label("整块田用同一套参数")
        title.setProperty("role", "heading")
        body.addWidget(title)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setSpacing(10)
        body.addLayout(form)
        self.name = QLineEdit("" if window.project.name == "未命名项目" else window.project.name)
        self.name.setPlaceholderText("年份、试验点或田块名称")
        form.addRow("项目名称", self.name)
        self.values = {}
        for key, caption, default, limit in [
            ("length", "田块长度（米）", 20, 100000),
            ("width", "田块宽度（米）", 10, 100000),
            ("row_length", "行长（米）", 5, 100000),
            ("row_spacing", "行距（米）", 0.5, 1000),
            ("rows", "每小区行数", 2, 100),
        ]:
            if key == "rows":
                field = QSpinBox()
                field.setRange(1, limit)
            else:
                field = QDoubleSpinBox()
                field.setDecimals(3)
                field.setRange(0.001, limit)
                field.setSingleStep(0.1)
            field.setValue(default)
            field.valueChanged.connect(self.update_estimate)
            field.setAccessibleName(caption)
            form.addRow(caption, field)
            self.values[key] = field
        self.estimate = label("")
        self.estimate.setStyleSheet(
            "background:#e3f2ea;color:#0a5846;border-radius:7px;padding:12px;font-weight:600"
        )
        body.addWidget(self.estimate)
        note = label(
            "按 0°、无走道和退让预估，机具行距先取种植行距。\n创建后可先修改参数，再排列或比较方案。"
        )
        note.setProperty("role", "hint")
        body.addWidget(note)
        buttons = QHBoxLayout()
        body.addLayout(buttons)
        buttons.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.create = QPushButton("创建田块与分区")
        self.create.setProperty("role", "primary")
        self.create.setDefault(True)
        self.create.clicked.connect(self.accept)
        buttons.addWidget(self.create)
        self.update_estimate()

    def update_estimate(self):
        # Spin boxes store three decimals; calculating in mm avoids division at 0.1 m boundaries.
        x, y, l, s, r = [f.value() for f in self.values.values()]
        count = (round(x * 1000) // round(l * 1000)) * (round(y * 1000) // (round(s * 1000) * r))
        if (ceil(x / l) + 1) * (ceil(y / (s * r)) + 1) > MAX_CANDIDATES:
            self.estimate.setText("候选位置超过 100 万，请减小田块或增大小区。")
            self.create.setEnabled(False)
            return
        self.estimate.setText(
            f"预计 {count:,} 个小区   ·   {count * r:,} 条种植行"
            if count
            else "尺寸放不下完整小区，请调整行长或行距"
        )
        self.create.setEnabled(count > 0)

    def make_region(self):
        x, y, l, s, r = [f.value() for f in self.values.values()]
        return Region("A", box(0, 0, x, y).wkt, parameters=LayoutParameters(l, s, r), machine_spacing=s)


class StartPanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self.setObjectName("stage")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(32, 12, 32, 12)
        center = QWidget()
        center.setMaximumWidth(1010)
        outer.addWidget(center)
        layout = QVBoxLayout(center)
        layout.setSpacing(17)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch()
        hero = FieldLandscape()
        # Only the artwork is drawn. All choices and text are native widgets.
        intro = QVBoxLayout(hero)
        intro.setContentsMargins(36, 32, 20, 32)
        intro.setSpacing(9)
        intro.addStretch()
        intro.addWidget(label("从一块田开始", "font-size:31px;font-weight:700;color:#113f32"))
        intro.addWidget(label("规划小区、分配材料，生成逐口装种表。", "font-size:14px;color:#345f51"))
        intro.addSpacing(8)
        intro.addWidget(
            label(
                "田块与坐标    →    分区参数    →    材料    →    检查与导出",
                "color:#276953;font-weight:600",
            )
        )
        intro.addStretch()
        layout.addWidget(hero)
        layout.addSpacing(3)
        layout.addWidget(label("选择开始方式", "font-size:18px;font-weight:600"))
        row = QHBoxLayout()
        row.setSpacing(14)
        layout.addLayout(row)
        for key, title, desc, cta, fn in [
            ("rectangle", "矩形田块", "知道田块长宽，直接填写尺寸和行距。", "快速建田", self.quick_field),
            (
                "image",
                "从底图规划",
                "导入 GeoTIFF 或普通图片，标定后画田界。",
                "载入底图",
                window.load_image,
            ),
            (
                "region",
                "继续上次工作",
                "打开本地工程，接着编辑布局和材料。",
                "打开工程",
                window.open_project,
            ),
        ]:
            frame = QFrame()
            frame.setProperty("role", "panel")
            col = QVBoxLayout(frame)
            col.setSpacing(10)
            col.setContentsMargins(18, 18, 18, 18)
            name = QHBoxLayout()
            icon = QLabel()
            icon.setPixmap(tool_icon(key, 24).pixmap(24, 24))
            name.addWidget(icon)
            name.addWidget(label(title, "font-weight:600;font-size:16px"))
            name.addStretch()
            col.addLayout(name)
            text = label(desc, "font-size:13px;color:#506e64")
            text.setWordWrap(True)
            text.setMinimumHeight(40)
            col.addWidget(text)
            col.addStretch()
            button = QPushButton(cta)
            button.setMinimumHeight(34)
            button.clicked.connect(fn)
            button.setProperty("role", "primary" if key == "rectangle" else "accent")
            col.addWidget(button)
            row.addWidget(frame, 1)
        more = QHBoxLayout()
        layout.addLayout(more)
        self.example_button = QPushButton("体验双点示例  →")
        self.example_button.setProperty("role", "quiet")
        self.example_button.clicked.connect(self.show_example)
        more.addWidget(self.example_button)
        more.addWidget(label("2 个分区，40 个小区，无需准备文件", "color:#577368"))
        more.addStretch()
        for text, fn in [
            ("手动画田界", lambda: window.draw("field")),
            ("原矩形机播模块", window.open_legacy),
        ]:
            btn = QPushButton(text)
            btn.setProperty("role", "quiet")
            btn.clicked.connect(fn)
            more.addWidget(btn)
        layout.addStretch()

    def quick_field(self):
        w = self.host
        dialog = QuickFieldDialog(w)
        try:
            if (
                dialog.exec() != QDialog.Accepted
                or w.thread
                or w.project.boundary
                or w.project.image
                or w.project.regions
            ):
                return
            r = dialog.make_region()
            w.checkpoint()
            w.project.name = dialog.name.text().strip() or w.project.name
            w.project.boundary = r.boundary
            w.project.regions = [r]
            w.selected_uid = r.uid
            w.refresh(True)
        finally:
            dialog.deleteLater()

    def show_example(self):
        w = self.host
        if not w.can_discard():
            return
        w._activate_project(example_project(), None)
