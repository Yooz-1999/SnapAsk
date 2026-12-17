"""Resolution-independent artwork shared by the window, overlays and app icon."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap


def corners(p: QPainter, rect: QRectF, arm: float, width: float, color: str):
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for point, dx, dy in [
        (rect.topLeft(), 1, 1),
        (rect.topRight(), -1, 1),
        (rect.bottomLeft(), 1, -1),
        (rect.bottomRight(), -1, -1),
    ]:
        p.save()
        p.translate(point)
        p.scale(dx, dy)
        path = QPainterPath(QPointF(0, arm))
        path.lineTo(0, 5)
        path.quadTo(0, 0, 5, 0)
        path.lineTo(arm, 0)
        p.drawPath(path)
        p.restore()


def pointer(p: QPainter, fill: str, stroke: str):
    p.setPen(
        QPen(
            QColor(stroke),
            2.4,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    p.setBrush(QColor(fill))
    path = QPainterPath(QPointF(0, 0))
    for x, y in [(6, 28), (12, 20), (19, 30), (25, 26), (18, 16), (28, 14)]:
        path.lineTo(x, y)
    path.closeSubpath()
    p.drawPath(path)


def logo(size=128):
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(size / 64, size / 64)
        bg = QLinearGradient(10, 0, 52, 64)
        bg.setColorAt(0, QColor("#4588ff"))
        bg.setColorAt(1, QColor("#2245dd"))
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(1, 1, 62, 62), 15, 15)
        corners(p, QRectF(14, 14, 36, 36), 10, 4.4, "#ffffff")
        p.translate(25, 24)
        p.scale(0.66, 0.66)
        pointer(p, "#ffffff", "#ffffff")
    return pixmap


def viewfinder(p: QPainter, bounds: QRectF):
    p.save()
    p.translate(bounds.center())
    p.scale(
        min(1, bounds.width() / 440, bounds.height() / 190),
        min(1, bounds.width() / 440, bounds.height() / 190),
    )
    frame = QRectF(-100, -38, 200, 76)
    p.fillRect(frame, QColor("#162960ff"))
    p.setPen(QPen(QColor("#85a7fa"), 1.3, Qt.PenStyle.DashLine))
    p.drawRect(frame)
    corners(p, frame, 12, 3, "#285de9")
    p.translate(-7, -8)
    pointer(p, "#2e5ff1", "#ffffff")
    p.restore()
