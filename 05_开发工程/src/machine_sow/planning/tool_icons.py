"""Small map tool glyphs drawn in a 24-unit grid at each device density."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF


def _draw(painter, key):
    def stroke(*points):
        painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))

    def node(x, y):
        painter.drawEllipse(QPointF(x, y), 2, 2)

    if key == "image":
        painter.drawRoundedRect(QRectF(2, 3.5, 20, 17), 2.5, 2.5)
        node(8, 9)
        stroke((3, 18), (8, 13), (11, 16), (16, 10), (22, 16))
    elif key == "rectangle":
        painter.drawRect(QRectF(3, 5, 18, 14))
        stroke((3, 9), (7, 9), (7, 5))
        stroke((21, 15), (17, 15), (17, 19))
    elif key == "pan":
        stroke((4, 2), (20, 12), (13, 13), (17, 20), (14, 22), (10, 15), (6, 20), (4, 2))
    elif key == "field":
        corners = [(4, 6), (18, 3), (21, 17), (7, 21)]
        stroke(*corners, corners[0])
        painter.setBrush(QColor("white"))
        for point in corners:
            node(*point)
    elif key == "region":
        painter.drawRoundedRect(QRectF(3, 3, 18, 18), 2, 2)
        stroke((10, 3), (10, 21))
        stroke((10, 12), (21, 12))
    elif key == "禁种区":
        painter.drawEllipse(QPointF(12, 12), 9, 9)
        stroke((6, 6), (18, 18))
    elif key == "道路":
        stroke((3, 21), (7, 3))
        stroke((21, 21), (17, 3))
        for y in (4, 11, 18):
            stroke((12, y), (12, y + 3))
    elif key == "地头":
        stroke((19, 20), (19, 9), (17, 5), (14, 3), (10, 3), (7, 5), (5, 9), (5, 18))
        stroke((1, 14), (5, 19), (10, 14))
    elif key == "edit":
        stroke((4, 15), (16, 3), (21, 8), (9, 20), (3, 21), (4, 15))
        stroke((13, 6), (18, 11))
    elif key == "measure":
        stroke((2, 15), (15, 2), (22, 9), (9, 22), (2, 15))
        for x in (6, 10, 14):
            stroke((x, 17 - x), (x + 2, 19 - x))
    elif key == "finish":
        stroke((3, 12), (9, 18), (21, 5))
    elif key == "back":
        stroke((9, 4), (3, 10), (9, 16))
        stroke((3, 10), (15, 10), (18, 11), (20, 14), (20, 19))
    elif key == "cancel":
        stroke((5, 5), (19, 19))
        stroke((5, 19), (19, 5))
    elif key == "fit":
        for x, dx in ((3, 6), (21, -6)):
            for y, dy in ((3, 6), (21, -6)):
                stroke((x, y + dy), (x, y), (x + dx, y))
        node(12, 12)
    else:
        raise KeyError(key)


def tool_icon(key: str, size: int = 18) -> QIcon:
    icon = QIcon()
    for scale in (1, 2, 3):
        pixels = size * scale
        image = QPixmap(pixels, pixels)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(pixels / 24, pixels / 24)
            painter.setPen(QPen(QColor("#106b58"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            _draw(painter, key)
        image.setDevicePixelRatio(scale)
        icon.addPixmap(image)
    return icon
