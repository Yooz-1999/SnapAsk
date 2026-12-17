"""Phase 1. A single user gesture produces a local preview, never a network task."""

import sys

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication

from snapask import platform
from snapask.capture import CaptureError, Target
from snapask.ui.windows import Outline, Preview, Window

FRAME_MS = 450
SETTLE_MS = 100
DELAY_MS = 3000


class Controller(QObject):
    capture_pressed = Signal()
    toggle_pressed = Signal()

    def __init__(self):
        super().__init__()
        self.window = Window()
        self.outline = Outline()
        self.preview = Preview(self.window.toggle)
        self.preview.setWindowTitle("SnapAsk Preview")
        self.outline.setWindowTitle("SnapAsk Selection")
        self.window.capture.clicked.connect(self.delayed)
        self.window.toggle.clicked.connect(self.toggle)
        self.window.reset.clicked.connect(self.clear)
        self.window.permission.clicked.connect(self.authorize)

        self.hotkeys = platform.native_hotkeys()
        # Leave the OS keyboard handler before changing any windows.
        self.capture_pressed.connect(self.trigger, Qt.ConnectionType.QueuedConnection)
        self.toggle_pressed.connect(self.toggle, Qt.ConnectionType.QueuedConnection)
        self.can_capture = self.hotkeys.register("capture", self.capture_pressed.emit)
        self.can_toggle = self.hotkeys.register("toggle", self.toggle_pressed.emit)
        self.timer = QTimer(self, singleShot=True)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        self.busy = False
        self.stopped = False
        self.manual = False
        self.target = None
        self.previous_screen = None
        self.asked = False
        self.window.installEventFilter(self)
        if not self.can_capture:
            self.window.key.setText("注册失败")
        self.refresh()

    def eventFilter(self, watched, event):
        if watched is self.window:
            if event.type() == QEvent.Type.Close:
                self.stop()
            elif (
                event.type() == QEvent.Type.WindowActivate
                and not self.busy
                and self.allowed != platform.permitted()
            ):
                self.refresh()
        return False

    def refresh(self):
        self.allowed = platform.permitted()
        if not self.allowed:
            self.window.permission.show()
            self.window.status("需要屏幕录制权限。授权后请重新打开截问。", True)
            return
        self.window.permission.hide()
        if not self.can_capture:
            self.window.status(f"{platform.CAPTURE_KEY} 可能已被占用，可用右侧按钮截图。", True)
        elif not self.can_toggle:
            self.window.status(f"{platform.TOGGLE_KEY} 注册失败，可从主窗口控制悬浮窗。", True)
        else:
            self.window.status(f"按 {platform.TOGGLE_KEY} 显示或隐藏悬浮窗。最小化后仍可截图。")

    def authorize(self):
        if not platform.MAC:
            return
        from snapask.platform import macos

        if platform.permitted():
            self.refresh()
            return
        if self.asked:
            macos.open_settings()
        else:
            self.asked = True
            self.window.permission.setText("打开系统设置")
            macos.request_permission()
        self.refresh()

    def clear(self):
        self.preview.hide()
        self.previous_screen = None
        self.window.clear()

    def toggle(self):
        if self.busy:
            return
        if self.preview.isVisible():
            self.preview.hide()
        elif self.window.canvas.image is not None:
            screens = QApplication.screens()
            screen = next((s for s in screens if s is self.previous_screen), self.window.screen())
            if screen:
                self.preview.present(screen, self.window.canvas.image)

    def delayed(self):
        self.start(True)

    def trigger(self):
        self.start(False)

    def start(self, manual):
        if self.busy or self.stopped:
            return
        if not platform.permitted():
            self.window.showNormal()
            self.refresh()
            return
        self.busy = True
        self.manual = manual
        self.preview.hide()
        self.window.capture.setDisabled(True)
        if manual:
            self.window.showMinimized()
            self.window.status("请将鼠标移到要截取的位置…")
            self.timer.start(DELAY_MS)
        else:
            self.advance()

    def advance(self):
        if not self.busy:
            return
        try:
            if not platform.permitted():
                raise CaptureError("缺少屏幕录制权限，请授权后重新打开截问。")
            if self.target is None:
                self.target = Target.at(QCursor.pos())
                if (
                    self.window.isVisible()
                    and not self.window.isMinimized()
                    and self.window.frameGeometry().intersects(self.target.rect)
                ):
                    self.window.showMinimized()
                self.outline.place(self.target.screen, self.target.rect)
                self.timer.start(FRAME_MS)
            elif self.outline.isVisible():
                self.outline.hide()
                self.timer.start(SETTLE_MS)
            else:
                if (
                    self.window.isVisible()
                    and not self.window.isMinimized()
                    and self.window.frameGeometry().intersects(self.target.rect)
                ):
                    raise CaptureError("选区被截问窗口遮挡，请最小化后重试。")
                image = self.target.grab()
                self.window.show_crop(image, self.target)
                self.previous_screen = self.target.screen
                if self.manual:
                    self.window.showNormal()
                self.preview.present(self.target.screen, image)
                self.finish()
                self.refresh()
        except (CaptureError, RuntimeError) as exc:
            self.finish()
            self.window.showNormal()
            self.refresh()
            self.window.status(
                str(exc)
                if isinstance(exc, CaptureError)
                else "无法读取当前屏幕，请检查显示器和权限后重试。",
                True,
            )

    def finish(self):
        self.timer.stop()
        self.outline.hide()
        self.target = None
        self.busy = False
        self.window.capture.setEnabled(True)

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        self.finish()
        self.clear()
        self.hotkeys.close()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SnapAsk")
    app.setApplicationDisplayName("截问")
    controller = Controller()
    app.setWindowIcon(controller.window.windowIcon())
    controller.window.show()
    app.aboutToQuit.connect(controller.stop)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
