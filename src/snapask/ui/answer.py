"""Interactive, plain-text answer panel, separate from the pass-through image preview."""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QTextCursor
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QVBoxLayout, QWidget

from snapask import platform
from snapask.ui.art import logo
from snapask.ui.theme import Action, Appearance, colors, label, row, rule


class Answer(QWidget):
    visibility = Signal(bool)

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setWindowTitle("SnapAsk · AI 回答")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        if platform.MAC:
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.appearance = Appearance(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(17, 10, 14, 13)
        layout.setSpacing(8)
        self.name = label("", "caption")
        self.name.setMinimumWidth(0)
        self.name.setMaximumWidth(225)
        self.mode = label("", "note")
        mark = label("")
        icon = logo(42)
        icon.setDevicePixelRatio(2)
        mark.setPixmap(icon)
        hide = Action("", "icon", "close", tip="隐藏回答")
        hide.clicked.connect(self.hide)
        layout.addLayout(row(mark, self.name, self.mode, None, hide))
        self.compact = False
        self.text = QPlainTextEdit()
        self.text.setObjectName("answer")
        self.text.setReadOnly(True)
        self.text.verticalScrollBar().rangeChanged.connect(self.expand_if_needed)
        layout.addWidget(self.text, 1)
        layout.addWidget(rule())
        self.status = label("", "note")
        self.status.setWordWrap(True)
        self.copy_btn = Action("复制回答", "primary", "copy")
        self.copy_btn.clicked.connect(self.copy)
        self.stop_btn = Action("停止生成", "delete", "stop")
        self.retry = Action("重新识别", "settings", "retry")
        footer = row(self.status, None, self.retry, self.stop_btn, self.copy_btn)
        footer.setStretch(0, 1)
        layout.addLayout(footer)
        self.reset()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setBrush(QColor(colors().surface))
            painter.setPen(QColor(colors().line))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 13, 13)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() < 44 and self.windowHandle():
            self.windowHandle().startSystemMove()
        else:
            super().mousePressEvent(event)

    def expand_if_needed(self, low, high):
        if self.compact and high > low:
            self.compact = False
            if not self.isVisible():
                return
            work = self.screen().availableGeometry().adjusted(16, 16, -16, -16)
            rect = self.geometry()
            rect.setTop(max(work.top(), rect.bottom() - 295))
            self.setGeometry(rect)

    def present(self, screen):
        self.setScreen(screen)
        work = screen.availableGeometry().adjusted(16, 16, -16, -16)
        width, height = min(500, work.width()), min(158 if self.compact else 296, work.height())
        if platform.MAC and QApplication.platformName() == "cocoa":
            from snapask.platform.macos import join_fullscreen

            join_fullscreen(int(self.winId()))
        self.setGeometry(work.left(), work.bottom() - height + 1, width, height)
        self.show()

    def showEvent(self, event):
        self.visibility.emit(True)
        super().showEvent(event)

    def hideEvent(self, event):
        self.visibility.emit(False)
        super().hideEvent(event)

    def reset(self):
        self.hide()
        self.available = False
        self.compact = False
        self.text.clear()
        self.status.clear()
        self.name.clear()
        self.mode.clear()
        self.mode.setToolTip("")
        self.name.setToolTip("")

    def begin(self, model, screen, mode="", *, compact=False):
        self.mode.setText(self.mode.fontMetrics().elidedText(mode, Qt.ElideRight, 130))
        self.mode.setToolTip(mode)
        self.available = True
        self.text.clear()
        self.compact = compact
        self.name.setText(self.name.fontMetrics().elidedText(model.name, Qt.ElideRight, 212))
        self.name.setToolTip(model.validate())
        self.status.setText("正在请求模型…")
        self.copy_btn.symbol = "copy"
        self.copy_btn.update_icon()
        self.copy_btn.setText("复制回答")
        self.copy_btn.setEnabled(False)
        self.stop_btn.show()
        self.retry.hide()
        self.present(screen)

    def append(self, delta):
        scrollbar = self.text.verticalScrollBar()
        follow = scrollbar.value() >= scrollbar.maximum() - 2
        cursor = QTextCursor(self.text.document())
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(delta)
        if follow:
            scrollbar.setValue(scrollbar.maximum())
        self.status.setText("正在生成…")

    def finish(self, client, error):
        self.copy_btn.setEnabled(bool(self.text.toPlainText().strip()))
        self.stop_btn.hide()
        self.retry.show()
        first = f"首段 {client.first:.2f} 秒" if client.first is not None else ""
        self.status.setText(error or f"{first}    共 {client.elapsed:.2f} 秒")
        self.name.setToolTip(
            self.name.toolTip() + "\n返回模型  " + (client.result.model or "未提供")
        )

    def copy(self):
        QApplication.clipboard().setText(self.text.toPlainText())
        self.copy_btn.symbol = "check"
        self.copy_btn.update_icon()
        self.copy_btn.setText("已复制")
