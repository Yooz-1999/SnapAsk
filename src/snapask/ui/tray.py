from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from snapask.settings import ACTIONS, display_key


class Tray(QSystemTrayIcon):
    def __init__(self, controller):
        super().__init__(controller.window.windowIcon(), controller)
        self.setToolTip("SnapAsk · 截问")
        self.menu = QMenu()
        self.menu.addAction("打开截问", controller.restore)
        self.menu.addSeparator()
        self.items = {}
        for name in ACTIONS:
            self.items[name] = self.menu.addAction(
                "", lambda checked=False, key=name: controller.action.emit(key)
            )
        self.image_actions = [
            self.items["toggle"],
            self.menu.addAction("复制最近截图", controller.copy),
            self.menu.addAction("另存为…", controller.save),
            self.menu.addAction("清除最近截图", controller.clear),
        ]
        self.menu.aboutToShow.connect(lambda: self.update_menu(controller))
        self.menu.addSeparator()
        self.menu.addAction("截图设置…", controller.options)
        self.menu.addAction("退出截问", QApplication.quit)
        self.setContextMenu(self.menu)
        self.activated.connect(lambda reason: self.activate(reason, controller))
        self.update_menu(controller)
        self.show()

    def activate(self, reason, controller):
        if reason == self.ActivationReason.DoubleClick:
            QTimer.singleShot(0, controller.restore)

    def update_menu(self, controller):
        for name, item in self.items.items():
            shortcut = getattr(controller.settings, name)
            suffix = display_key(shortcut) if shortcut in controller.keys.registered else "未注册"
            item.setText(f"{ACTIONS[name]}\t{suffix}")
        usable = not controller.busy and controller.window.canvas.image is not None
        for item in self.image_actions:
            item.setEnabled(usable)
