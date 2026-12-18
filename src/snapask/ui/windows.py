from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from snapask.platform import MAC
from snapask.settings import display_key
from snapask.ui.art import corners, logo, viewfinder
from snapask.ui.prompt_options import ModeChoice
from snapask.ui.theme import DARK, Action, Appearance, colors, glyph, label, row, rule

FL = Qt.WindowType
ATTR = Qt.WidgetAttribute
ALIGN = Qt.AlignmentFlag


def fit_image(painter: QPainter, area: QRectF, image: QPixmap):
    size = image.deviceIndependentSize().scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
    dest = QRectF(area.topLeft(), size)
    dest.moveCenter(area.center())
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawPixmap(dest, image, QRectF(image.rect()))


class Canvas(QAbstractButton):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(186)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.image = None
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, event):
        c = colors()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            area = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            path = QPainterPath()
            path.addRoundedRect(area, 10, 10)
            p.setClipPath(path)
            p.fillPath(path, QColor(c.well))
            if self.image is None:
                viewfinder(p, area.adjusted(0, 0, 0, -33), c is DARK, self.underMouse())
                font = self.font()
                font.setPixelSize(13)
                p.setFont(font)
                p.setPen(QColor(c.text if self.underMouse() else c.muted))
                y = area.center().y() + min(102, (area.height() - 33) * 0.46)
                p.drawText(QRectF(0, y, self.width(), 21), Qt.AlignCenter, "点按画面开始框选")
            else:
                fit_image(p, area.adjusted(10, 10, -10, -10), self.image)
            p.setClipping(False)
            p.setPen(QColor(c.line))
            p.drawPath(path)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("截问")
        self.setWindowIcon(QIcon(logo()))
        self.resize(728, 478)
        self.setMinimumSize(638, 410)
        self.setObjectName("main")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 13)
        layout.setSpacing(12)
        mark = QLabel()
        icon = logo(56)
        icon.setDevicePixelRatio(2)
        mark.setPixmap(icon)
        self.options = Action("截图设置", "settings", "options")
        self.mode = ModeChoice()
        self.prompt_btn = Action("提示词设置", "settings", "prompt")
        self.model_btn = Action("模型设置", "settings", "model")
        self.destination = label("", "note")
        layout.addLayout(
            row(
                mark,
                label("SnapAsk", "title"),
                self.mode,
                None,
                self.prompt_btn,
                self.model_btn,
                rule(True),
                self.options,
            )
        )
        self.canvas = Canvas()
        self.canvas.clicked.connect(self.canvas_action)
        layout.addWidget(self.canvas, 1)
        self.dimensions = label("", "size")
        self.reset = Action("", "icon", "trash", tip="清除截图")
        self.toggle = Action("显示悬浮窗", "settings", "preview")
        self.copy_btn = Action("复制", "", "copy", tip="⌘ C" if MAC else "Ctrl + C")
        self.save_btn = Action("另存为…", "", "save", tip="⌘ S" if MAC else "Ctrl + S")
        self.ai_btn = Action("AI 识别", "primary", "ask")
        self.image_buttons = (self.toggle, self.reset, self.save_btn, self.copy_btn, self.ai_btn)
        self.tools = QWidget()
        tools = row(self.dimensions, None, *self.image_buttons)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(4)
        self.tools.setLayout(tools)
        layout.addWidget(self.tools)
        self.select = Action("框选截图", "capture", "select")
        self.fixed = Action("固定截图", "alternate", "fixed")
        self.capture = Action(
            "3 秒延时", "alternate", "timer", tip="隐藏主窗口，3 秒后截取鼠标附近的固定区域"
        )
        self.paste_btn = Action("从剪贴板导入", "settings", "paste")
        for btn in (self.select, self.capture, self.fixed):
            btn.setMinimumHeight(36)
        layout.addLayout(row(self.paste_btn, None, self.capture, self.fixed, self.select))
        layout.addWidget(rule())
        self.info = label("", "note")
        self.info.setWordWrap(True)
        self.info.setMinimumHeight(19)
        self.info.setMinimumWidth(10)
        self.status_symbol = "lock"
        self.status_icon = QLabel()
        self.status_icon.setFixedSize(15, 15)
        self.permission = Action("允许截屏", "primary")
        self.permission.hide()
        status = row(self.status_icon, self.info, self.destination, self.permission)
        status.setStretch(1, 1)
        layout.addLayout(status)
        self.clear()
        self.appearance = Appearance(self)
        QApplication.styleHints().colorSchemeChanged.connect(self.update_status_icon)
        self.update_status_icon()

    def canvas_action(self):
        if self.canvas.image is None:
            self.select.click()
        else:
            self.toggle.click()

    def set_options(self, settings, registered):
        for btn, name, key in (
            (self.fixed, "固定截图", settings.capture),
            (self.select, "框选截图", settings.select),
        ):
            suffix = display_key(key) if key in registered else ""
            btn.setText(f"{name}    {suffix}" if suffix else name)
            btn.setAccessibleName(name)
        self.fixed.setToolTip(f"以鼠标为中心截取 {settings.width} × {settings.height} 的画面")
        self.paste_btn.setToolTip(display_key(settings.paste))
        self.toggle.setToolTip(display_key(settings.toggle))

    def highlight_capture(self, enabled):
        self.select.setObjectName("capture" if enabled else "alternate")
        self.select.style().unpolish(self.select)
        self.select.style().polish(self.select)
        self.select.update_icon()

    def clear(self):
        self.canvas.image = None
        self.canvas.setAccessibleName("框选截图")
        self.canvas.update()
        self.dimensions.clear()
        self.tools.hide()
        self.highlight_capture(True)

    def show_crop(self, image, source):
        self.canvas.image = image
        self.canvas.setAccessibleName("显示或隐藏预览")
        self.canvas.update()
        self.dimensions.setText(f"{source}    {image.width()} × {image.height()} px")
        self.tools.show()
        self.highlight_capture(False)

    def update_status_icon(self):
        error = self.info.objectName() == "warning"
        name = "warning" if error else self.status_symbol
        self.status_icon.setPixmap(glyph(name, colors().warning if error else colors().muted, 15))

    def status(self, text, error=False, *, symbol="check"):
        self.status_symbol = symbol
        self.info.setObjectName("warning" if error else "note")
        self.info.style().unpolish(self.info)
        self.info.style().polish(self.info)
        self.info.setText(text)
        self.update_status_icon()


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
        self.color = "#3478ff"
        self.thickness = 2

    def paintEvent(self, event):
        with QPainter(self) as p:
            inset = (self.thickness + 1) / 2
            area = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
            p.setPen(QPen(QColor(self.color), self.thickness))
            p.drawRect(area)
            corners(p, area, 18, self.thickness + 1, self.color)


class Preview(FloatingWindow):
    def __init__(self, toggle):
        super().__init__()
        self.image = None
        self.toggle = toggle
        self.timer = QTimer(self, singleShot=True, interval=7000)
        self.timer.timeout.connect(self.hide)
        QApplication.styleHints().colorSchemeChanged.connect(self.update)

    def present(self, screen, image):
        self.caption = "本地预览"
        self.image = image
        work = screen.availableGeometry()
        width = min(432, work.width() - 32)
        height = min(
            min(352, work.height() - 32), round((width - 16) * image.height() / image.width()) + 44
        )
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
            p.setBrush(QColor(colors().surface))
            p.setPen(QColor(colors().line))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
            p.setPen(QColor(colors().text))
            p.drawPixmap(
                12, 10, glyph("check" if self.caption == "已复制" else "preview", colors().text, 15)
            )
            p.drawText(QPoint(34, 23), self.caption)
            p.setPen(QColor(colors().muted))
            p.drawText(
                self.rect().adjusted(0, 0, -14, 34 - self.height()),
                ALIGN.AlignVCenter | ALIGN.AlignRight,
                "7 秒后隐藏",
            )
            fit_image(p, QRectF(self.rect()).adjusted(8, 36, -8, -8), self.image)
