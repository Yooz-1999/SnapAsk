"""Screenshot workflow. Only explicit AI actions can send the current committed crop."""

import sys

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from snapask import images, platform
from snapask.capture import CaptureError, Target, crop_frame
from snapask.client import ChatClient
from snapask.model import Model
from snapask.profiles import Profiles
from snapask.prompts import DEFAULT_MODE, Prompts
from snapask.settings import Bindings, display_key, read_settings
from snapask.ui.answer import Answer
from snapask.ui.model_options import ModelOptions
from snapask.ui.options import Options
from snapask.ui.prompt_options import PromptOptions
from snapask.ui.selector import Selector
from snapask.ui.tray import Tray
from snapask.ui.windows import Outline, Preview, Window

FRAME_MS = 450
SETTLE_MS = 120
DELAY_MS = 3000


class Controller(QObject):
    action = Signal(str)

    def __init__(self):
        super().__init__()
        self.window = Window()
        self.outline = Outline()
        self.preview = Preview(self.window.toggle)
        self.selector = Selector()
        self.prompts = Prompts.load()
        self.retry_prompt = None
        self.window.mode.populate(self.prompts)
        self.window.mode.currentIndexChanged.connect(self.mode_changed)
        self.window.prompt_btn.clicked.connect(self.prompt_options)
        self.profiles = Profiles.load()
        self.model = self.profiles.current()
        self.client = ChatClient(self)
        self.answer = Answer()
        self.window.model_btn.clicked.connect(self.model_options)
        self.window.ai_btn.clicked.connect(self.ask)
        self.answer.stop_btn.clicked.connect(self.client.cancel)
        self.answer.retry.clicked.connect(self.retry_answer)
        self.answer.visibility.connect(self.answer_visible)
        self.client.updated.connect(self.answer.append)
        self.client.ended.connect(self.answered)
        self.update_model()
        self.preview.setWindowTitle("SnapAsk Preview")
        self.outline.setWindowTitle("SnapAsk Selection")
        self.tray = None
        self.window.capture.clicked.connect(self.delayed)
        self.window.select.clicked.connect(self.select)
        self.window.fixed.clicked.connect(self.trigger)
        self.window.toggle.clicked.connect(self.toggle)
        self.window.reset.clicked.connect(self.clear)
        self.window.copy_btn.clicked.connect(self.copy)
        self.window.save_btn.clicked.connect(self.save)
        self.window.paste_btn.clicked.connect(self.paste)
        self.window.permission.clicked.connect(self.authorize)
        self.window.options.clicked.connect(self.options)
        self.selector.accepted.connect(self.commit_selection)
        self.selector.cancelled.connect(self.cancel)
        QShortcut(QKeySequence.Copy, self.window, activated=self.copy)
        QShortcut(QKeySequence.Save, self.window, activated=self.save)
        QShortcut(QKeySequence.Paste, self.window, activated=self.paste)
        QShortcut(QKeySequence.Quit, self.window, activated=QApplication.quit)
        # Return from the OS keyboard handler before interacting with Qt.
        self.action.connect(self.dispatch, Qt.QueuedConnection)
        self.settings = read_settings()
        self.keys = Bindings(platform.native_hotkeys(), self.settings, self.action.emit)
        self.timer = QTimer(self, singleShot=True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        self.follow_timer = QTimer(self, interval=35)
        self.follow_timer.timeout.connect(self.follow)
        self.phase = "idle"
        self.stopped = False
        self.manual = False
        self.target = None
        self.previous_screen = None
        self.origin_pid = None
        self.asked = False
        self.allowed = platform.permitted()
        self.window.installEventFilter(self)
        QApplication.instance().screenRemoved.connect(self.screen_removed)
        self.configure()

    @property
    def busy(self):
        return self.phase != "idle"

    def dispatch(self, name):
        if self.stopped or self.busy:
            return
        modal = QApplication.activeModalWidget()
        if modal:
            if isinstance(modal, Options):
                modal.record(getattr(self.settings, name))
            return
        {
            "select": self.select,
            "capture": self.trigger,
            "toggle": self.toggle,
            "paste": self.paste,
        }[name]()

    def enable_tray(self):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = Tray(self)
            QApplication.instance().setQuitOnLastWindowClosed(False)

    def eventFilter(self, watched, event):
        if watched is self.window:
            if event.type() == QEvent.Close and not self.stopped:
                if self.tray is not None and self.tray.isVisible():
                    event.ignore()
                    self.window.hide()
                    return True
                self.stop()
            elif (
                event.type() == QEvent.WindowActivate
                and not self.busy
                and self.allowed != platform.permitted()
            ):
                self.refresh()
        return False

    def restore(self):
        if self.phase == "saving":
            return
        if self.busy:
            self.cancel()
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def options(self):
        if self.busy or QApplication.activeModalWidget():
            return
        self.restore()
        self.outline.hide()
        dialog = Options(self.window, self.settings, self.apply_settings)
        dialog.exec()
        dialog.deleteLater()

    def prompt_options(self):
        if self.busy or self.stopped or QApplication.activeModalWidget():
            return
        self.restore()
        self.outline.hide()
        self.preview.hide()
        self.answer.hide()
        dialog = PromptOptions(self.window, self.prompts)
        if dialog.exec():
            self.prompt_changed()
        dialog.deleteLater()

    def mode_changed(self):
        self.switch_prompt(self.window.mode.currentData())

    def switch_prompt(self, uid):
        if (
            self.busy
            or self.stopped
            or QApplication.activeModalWidget()
            or uid not in self.prompts.items
        ):
            self.window.mode.populate(self.prompts)
            return
        if uid == self.prompts.active:
            return
        try:
            self.prompts.save(self.prompts.items, uid)
        except (OSError, ValueError) as exc:
            self.window.mode.populate(self.prompts)
            self.report(str(exc))
        else:
            self.prompt_changed()

    def prompt_changed(self):
        self.window.mode.populate(self.prompts)
        self.retry_prompt = None
        self.answer.retry.setToolTip("使用当前模式重新识别")
        self.window.status("下次识别将使用「" + self.prompts.current.name + "」。")

    def model_options(self):
        if self.busy or self.stopped or QApplication.activeModalWidget() or self.show_running():
            return
        self.restore()
        self.outline.hide()
        self.preview.hide()
        self.answer.hide()
        dialog = ModelOptions(self.window, self.profiles)
        if dialog.exec():
            self.apply_model(self.profiles.current())
        dialog.deleteLater()

    def switch_model(self, uid, name):
        if self.stopped or self.busy or QApplication.activeModalWidget() or self.show_running():
            return
        try:
            model = self.profiles.switch(uid, name)
        except (OSError, ValueError) as exc:
            self.report(str(exc))
            return
        self.apply_model(model)

    def apply_model(self, model):
        self.model = model
        self.update_model()
        self.reset_answer()
        if self.profiles.warning:
            self.window.status(self.profiles.warning, True)
        elif model.name:
            self.window.status("已切换模型，下次识别时生效。")
        else:
            self.window.status("当前未选择模型，请在模型设置中选择配置。")

    def update_model(self):
        try:
            target = self.model.validate()
            self.window.destination.setText(
                self.window.destination.fontMetrics().elidedText(
                    f"{self.model.label} · {self.model.name}", Qt.ElideMiddle, 185
                )
            )
            tip = f"将当前图片发给 {self.model.name}\n{target}"
        except ValueError:
            self.window.destination.setText("待填写密钥" if self.model.name else "")
            tip = "请先打开模型设置，填写服务地址、模型 ID 和密钥。"
        self.window.destination.setToolTip(tip)
        self.window.ai_btn.setToolTip(tip)
        self.selector.ask.setToolTip(tip)
        self.window.model_btn.setToolTip(tip)

    def result_screen(self):
        return next(
            (s for s in QApplication.screens() if s is self.previous_screen), self.window.screen()
        )

    def answer_visible(self, visible):
        self.window.toggle.setText("隐藏悬浮窗" if visible else "显示悬浮窗")

    def show_running(self):
        if not self.client.running:
            return False
        self.answer.present(self.result_screen())
        self.answer.status.setText("正在识别，请先停止再操作。")
        return True

    def ask(self):
        self.identify(self.prompts.current)

    def retry_answer(self):
        self.identify(self.retry_prompt or self.prompts.current)

    def identify(self, prompt):
        if self.busy or self.stopped or QApplication.activeModalWidget() or self.show_running():
            return
        image = self.window.canvas.image
        if image is None:
            self.report("请先截图或导入一张图片。")
            return
        try:
            self.model.validate()
        except ValueError:
            self.model_options()
            return
        self.preview.hide()
        self.outline.hide()
        # A selection override belongs to this image only. Preserve it for a
        # retry until the user selects a different mode or commits a new crop.
        self.retry_prompt = prompt
        self.answer.retry.setToolTip(f"使用「{prompt.name}」重新识别")
        self.answer.begin(
            self.model,
            self.result_screen(),
            prompt.name,
            compact=prompt == self.prompts.items[DEFAULT_MODE],
        )
        self.window.ai_btn.setDisabled(True)
        self.client.start(self.model, prompt.text, image.toImage())

    def answered(self, error):
        self.window.ai_btn.setEnabled(True)
        self.answer.finish(self.client, error)

    def reset_answer(self):
        self.retry_prompt = None
        self.client.clear()
        self.answer.reset()

    def apply_settings(self, settings):
        self.keys.apply(settings)
        self.settings = settings
        self.configure()

    def configure(self):
        self.window.set_options(self.settings, self.keys.registered)
        self.outline.color = self.settings.color
        self.outline.thickness = self.settings.thickness
        self.outline.hide()
        self.follow_timer.stop()
        if self.settings.follow:
            self.follow_timer.start()
        self.refresh()

    def refresh(self):
        self.allowed = platform.permitted()
        self.window.permission.setVisible(not self.allowed)
        if not self.allowed:
            self.window.status("需要屏幕录制权限。授权后请重新打开截问。", True)
            return
        conflicts = self.keys.actions.keys() - self.keys.registered
        if conflicts:
            unavailable = "、".join(display_key(key) for key in sorted(conflicts))
            self.window.status(f"{unavailable} 可能被占用，请退出旧版或在截图设置中换键。", True)
        else:
            self.window.status("图片仅在本地，点击「AI 识别」才会发送。", symbol="lock")

    def authorize(self):
        if not platform.MAC:
            return
        from snapask.platform import macos

        if not platform.permitted():
            if self.asked:
                macos.open_settings()
            else:
                self.asked = True
                self.window.permission.setText("打开系统设置")
                macos.request_permission()
        self.refresh()

    def report(self, text):
        self.restore()
        self.refresh()
        self.window.status(text, True)

    def clear(self):
        self.reset_answer()
        self.preview.hide()
        self.previous_screen = None
        self.window.clear()
        self.refresh()

    def toggle(self):
        if self.busy:
            return
        if self.answer.isVisible():
            self.answer.hide()
        elif self.preview.isVisible():
            self.preview.hide()
        elif self.answer.available:
            self.answer.present(self.result_screen())
        elif self.window.canvas.image is not None:
            self.preview.present(self.result_screen(), self.window.canvas.image)

    def paste(self):
        if self.busy or QApplication.activeModalWidget() or self.show_running():
            return
        try:
            image = images.read_clipboard(QApplication.clipboard())
        except CaptureError as exc:
            self.report(str(exc))
            return
        self.present(image, "剪贴板", QApplication.screenAt(QCursor.pos()) or self.window.screen())

    def copy(self):
        image = self.window.canvas.image
        if image is not None and not self.busy:
            images.copy_image(QApplication.clipboard(), image)
            self.window.status("已复制到系统剪贴板。")
            self.preview.caption = "已复制"
            self.preview.update()

    def save(self):
        image = self.window.canvas.image
        if self.busy or image is None:
            return
        self.phase = "saving"
        self.preview.hide()
        self.outline.hide()
        try:
            path = images.pick_destination(self.window if self.window.isVisible() else None)
            if path is None:
                self.window.status("已取消保存，截图仍在内存中。")
                return
            images.save_png(image, path)
            self.window.status("已保存到 " + str(path))
        except CaptureError as exc:
            self.window.showNormal()
            self.window.status(str(exc), True)
        finally:
            self.phase = "idle"

    def cursor_target(self):
        return Target.at(QCursor.pos(), QSize(self.settings.width, self.settings.height))

    def follow(self):
        if self.busy:
            return
        if (
            QApplication.activeModalWidget()
            or self.preview.isVisible()
            or self.answer.isVisible()
            or self.window.isActiveWindow()
        ):
            self.outline.hide()
            return
        try:
            target = self.cursor_target()
            if self.outline.geometry() != target.rect or not self.outline.isVisible():
                self.outline.place(target.screen, target.rect)
        except (CaptureError, RuntimeError):
            self.outline.hide()

    def delayed(self):
        self.start(manual=True)

    def trigger(self):
        self.start()

    def select(self):
        self.start(free=True)

    def start(self, manual=False, free=False):
        if self.busy or self.stopped or QApplication.activeModalWidget() or self.show_running():
            return
        if not platform.permitted():
            self.restore()
            self.refresh()
            return
        self.manual = manual or self.window.isActiveWindow()
        if free and platform.MAC and QApplication.platformName() == "cocoa":
            from snapask.platform.macos import foreground_pid

            self.origin_pid = foreground_pid()
        self.preview.hide()
        self.answer.hide()
        self.outline.hide()
        self.window.capture.setDisabled(True)
        self.phase = "freeze" if free else "fixed"
        if manual:
            self.window.showMinimized()
            self.timer.start(DELAY_MS)
            return
        try:
            self.target = self.cursor_target()
            if (
                self.window.isVisible()
                and not self.window.isMinimized()
                and (free or self.window.frameGeometry().intersects(self.target.rect))
            ):
                if self.tray is not None:
                    self.window.hide()
                else:
                    self.window.showMinimized()
            if free or self.settings.delay:
                self.timer.start(SETTLE_MS if free else self.settings.delay)
            else:
                self.advance()
        except (CaptureError, RuntimeError) as exc:
            self.fail(exc)

    def advance(self):
        if not self.busy or self.stopped:
            return
        try:
            if not platform.permitted():
                raise CaptureError("缺少屏幕录制权限，请授权后重新打开截问。")
            if not self.target:
                self.target = self.cursor_target()
            target = self.target
            target.check()
            if self.phase == "fixed":
                self.outline.place(target.screen, target.rect)
                self.phase = "outline"
                self.timer.start(FRAME_MS)
            elif self.phase == "outline":
                self.outline.hide()
                self.phase = "crop"
                self.timer.start(SETTLE_MS)
            elif self.phase in ("crop", "freeze"):
                if (
                    self.window.isVisible()
                    and not self.window.isMinimized()
                    and (
                        self.phase == "freeze"
                        or self.window.frameGeometry().intersects(target.rect)
                    )
                ):
                    raise CaptureError("选区被截问窗口遮挡，请隐藏窗口后重试。")
                if self.phase == "freeze":
                    frame = target.freeze()
                    self.phase = "selecting"
                    self.selector.present(target, frame, self.settings, self.prompts)
                else:
                    image = target.grab()
                    self.finish()
                    self.present(image, "固定选区", target.screen)
        except (CaptureError, RuntimeError) as exc:
            self.fail(exc)

    def commit_selection(self, action):
        if self.phase != "selecting":
            return
        try:
            self.target.check()
            choice = self.selector.mode.currentData()
            rect = self.selector.rect_selected
            image = crop_frame(self.selector.frame, self.selector.rect(), rect)
            screen = self.target.screen
            self.finish()
            self.present(image, "自由框选", screen, preview=action != "ask")
        except (CaptureError, RuntimeError) as exc:
            self.fail(exc)
            return
        if action == "copy":
            self.copy()
        elif action == "save":
            self.save()
        self.restore_focus()
        if action == "ask":
            self.identify(self.prompts.items[choice])

    def restore_focus(self):
        if self.origin_pid:
            from snapask.platform.macos import return_focus

            return_focus(self.origin_pid)
            self.origin_pid = None

    def present(self, image, source, screen, preview=True):
        self.reset_answer()
        self.previous_screen = screen
        self.window.show_crop(image, source)
        if preview:
            self.preview.present(screen, image)
        self.refresh()

    def screen_removed(self, screen):
        if self.previous_screen is screen:
            self.preview.hide()
            self.answer.hide()
            self.previous_screen = None
        if self.target and self.target.screen is screen:
            self.fail(CaptureError("目标显示器已断开，请重新截图。"))

    def fail(self, exc):
        self.finish()
        self.origin_pid = None
        self.report(
            str(exc)
            if isinstance(exc, CaptureError)
            else "无法读取当前屏幕，请检查显示器和权限后重试。"
        )

    def cancel(self):
        self.finish()
        self.restore_focus()
        self.refresh()

    def finish(self):
        self.timer.stop()
        self.outline.hide()
        self.selector.release_frame()
        self.target = None
        self.phase = "idle"
        self.window.capture.setEnabled(True)
        if self.manual and not self.stopped:
            self.window.showNormal()
        self.manual = False

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        self.follow_timer.stop()
        self.finish()
        self.clear()
        self.model = Model()
        self.profiles.items.clear()
        self.keys.close()
        if self.tray is not None:
            self.tray.hide()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SnapAsk")
    app.setApplicationDisplayName("截问")
    controller = Controller()
    app.setWindowIcon(controller.window.windowIcon())
    controller.enable_tray()
    controller.window.show()
    app.aboutToQuit.connect(controller.stop)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
