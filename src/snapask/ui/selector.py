"""An interactive overlay backed by a single immutable screen capture."""

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QRegion
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QWidget

from snapask import platform
from snapask.capture import pixels
from snapask.prompts import Prompts
from snapask.ui.prompt_options import ModeChoice
from snapask.ui.theme import Action, Appearance, rule

MB = Qt.MouseButton
CUR = Qt.CursorShape
CURSORS = {
    "new": CUR.CrossCursor,
    "move": CUR.SizeAllCursor,
    "l": CUR.SizeHorCursor,
    "r": CUR.SizeHorCursor,
    "t": CUR.SizeVerCursor,
    "b": CUR.SizeVerCursor,
    "lt": CUR.SizeFDiagCursor,
    "rb": CUR.SizeFDiagCursor,
    "rt": CUR.SizeBDiagCursor,
    "lb": CUR.SizeBDiagCursor,
}


def constrained(point, size):
    return QPoint(max(0, min(point.x(), size.width())), max(0, min(point.y(), size.height())))


def handles(rect):
    x, y, w, h = rect.getRect()
    return {
        "lt": QPoint(x, y),
        "t": QPoint(x + w // 2, y),
        "rt": QPoint(x + w, y),
        "l": QPoint(x, y + h // 2),
        "r": QPoint(x + w, y + h // 2),
        "lb": QPoint(x, y + h),
        "b": QPoint(x + w // 2, y + h),
        "rb": QPoint(x + w, y + h),
    }


class Selector(QWidget):
    accepted = Signal(str)
    cancelled = Signal()

    def __init__(self):
        super().__init__(
            None,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint,
        )
        self.setWindowTitle("SnapAsk · 自由框选")
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        if platform.MAC:
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.frame = None
        self.rect_selected = QRect()
        self.drag = None
        self.bar = QFrame(self)
        self.bar.setObjectName("bar")
        self.bar.setCursor(CUR.ArrowCursor)
        self.appearance = Appearance(self.bar)
        tools = QHBoxLayout(self.bar)
        tools.setContentsMargins(6, 6, 6, 6)
        tools.setSpacing(2)
        self.mode = ModeChoice(temporary=True)
        for title, action, tip in (
            ("重选", "retry", "清空选区后重新拖动"),
            ("取消", "cancel", "Esc"),
            ("仅预览", "preview", "Enter · 仅保留在内存中"),
            ("另存为…", "save", "⌘ S" if platform.MAC else "Ctrl + S"),
            ("AI 识别", "ask", "将选区发送给已配置的模型"),
            ("完成并复制", "copy", "双击选区或按 " + ("⌘ C" if platform.MAC else "Ctrl + C")),
        ):
            if action in ("preview", "ask"):
                tools.addWidget(rule(True))
            if action == "ask":
                tools.addWidget(self.mode)
            icon_only = action in ("retry", "cancel")
            if icon_only:
                tip = f"{title}  {tip}"
            b = Action(
                "" if icon_only else title,
                action,
                "close" if action == "cancel" else action,
                tip=tip,
            )
            b.setAccessibleName(title)
            if action == "ask":
                self.ask = b
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda checked=False, a=action: self.choose(a))
            tools.addWidget(b)
        self.bar.hide()

    def present(self, target, frame, settings, prompts=None):
        self.mode.populate(prompts or Prompts())
        self.frame = frame
        self.quick = settings.quick
        self.accent = QColor(settings.color)
        self.usable = target.screen.availableGeometry().translated(-target.bounds.topLeft())
        self.reset()
        self.setScreen(target.screen)
        self.setGeometry(target.bounds)
        if platform.MAC and QApplication.platformName() == "cocoa":
            from snapask.platform.macos import prepare_selector

            prepare_selector(int(self.winId()))
        self.show()
        self.setGeometry(target.bounds)
        if not platform.MAC:
            self.activateWindow()
        self.setFocus(Qt.ActiveWindowFocusReason)
        self.update()

    def reset(self):
        self.bar.hide()
        self.drag = None
        self.rect_selected = QRect()
        self.setCursor(CUR.CrossCursor)
        self.update()

    def release_frame(self):
        self.frame = None
        self.hide()
        self.reset()
        # Drop the native full-screen backing store as well as the source frame.
        if self.testAttribute(Qt.WA_WState_Created):
            self.destroy()

    def choose(self, action):
        if action == "cancel":
            self.cancelled.emit()
        elif action == "retry":
            self.reset()
        elif self.drag is None and self.rect_selected.isValid():
            self.accepted.emit(action)

    def closeEvent(self, event):
        if self.frame is not None:
            self.cancelled.emit()
        event.accept()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            self.choose("cancel")
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            self.choose("preview")
        elif event.matches(QKeySequence.Copy):
            self.choose("copy")
        elif event.matches(QKeySequence.Save):
            self.choose("save")
        else:
            super().keyPressEvent(event)

    def hit(self, pos):
        r = self.rect_selected
        if r.isValid():
            for tag, pt in handles(r).items():
                if (pos - pt).manhattanLength() <= 9:
                    return tag
            if r.contains(pos):
                return "move"
        return "new"

    def mousePressEvent(self, event):
        if event.button() == MB.RightButton:
            self.choose("cancel")
        elif event.button() == MB.LeftButton:
            self.start = event.position().toPoint()
            self.drag = self.hit(self.start)
            self.initial = QRect(self.rect_selected)
            self.bar.hide()
            if self.drag == "new":
                self.rect_selected = QRect()
            self.update()

    def mouseDoubleClickEvent(self, event):
        if event.button() == MB.LeftButton and self.rect_selected.contains(
            event.position().toPoint()
        ):
            self.choose("copy")

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        if self.drag is None:
            self.setCursor(CURSORS[self.hit(pos)])
        else:
            self.resize_selection(pos)

    def resize_selection(self, pos):
        pt = constrained(pos, self.size())
        x, y, w, h = self.initial.getRect()
        if self.drag == "move":
            delta = pt - self.start
            self.rect_selected.moveTopLeft(
                constrained(QPoint(x, y) + delta, self.size() - self.initial.size())
            )
        else:
            if self.drag == "new":
                a, b = self.start, pt
            else:
                a = QPoint(pt.x() if "l" in self.drag else x, pt.y() if "t" in self.drag else y)
                b = QPoint(
                    pt.x() if "r" in self.drag else x + w, pt.y() if "b" in self.drag else y + h
                )
            # The end is an exclusive pixel edge. Dragging to the outermost
            # screen pixel must still allow selection of the complete screen.
            x1, x2 = sorted([a.x(), b.x()])
            y1, y2 = sorted([a.y(), b.y()])
            if x2 == self.width() - 1 and x2 > x1:
                x2 += 1
            if y2 == self.height() - 1 and y2 > y1:
                y2 += 1
            self.rect_selected = QRect(x1, y1, x2 - x1, y2 - y1)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != MB.LeftButton or not self.drag:
            return
        # The first click of a double-click must not move a nearby resize handle.
        pos = event.position().toPoint()
        if pos != self.start or self.drag == "new":
            self.resize_selection(pos)
        else:
            self.rect_selected = self.initial
        self.drag = None
        r = self.rect_selected
        if not r.isValid():
            self.reset()
            return
        if self.quick:
            self.choose("preview")
            return
        self.bar.adjustSize()
        work = self.usable.adjusted(10, 10, -10, -10)
        x = max(work.left(), min(r.right(), work.right()) - self.bar.width() + 1)
        y = r.bottom() + 12
        if y + self.bar.height() > work.bottom():
            y = r.top() - self.bar.height() - 12
            if y < work.top():
                y = work.bottom() - self.bar.height()
        self.bar.move(x, max(work.top(), y))
        self.bar.show()

    def paintEvent(self, event):
        if self.frame is None:
            return
        with QPainter(self) as p:
            p.drawPixmap(self.rect(), self.frame)
            r = self.rect_selected
            p.save()
            if r.isValid():
                p.setClipRegion(QRegion(self.rect()) - QRegion(r))
            p.fillRect(self.rect(), QColor(12, 13, 14, 117))
            p.restore()
            p.setRenderHint(QPainter.Antialiasing)
            if r.isValid():
                p.setPen(QPen(self.accent, 2))
                p.drawRect(QRectF(r))
                p.setBrush(Qt.white)
                for pt in handles(r).values():
                    p.drawEllipse(pt, 3, 3)
                dims = pixels(self.rect(), r, self.frame.size())
                text = f"{dims.width()} × {dims.height()} px"
                x, y = r.x(), r.y() - 39
                if y < self.usable.top():
                    y = max(self.usable.top() + 6, r.top() + 10)
            else:
                text = "拖动框选      双击复制      Esc 取消"
                x, y = (
                    self.width() // 2 - self.fontMetrics().horizontalAdvance(text) // 2 - 12,
                    self.usable.top() + 26,
                )
            width = p.fontMetrics().horizontalAdvance(text) + 24
            x = max(6, min(x, self.width() - width - 6))
            pill = QRect(x, y, width, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#f026272a"))
            p.drawRoundedRect(pill, 7, 7)
            p.setPen(Qt.white)
            p.drawText(pill, Qt.AlignCenter, text)
