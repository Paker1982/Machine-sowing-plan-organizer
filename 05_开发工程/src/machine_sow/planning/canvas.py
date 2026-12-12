from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QTransform,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QLabel,
    QWidget,
)
from shapely import from_wkt

from .geometry import block_label
from .platform_ui import ui_font

COLORS = ["#237f91", "#bd7334", "#6c62aa", "#518148", "#b64b6a", "#526dab"]

POLYGON_MODES = ("field", "region", "禁种区", "道路", "地头")
PAIR_MODES = ("measure", "scale", "direction")
MODE_LABELS = {
    "pan": "平移/选择",
    "field": "画田界",
    "region": "画分区",
    "禁种区": "画禁种区",
    "道路": "画道路",
    "地头": "画地头",
    "measure": "测距",
    "scale": "两点尺度标定",
    "direction": "图上两点设置方向",
    "nodes": "编辑节点",
}


def mode_hint(mode):
    """One-line instructions for the current map mode, shown on the map and in the status bar."""
    if mode in POLYGON_MODES:
        return "左键加点 · 右键或 Enter 完成 · 退格退一点 · Esc 取消"
    if mode == "nodes":
        return "拖动橙色节点调整形状 · 右键或 Enter 应用 · Esc 取消"
    if mode in PAIR_MODES:
        return "在图上依次点击两点 · Esc 取消"
    return "拖动平移 · 滚轮缩放 · 点击小区查看"


def pen(color, width=1.5):
    p = QPen(QColor(color))
    p.setWidthF(width)
    p.setCosmetic(True)
    return p


class _PlotLabel(QGraphicsSimpleTextItem):
    """A fixed-pixel label anchored at the plot centre, even with a flipped Y axis."""

    def __init__(self, text, center, font, metrics, needs_backing):
        super().__init__()
        self._full_text = text
        self._metrics = metrics
        self._backing = needs_backing
        self._limit = 0
        self._abbreviate = False
        self.display_text = ""
        self.setFont(font)
        self.setBrush(QColor("#102e2b"))
        self.setFlag(QGraphicsItem.ItemIgnoresTransformations)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setPos(center)
        self.setZValue(4)
        self.hide()

    def text(self):
        return self._full_text

    def setText(self, text, *, abbreviate=False):
        self._full_text = text
        self._abbreviate = abbreviate
        self._render_text()

    def fit(self, limit, abbreviate, font, metrics):
        if self._metrics is not metrics:
            self.setFont(font)
            self._metrics = metrics
            if self.isVisible():
                self._centre()
        self._limit = limit
        self._abbreviate = abbreviate
        self._render_text()

    def _render_text(self):
        value = ""
        if self._limit > 0:
            text = " ".join(self._full_text.splitlines())
            if self._metrics.horizontalAdvance(text) <= self._limit:
                value = text
            elif self._abbreviate:
                short = self._metrics.elidedText(text, Qt.ElideRight, self._limit)
                if short and short not in ("…", "..."):
                    value = short
        if self.display_text == value:
            return
        self.display_text = value
        if value:
            super().setText(value)
            self._centre()
        self.setVisible(bool(value))

    def _centre(self):
        center = self.boundingRect().center()
        self.setTransform(QTransform.fromTranslate(-center.x(), -center.y()))

    def paint(self, painter, option, widget=None):
        if self._backing:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 219))
            painter.drawRoundedRect(self.boundingRect(), 3, 3)
        super().paint(painter, option, widget)


def _footprint(polygon):
    # Real stored corners matter for stale plots after parameter edits. Group
    # matching dimensions to compute the fit once per region-sized grid.
    first = polygon[1] - polygon[0]
    second = polygon[2] - polygon[1]
    length = math.hypot(first.x(), first.y())
    width = math.hypot(second.x(), second.y())
    if not length or not width:
        return 0, 0, 0, 0
    return (
        round(length, 7),
        round(width, 7),
        round(abs(first.x()) / length, 8),
        round(abs(first.y()) / length, 8),
    )


