from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from snapask.capture import AREA
from snapask.platform import CAPTURE_KEY, MAC
from snapask.ui.art import corners, logo, viewfinder

FL = Qt.WindowType
ATTR = Qt.WidgetAttribute
ALIGN = Qt.AlignmentFlag


def label(text, name=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(name)
    return widget


def button(text, name=""):
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(10)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    return layout


def fit_image(painter: QPainter, area: QRectF, image: QPixmap):
    size = image.deviceIndependentSize().scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
    dest = QRectF(area.topLeft(), size)
    dest.moveCenter(area.center())
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawPixmap(dest, image, QRectF(image.rect()))


class Canvas(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(188)
        self.image = None
        self.setAccessibleName("本地截图预览")

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            area = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            path = QPainterPath()
            path.addRoundedRect(area, 13, 13)
            p.setClipPath(path)
            p.fillPath(path, QColor("#f4f7fd"))
            if self.image is None:
                p.setPen(
                    QPen(QColor("#cfdbf1"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                )
                for x in range(self.width() // 2 % 16, self.width(), 16):
                    for y in range(self.height() // 2 % 16, self.height(), 16):
                        p.drawPoint(x, y)
                viewfinder(p, area.adjusted(0, 0, 0, -40))
                p.setPen(QColor("#445476"))
                p.drawText(
                    area.adjusted(0, 110, 0, 0),
                    ALIGN.AlignCenter,
                    "把鼠标移到目标位置，按快捷键截图",
                )
            else:
                fit_image(p, area, self.image)
            p.setClipping(False)
            p.setPen(QColor("#dce3f0"))
            p.drawPath(path)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("截问")
        self.setWindowIcon(QIcon(logo()))
        self.resize(664, 464)
        self.setMinimumSize(576, 420)
        self.setObjectName("main")
        self.setStyleSheet("""
            QWidget#main { background: #ffffff; }
            QLabel, QPushButton {color: #19294a; font-size: 14px; }
            QLabel#title {font-size: 21px; font-weight: 700; letter-spacing: -0.5px;}
            QLabel#note, QLabel#size {font-size: 13px; color: #596984;}
            QLabel#mode {color: #197053; font-weight: 500; font-size: 13px;}
            QLabel#key {background: #f6f8fc; border: 1px solid #dce3ef;
                         border-bottom: 2px solid #dce3ef; border-radius: 6px;
                         padding: 4px 10px; font-size: 13px; font-weight: 600; }
            QPushButton {background: transparent; color: #2654d5;
                         padding: 5px 7px; border-radius: 6px; border: 1px solid transparent;}
            QPushButton:hover { background: #f0f5ff; }
            QPushButton:focus {border: 1px solid #95b0ff; }
            QPushButton#capture {background: #2458df; color: white; font-weight: 600;
                                 border-radius: 10px; padding: 12px 20px;}
            QPushButton#capture:hover {background: #194aca;}
            QPushButton#capture:pressed {background: #163da8;}
            QPushButton#capture:disabled {background: #859cd4;}
            QPushButton#capture:focus { border: 2px solid #9bb6ff; padding: 11px 19px;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 20, 26, 21)
        layout.setSpacing(12)
        mark = QLabel()
        icon = logo(72)
        icon.setDevicePixelRatio(2)
        mark.setPixmap(icon)
        layout.addLayout(
            row(mark, label("SnapAsk", "title"), None, label("●  仅在本机预览", "mode"))
        )
        self.canvas = Canvas()
        layout.addWidget(self.canvas, 1)
        self.dimensions = label("", "size")
        self.reset = button("清除")
        self.toggle = button("显示悬浮窗")
        layout.addLayout(row(self.dimensions, None, self.toggle, self.reset))
        self.line = QWidget()
        self.line.setFixedHeight(1)
        self.line.setStyleSheet("background: #e6eaf2;")
        layout.addWidget(self.line)
        self.key = label(CAPTURE_KEY, "key")
        self.key.setAlignment(ALIGN.AlignCenter)
        self.capture = button("3 秒后截图", "capture")
        self.capture.setToolTip("窗口将暂时最小化，请在 3 秒内把鼠标移到目标位置")
        layout.addLayout(row(label("全局快捷键"), self.key, None, self.capture))
        self.info = label("", "note")
        self.info.setWordWrap(True)
        self.info.setMinimumHeight(22)
        self.permission = button("允许截屏")
        self.permission.hide()
        status = row(self.info, self.permission)
        status.setStretch(0, 1)
        layout.addLayout(status)
        self.clear()

    def clear(self):
        self.canvas.image = None
        self.canvas.update()
        self.dimensions.setText(f"固定选区    {AREA.width()} × {AREA.height()}")
        self.toggle.hide()
        self.reset.hide()

    def show_crop(self, image, target):
        self.canvas.image = image
        self.canvas.update()
        self.dimensions.setText(
            f"选区  {target.rect.width()} × {target.rect.height()}     "
            f"图片  {image.width()} × {image.height()} px"
        )
        self.toggle.show()
        self.reset.show()

    def status(self, text, error=False):
        self.info.setStyleSheet("color: #ac4127;" if error else "")
        self.info.setText(text)


class FloatingWindow(QWidget):
    def __init__(self, kind=FL.Tool):
        super().__init__(
            None,
            kind
            | FL.FramelessWindowHint
            | FL.WindowStaysOnTopHint
            | FL.WindowTransparentForInput
            | FL.WindowDoesNotAcceptFocus
            | FL.NoDropShadowWindowHint,
        )
        self.setAttribute(ATTR.WA_TranslucentBackground)
        self.setAttribute(ATTR.WA_ShowWithoutActivating)
        self.setAttribute(ATTR.WA_TransparentForMouseEvents)
        if MAC:
            self.setAttribute(ATTR.WA_MacAlwaysShowToolWindow)

    def place(self, screen, rect):
        self.setScreen(screen)
        if MAC and QApplication.platformName() == "cocoa":
            from snapask.platform.macos import join_fullscreen

            join_fullscreen(int(self.winId()))
        self.setGeometry(rect)
        # Stay-on-top already sets the level. Explicit raise_() can activate
        # the entire macOS application, taking focus from the source window.
        self.show()


class Outline(FloatingWindow):
    def __init__(self):
        # On macOS, ordinary tool panels are shifted below the menu bar.
        super().__init__(FL.ToolTip if MAC else FL.Tool)

    def paintEvent(self, event):
        with QPainter(self) as p:
            area = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
            p.setPen(QPen(QColor("#438aff"), 2))
            p.drawRect(area)
            corners(p, area, 18, 3, "#2359f4")


class Preview(FloatingWindow):
    def __init__(self, toggle):
        super().__init__()
        self.image = None
        self.toggle = toggle
        self.timer = QTimer(self, singleShot=True, interval=7000)
        self.timer.timeout.connect(self.hide)

    def present(self, screen, image):
        self.image = image
        work = screen.availableGeometry()
        width = min(432, work.width() - 32)
        height = min(work.height() - 32, round((width - 16) * image.height() / image.width()) + 44)
        rect = work.adjusted(16, 16, -16, -16)
        rect.setWidth(width)
        rect.setTop(rect.bottom() - height + 1)
        self.place(screen, rect)
        self.update()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        self.image = None
        self.toggle.setText("显示悬浮窗")
        super().hideEvent(event)

    def showEvent(self, event):
        self.toggle.setText("隐藏悬浮窗")
        super().showEvent(event)

    def paintEvent(self, event):
        if not self.image:
            return
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setBrush(QColor("#ed12213a"))
            p.setPen(QColor("#608ba8cc"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
            p.setPen(QColor("white"))
            p.drawText(QPoint(14, 23), "SnapAsk   /   本地预览")
            p.setPen(QColor("#c9d9ff"))
            p.drawText(
                self.rect().adjusted(0, 0, -14, 34 - self.height()),
                ALIGN.AlignVCenter | ALIGN.AlignRight,
                "7 秒后隐藏",
            )
            fit_image(p, QRectF(self.rect()).adjusted(8, 36, -8, -8), self.image)
