"""Resolution-independent artwork shared by the window, overlays and app icon."""

from functools import lru_cache
from random import Random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer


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
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size / 64, size / 64)
        p.setPen(QPen(QColor("#494a4d"), 1.2))
        p.setBrush(QColor("#232528"))
        p.drawRoundedRect(QRectF(1.5, 1.5, 61, 61), 15, 15)
        corners(p, QRectF(14, 14, 36, 36), 10, 4, "#fafafa")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ff7348"))
        p.drawEllipse(QPointF(32, 32), 8, 8)
    return pixmap


@lru_cache(maxsize=2)
def landscape(dark):
    """A tiny panoramic print, shown through the crop marks of an empty viewfinder."""
    # Keep the side margins as unselected image so the crop is visible without a legend.
    sky, glow, snow, far, rock, water, wood, ink = (
        ("#586979", "#e4a07e", "#efc3a0", "#947e82", "#34495c", "#738899", "#223748", "#142838")
        if dark
        else (
            "#f4e6cf",
            "#f6cea6",
            "#fff7e7",
            "#c0b5a8",
            "#667d85",
            "#a1b5b6",
            "#395964",
            "#1b3540",
        )
    )
    scene = [
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 352 182">
    <defs>
      <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="{sky}"/><stop offset="1" stop-color="{glow}"/>
      </linearGradient>
      <linearGradient id="lake" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="{glow}"/><stop offset="1" stop-color="{water}"/>
      </linearGradient>
    </defs>
    <rect width="352" height="115" fill="url(#sky)"/>
    <circle cx="222" cy="73" r="23" fill="{"#ffbe74" if dark else "#eb6739"}"/>
    <path fill="{snow}" opacity=".58" d="M150 53l33 -2 9 1 17 2zM229 66l37 -2 9 1 31 3zM19 65L58 62l8 1 39 4zM89 42l29 -1 16 2z"/>
    <path fill="{far}" d="M0 75L30 63 60 80 78 72 124 94 170 70 186 76 198 72 229 91 254 73 261 75 292 51 318 70 352 72V116H0Z"/>
    <path fill="{rock}" d="M0 70L38 64 72 78 90 71 99 73 117 61 124 61 142 43 150 51 157 54 178 76 192 79 201 87 225 92 249 83 278 67 292 71 328 56 352 59V118H0Z"/>
    <path fill="{snow}" d="M89 79L117 61 124 61 142 43 150 51 157 54 178 76 160 66 157 60 154 63 146 53 144 56 151 73 140 60 135 69 137 58 121 75 130 61 121 68 116 66Z"/>
    <path fill="{wood}" opacity=".6" d="M114 90L129 73 143 59 137 77 141 72 150 85 160 88 171 106 70 103Z"/>
    <path fill="{snow}" opacity=".45" d="M97 88L132 80 157 82 185 88 138 86Z"/>
    <path fill="{wood}" d="M0 68L56 80 81 91 103 89 123 97 143 95 175 106 202 105 230 99 253 96 277 87 296 90 352 71V121H0Z"/>
    <path fill="url(#lake)" d="M0 111H352V182H0Z"/>
    <path fill="{rock}" opacity=".32" d="M55 111h148l-27 3 16 1-23 4 13 1-26 4 10 1-17 3 9 1-17 4-16-7-21-1-9-4-24 4ZM239 111h93l-24 32-67-17 16-2-31-5 25-2Z"/>
    <path fill="{ink}" d="M0 82L48 94 73 98 103 110 127 114 149 117 95 119 111 121 40 124 0 135Z M352 83L310 94 264 107 245 111 206 114 272 116 352 119Z"/>
    <g stroke="{ink}" fill="none" stroke-width="1.3" stroke-linecap="round">
    <path d="M182 47q5-1 8 4q1-5 6-7M170 57q3-1 5 2q1-3 4-4M203 39q3-1 5 2q0-3 4-4"/>
    </g>"""
    ]
    rng = Random(36)
    for _ in range(105):
        x, y = rng.randrange(10, 345), rng.randrange(113, 169)
        color = ink if rng.random() < 0.5 else snow
        scene.append(
            f'<rect x="{x}" y="{y}" width="{rng.randrange(2, 24)}" height=".6" opacity=".38" fill="{color}"/>'
        )
    for y in range(116, 152, 3):
        scene.append(
            f'<rect x="{rng.randrange(207, 222)}" y="{y}" width="{rng.randrange(5, 22)}" height="1" opacity=".8" fill="{glow}"/>'
        )
    scene.append(
        f'<path fill="{ink}" d="M0 128L53 125 82 132 103 138 113 143 137 149 159 160 181 171 222 158 236 150 254 144 269 133 291 126 317 115 352 102V182H0Z"/>'
    )
    for x in range(2, 352, 3):
        d = abs(x - 170)
        h = max(0, (d - 53) * rng.uniform(0.12, 0.51))
        if h < 2:
            continue
        y = 172 - d * 0.34 + rng.uniform(0, 3)
        tree = "M0 0L-1 9 -0.45 9 -2.3 15 -1.1 15 -3 21 -2 21 -3.5 26 3.5 26 2 21 3 21 1.1 15 2.3 15 .45 9 1 9Z"
        scene.append(
            f'<path d="{tree}" fill="{ink}" transform="translate({x} {y - h}) scale({h / 25})"/>'
        )
    # A fishing boat and its broken reflection give the lake a sense of scale.
    scene.append(f"""<g fill="{ink}">
    <path d="M169 132q9 1.3 20-.6l-4 3h-12zM176 132l2-4 2 .6 1 3.4Z"/>
    <circle cx="179" cy="127" r="1.3"/>
    <path d="M179 129l14-2 -.2 .6 -14 2Z"/>
    <path d="M172 136h15l-9 1zM176 139h6l-4 .8z" opacity=".55"/>
    </g></svg>""")
    pix = QPixmap(1056, 546)
    pix.fill(Qt.transparent)
    with QPainter(pix) as p:
        QSvgRenderer("".join(scene).encode()).render(p)
    return pix


def viewfinder(p, bounds, dark, active):
    p.save()
    p.translate(bounds.center())
    scale = min(1.12, bounds.width() / 375, bounds.height() / 196)
    p.scale(scale, scale)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    image = landscape(dark)
    outer = QRectF(-176, -91, 352, 182)
    frame = QRectF(-121, -63, 242, 126)
    bleed = QPainterPath()
    bleed.addRoundedRect(outer, 7, 7)
    p.save()
    p.setClipPath(bleed)
    p.setOpacity(0.25 if active else 0.155)
    p.drawPixmap(outer, image, QRectF(image.rect()))
    p.restore()
    p.save()
    p.setClipRect(frame)
    p.drawPixmap(outer, image, QRectF(image.rect()))
    p.restore()
    p.setPen(QPen(QColor("#c6ccd0" if dark else "#7c878d"), 0.9))
    p.setBrush(Qt.NoBrush)
    p.drawRect(frame)
    corners(p, frame.adjusted(-1, -1, 1, 1), 13, 2.5, "#fafafa" if dark else "#242629")
    p.translate(113, 54)
    p.rotate(-8)
    p.scale(0.80, 0.80)
    pointer(p, "#242526", "#ffffff")
    p.restore()
