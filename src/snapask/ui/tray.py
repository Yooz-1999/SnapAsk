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
        self.ask = self.menu.addAction("AI 识别最近截图", controller.ask)
        self.stop = self.menu.addAction("停止生成", controller.client.cancel)
        self.menu.aboutToShow.connect(lambda: self.update_menu(controller))
        self.menu.addSeparator()
        self.models = self.menu.addMenu("切换模型")
        self.models.aboutToShow.connect(lambda: self.update_models(controller))
        self.modes = self.menu.addMenu("回答模式")
        self.modes.aboutToShow.connect(lambda: self.update_modes(controller))
        self.menu.addAction("提示词设置…", controller.prompt_options)
        self.menu.addAction("模型设置…", controller.model_options)
        self.menu.addAction("截图设置…", controller.options)
        self.menu.addAction("退出截问", QApplication.quit)
        self.setContextMenu(self.menu)
        self.activated.connect(lambda reason: self.activate(reason, controller))
        self.update_menu(controller)
        self.show()

    def activate(self, reason, controller):
        if reason == self.ActivationReason.DoubleClick:
            QTimer.singleShot(0, controller.restore)

    def update_modes(self, controller):
        self.modes.clear()
        for uid, prompt in controller.prompts.items.items():
            action = self.modes.addAction(prompt.name.replace("&", "&&"))
            action.setCheckable(True)
            action.setChecked(uid == controller.prompts.active)
            action.triggered.connect(lambda checked=False, key=uid: controller.switch_prompt(key))

    def update_models(self, controller):
        self.models.clear()
        for uid, profile in controller.profiles.items.items():
            group = self.models.addMenu(profile.label.replace("&", "&&"))
            for name in profile.names:
                action = group.addAction(name.replace("&", "&&"))
                action.setCheckable(True)
                action.setChecked(controller.profiles.active == uid and profile.name == name)
                action.triggered.connect(
                    lambda checked=False, key=uid, model=name: controller.switch_model(key, model)
                )

    def update_menu(self, controller):
        self.modes.setEnabled(not controller.busy and not QApplication.activeModalWidget())
        self.models.setEnabled(
            bool(controller.profiles.items)
            and not controller.busy
            and not controller.client.running
        )
        for name, item in self.items.items():
            shortcut = getattr(controller.settings, name)
            suffix = display_key(shortcut) if shortcut in controller.keys.registered else "未注册"
            item.setText(f"{ACTIONS[name]}\t{suffix}")
        usable = not controller.busy and controller.window.canvas.image is not None
        self.ask.setEnabled(usable and not controller.client.running)
        self.stop.setVisible(controller.client.running)
        for item in self.image_actions:
            item.setEnabled(usable)