def _text_limit(footprint, scale, height):
    # Both projections of the horizontal label rectangle must fit into the
    # rotated plot. An axis-aligned bounding box would allow two labels to overlap.
    length, width, cosine, sine = footprint
    if not length or not width:
        return 0
    space_x = length * scale - height * sine - 2
    space_y = width * scale - height * cosine - 2
    if min(space_x, space_y) < 0:
        return 0
    return int(min(space_x / cosine if cosine else math.inf, space_y / sine if sine else math.inf))


class _ScaleBar(QWidget):
    """Screen-space overlay. Panning must not scroll it with the scene."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._font = ui_font()
        self._font.setPixelSize(11)
        self._caption = ""
        self.length_m = self.pixels = 0
        self.hide()

    def set_scale(self, scale):
        limit = 70 / scale if scale > 0 else 0
        if not limit or not math.isfinite(limit):
            self.pixels = 0
            self.hide()
            return
        unit = 10.0 ** math.floor(math.log10(limit))
        self.length_m = next((n * unit for n in (5, 2) if n * unit <= limit), unit)
        self.pixels = self.length_m * scale
        if self.length_m >= 1000:
            self._caption = f"{self.length_m / 1000:g} km"
        elif self.length_m < 1:
            self._caption = f"{self.length_m * 100:g} cm"
        else:
            self._caption = f"{self.length_m:g} m"
        width = self.pixels + QFontMetricsF(self._font).horizontalAdvance(self._caption) + 24
        self.setFixedSize(math.ceil(width), 26)
        self.show()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 220))
            painter.setFont(self._font)
            right = 9 + self.pixels
            painter.drawRoundedRect(self.rect(), 5, 5)
            painter.setPen(QPen(QColor("#284d45"), 1.5))
            painter.drawLine(QPointF(9, 15), QPointF(right, 15))
            for x in (9, right):
                painter.drawLine(QPointF(x, 10), QPointF(x, 15))
            painter.drawText(QPointF(right + 7, 17), self._caption)
        finally:
            painter.end()


class FieldCanvas(QGraphicsView):
    polygonFinished = Signal(str, list)
    pairFinished = Signal(str, list)
    geometryEdited = Signal(str, list)
    plotSelected = Signal(str)
    positionChanged = Signal(float, float)
    viewportChanged = Signal()
    modeChanged = Signal(str)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setBackgroundBrush(QColor("#eef4f3"))
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setMouseTracking(True)
        self.setTransform(QTransform.fromScale(1, -1))
        self.mode = "pan"
        self.points = []
        self.preview = []
        self.handles = []
        self.edit_key = ""
        self.drag_node = None
        self.plot_items = {}
        self.label_items = {}
        self._groups = {}
        self._label_scale = None
        self._font = ui_font()
        self._font.setPixelSize(13)
        self._font.setWeight(QFont.DemiBold)
        self._metrics = QFontMetricsF(self._font)
        self._small_font = QFont(self._font)
        self._small_font.setPixelSize(11)
        self._small_metrics = QFontMetricsF(self._small_font)
        self._metric_map = False
        self.scale_bar = _ScaleBar(self)
        self.base_image = None
        self.tile = None
        self.scene().selectionChanged.connect(self._selection)
        self.label_mode = "编号"
        # Mode chip on the map: users must always see which tool is active.
        self.mode_chip = QLabel(self)
        self.mode_chip.setObjectName("modeChip")
        self.mode_chip.setStyleSheet(
            "#modeChip{background:rgba(22,79,68,215);color:white;padding:6px 10px;border-radius:6px;}"
        )
        self.mode_chip.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.mode_chip.move(10, 10)
        self.mode_chip.hide()

    def _sync_overlays(self):
        transform = self.transform()
        scale = min(abs(transform.m11()), abs(transform.m22()))
        if self._label_scale == scale:
            return
        self._label_scale = scale
        for footprint, labels in self._groups.items():
            font, metrics = self._font, self._metrics
            if min(footprint[:2]) * scale < self._metrics.height() + 4:
                font, metrics = self._small_font, self._small_metrics
            limit = _text_limit(footprint, scale, math.ceil(metrics.height()))
            for label in labels:
                label.fit(limit, self.label_mode != "编号", font, metrics)
        if self._metric_map:
            self.scale_bar.set_scale(scale)
        else:
            self.scale_bar.hide()

    def paintEvent(self, event):
        self._sync_overlays()
        viewport = self.viewport().geometry()
        self.scale_bar.move(viewport.left() + 9, viewport.bottom() - self.scale_bar.height() - 8)
        super().paintEvent(event)

    def scale(self, sx, sy):
        super().scale(sx, sy)
        self._sync_overlays()

    def _selection(self):
        for item in self.scene().selectedItems():
            if item.data(0):
                self.plotSelected.emit(item.data(0))
                break

    def set_mode(self, mode):
        self.cancel_drawing()
        self.mode = mode
        self.setDragMode(QGraphicsView.ScrollHandDrag if mode == "pan" else QGraphicsView.NoDrag)
        self.setCursor(Qt.ArrowCursor if mode == "pan" else Qt.CrossCursor)
        self._update_chip()
        self.modeChanged.emit(mode)

    def _update_chip(self):
        if self.mode == "pan":
            self.mode_chip.hide()
            return
        count = f"（已点 {len(self.points)} 点）" if self.mode in POLYGON_MODES + PAIR_MODES else ""
        self.mode_chip.setText(f"{MODE_LABELS.get(self.mode, self.mode)}{count}\n{mode_hint(self.mode)}")
        self.mode_chip.adjustSize()
        self.mode_chip.show()
        self.mode_chip.raise_()

    def cancel_drawing(self):
        for item in self.preview + self.handles:
            if item.scene():
                self.scene().removeItem(item)
        self.points = []
        self.preview = []
        self.handles = []
        self.edit_key = ""
        self.drag_node = None

    def edit_polygon(self, key, wkt):
        self.set_mode("nodes")
        self.edit_key = key
        self.points = [list(p) for p in from_wkt(wkt).exterior.coords[:-1]]
        self.draw_preview()

    def draw_preview(self):
        for item in self.preview + self.handles:
            if item.scene():
                self.scene().removeItem(item)
        self.preview = []
        self.handles = []
        if len(self.points) > 1:
            poly = QPolygonF([QPointF(*p) for p in self.points])
            item = self.scene().addPolygon(poly, pen("#df6133", 2), QBrush(QColor(255, 170, 70, 25)))
            item.setZValue(100)
            self.preview.append(item)
        for x, y in self.points:
            item = self.scene().addEllipse(-4, -4, 8, 8, pen("#ffffff"), QBrush(QColor("#d5522e")))
            item.setFlag(QGraphicsItem.ItemIgnoresTransformations)
            item.setPos(x, y)
            item.setZValue(101)
            self.handles.append(item)
        self._update_chip()

    def mousePressEvent(self, event):
        world = self.mapToScene(event.position().toPoint())
        if event.button() == Qt.RightButton and self.mode != "pan":
            self.finish()
            return
        if event.button() == Qt.LeftButton and self.mode == "nodes":
            if self.points:
                distances = [
                    (self.mapFromScene(QPointF(*p)) - event.position().toPoint()).manhattanLength()
                    for p in self.points
                ]
                nearest = min(range(len(distances)), key=lambda i: distances[i])
                if distances[nearest] < 16:
                    self.drag_node = nearest
            return
        if event.button() == Qt.LeftButton and self.mode != "pan":
            self.points.append([world.x(), world.y()])
            self.draw_preview()
            if self.mode in ("measure", "scale", "direction") and len(self.points) == 2:
                mode, points = self.mode, self.points.copy()
                self.set_mode("pan")
                self.pairFinished.emit(mode, points)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        if self._metric_map and self.scale_bar.pixels:
            # Reveal plots beneath the overlay while measuring or selecting.
            self.scale_bar.setVisible(
                not self.scale_bar.geometry().contains(self.viewport().mapTo(self, pos))
            )
        point = self.mapToScene(pos)
        self.positionChanged.emit(point.x(), point.y())
        if self.drag_node is not None:
            self.points[self.drag_node] = [point.x(), point.y()]
            self.draw_preview()
            return
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._metric_map and self.scale_bar.pixels:
            self.scale_bar.show()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.drag_node is not None:
            self.drag_node = None
            return
        super().mouseReleaseEvent(event)
        if self.mode == "pan":
            self.viewportChanged.emit()

    def mouseDoubleClickEvent(self, event):
        if self.mode not in ("pan", "measure", "scale", "direction", "nodes"):
            self.finish()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.set_mode("pan")
            return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.finish()
            return
        if event.key() == Qt.Key_Backspace and self.points:
            self.points.pop()
            self.draw_preview()
            return
        super().keyPressEvent(event)

    def finish(self):
        if len(self.points) < 3:
            return
        points = []
        for p in self.points:
            if not points or p != points[-1]:
                points.append(p)
        mode, key = self.mode, self.edit_key
        self.set_mode("pan")
        if mode == "nodes":
            self.geometryEdited.emit(key, points)
        else:
            self.polygonFinished.emit(mode, points)

    def wheelEvent(self, event):
        # Trackpads emit small deltas and zero-delta gesture phase events.
        # Keep a mouse-wheel notch at 1.25x without turning every small move into one.
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if not delta:
            event.ignore()
            return
        factor = 1.25 ** max(-4.0, min(4.0, delta / 120.0))
        self.scale(factor, factor)
        self.viewportChanged.emit()
        event.accept()

    def fit_all(self):
        rect = self.scene().sceneRect()
        if not rect.isEmpty():
            self.fitInView(
                rect.adjusted(
                    -rect.width() * 0.03, -rect.height() * 0.03, rect.width() * 0.03, rect.height() * 0.03
                ),
                Qt.KeepAspectRatio,
            )
            self._sync_overlays()

    def set_image(self, array, affine, tile=False):
        if not tile and self.tile is not None:
            self.scene().removeItem(self.tile)
            self.tile = None
        old = self.tile if tile else self.base_image
        if old and old.scene():
            self.scene().removeItem(old)
        h, w, _ = array.shape
        image = QImage(array.data, w, h, array.strides[0], QImage.Format_RGBA8888).copy()
        item = self.scene().addPixmap(QPixmap.fromImage(image))
        a, b, c, d, e, f = affine
        item.setTransform(QTransform(a, d, b, e, c, f))
        item.setZValue(-9 if tile else -10)
        if tile:
            self.tile = item
        else:
            self.base_image = item

    def reset_interaction(self):
        if self.mode != "pan":
            self.set_mode("pan")
        else:
            self.cancel_drawing()
        with QSignalBlocker(self.scene()):
            self.scene().clearSelection()

    def update_labels(self, project):
        if self.label_items:
            for region in project.regions:
                for plot in region.plots:
                    label = self.label_items[plot.uid]
                    label.setText(self._label(plot), abbreviate=self.label_mode != "编号")

    def _label(self, plot):
        if self.label_mode == "编号":
            return str(plot.number)
        return plot.material["name"] if plot.material else "空位"

    @staticmethod
    def _style_plot(item, region, plot, color):
        fill = QColor(color)
        fill.setAlpha(50 if region.stale else (120 if plot.material else 75))
        item.setBrush(QBrush(fill))
        material = plot.material["name"] if plot.material else "未分配"
        item.setToolTip(
            f"{region.name} / 小区 {plot.number}\n{material}\n作业块 {block_label(region, plot)}"
        )

    def update_region_appearance(self, project, region):
        index = next(i for i, item in enumerate(project.regions) if item.uid == region.uid)
        color = COLORS[index % len(COLORS)]
        for plot in region.plots:
            self._style_plot(self.plot_items[plot.uid], region, plot, color)
            label = self.label_items.get(plot.uid)
            if label is not None:
                label.setText(self._label(plot), abbreviate=self.label_mode != "编号")
                label.setToolTip(self.plot_items[plot.uid].toolTip())

    def refresh(self, project):
        self.reset_interaction()
        scene = self.scene()
        images = [item for item in (self.base_image, self.tile) if item is not None]
        with QSignalBlocker(scene):
            scene.setItemIndexMethod(QGraphicsScene.NoIndex)
            try:
                for image in images:
                    scene.removeItem(image)
                self.plot_items.clear()
                self.label_items.clear()
                self._groups.clear()
                self._label_scale = None
                self._metric_map = bool(project.scale_ready and (project.boundary or project.image))
                scene.clear()
                for image in images:
                    scene.addItem(image)
                self._draw_layout(project)
            finally:
                scene.setItemIndexMethod(QGraphicsScene.BspTreeIndex)
        self._sync_overlays()

    def _draw_layout(self, project):
        scene = self.scene()
        boundary = from_wkt(project.boundary) if project.boundary else None
        transparent = QBrush(QColor(0, 0, 0, 0))
        if boundary is not None:
            self._polygon(boundary, pen("#314e40", 3), transparent)
        for exclusion in project.exclusions:
            item = self._polygon(
                from_wkt(exclusion["geometry"]), pen("#b64040", 2), QBrush(QColor(190, 70, 70, 100))
            )
            item.setToolTip(exclusion["kind"])
        draw_labels = sum(len(r.plots) for r in project.regions) <= 3000
        for index, region in enumerate(project.regions):
            color = COLORS[index % len(COLORS)]
            self._polygon(from_wkt(region.boundary), pen(color, 2), transparent)
            row_path = QPainterPath()
            outline = QColor(color)
            outline.setAlpha(185)
            # A zero-width Qt pen is a one-pixel hairline. Width 1 would also
            # expand the hit area by half a *metre* and steal adjacent clicks.
            plot_pen = pen(outline, 0)
            for plot in region.plots:
                shape = from_wkt(plot.geometry)
                item = self._polygon(shape, plot_pen, transparent)
                item.setFlag(QGraphicsItem.ItemIsSelectable)
                item.setData(0, plot.uid)
                self.plot_items[plot.uid] = item
                self._style_plot(item, region, plot, color)
                for start, end in plot.row_lines:
                    row_path.moveTo(*start)
                    row_path.lineTo(*end)
                if draw_labels:
                    polygon = item.polygon()
                    text = _PlotLabel(
                        self._label(plot),
                        polygon.boundingRect().center(),
                        self._font,
                        self._metrics,
                        self.base_image is not None or len(plot.row_lines) % 2 != 0,
                    )
                    text.setToolTip(item.toolTip())
                    scene.addItem(text)
                    self.label_items[plot.uid] = text
                    self._groups.setdefault(_footprint(polygon), []).append(text)
            if not row_path.isEmpty():
                line_color = QColor(color)
                line_color.setAlpha(115)
                rows = scene.addPath(row_path, pen(line_color, 0.7))
                rows.setZValue(2)
                rows.setAcceptedMouseButtons(Qt.NoButton)
        if boundary is not None:
            xmin, ymin, xmax, ymax = boundary.bounds
            scene.setSceneRect(QRectF(xmin, ymin, xmax - xmin, ymax - ymin))
        elif self.base_image:
            scene.setSceneRect(self.base_image.sceneBoundingRect())
        else:
            scene.setSceneRect(QRectF(0, 0, 100, 100))

    def _polygon(self, shape, outline, fill):
        item = self.scene().addPolygon(
            QPolygonF([QPointF(x, y) for x, y in shape.exterior.coords]), outline, fill
        )
        item.setZValue(1)
        return item

    def select_plot(self, uid):
        self.scene().blockSignals(True)
        self.scene().clearSelection()
        item = self.plot_items.get(uid)
        if item:
            item.setSelected(True)
            self.ensureVisible(item)
        self.scene().blockSignals(False)
