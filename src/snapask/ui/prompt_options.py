"""A local prompt editor. All changes stay in the draft until Save and Use."""

import secrets

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
)

from snapask.prompts import BUILTINS, DEFAULT_MODE, Prompt, PromptError
from snapask.ui.theme import Action, Appearance, Choice, label, row, rule


class ModeChoice(Choice):
    def __init__(self, temporary=False):
        super().__init__()
        self.setAccessibleName("本次回答模式" if temporary else "回答模式")
        self.setToolTip("只对本次框选生效" if temporary else "选择回答模式，自动记住选择")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizeAdjustPolicy(Choice.AdjustToMinimumContentsLengthWithIcon)
        self.setFixedWidth(116 if temporary else 134)
        self.view().setTextElideMode(Qt.ElideRight)
        if temporary:
            self.setFocusPolicy(Qt.NoFocus)

    def populate(self, prompts):
        with QSignalBlocker(self):
            self.clear()
            for uid, prompt in prompts.items.items():
                self.addItem(prompt.name, uid)
                self.setItemData(self.count() - 1, prompt.name, Qt.ToolTipRole)
            self.setCurrentIndex(self.findData(prompts.active))


class PromptOptions(QDialog):
    def __init__(self, parent, prompts):
        super().__init__(parent)
        self.prompts = prompts
        self.draft = prompts.items.copy()
        self.uid = ""
        self.setWindowTitle("提示词设置")
        self.resize(742, 476)
        self.setMinimumSize(598, 408)
        self.appearance = Appearance(self)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(196)
        panel = QVBoxLayout(side)
        panel.setContentsMargins(12, 16, 12, 14)
        panel.setSpacing(8)
        self.list = QListWidget()
        self.list.setObjectName("config")
        self.list.setAccessibleName("回答模式列表")
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.add_btn = Action("新建提示词", "alternate", "plus")
        self.add_btn.clicked.connect(self.create)
        panel.addWidget(self.list, 1)
        panel.addWidget(self.add_btn)
        outer.addWidget(side)

        page = QVBoxLayout()
        page.setContentsMargins(22, 20, 22, 16)
        page.setSpacing(12)
        self.heading = label("", "heading")
        self.restore = Action("恢复默认", "settings", "retry")
        self.restore.clicked.connect(self.restore_default)
        self.delete_btn = Action("删除", "delete", "trash")
        self.delete_btn.clicked.connect(self.delete)
        page.addLayout(row(self.heading, None, self.restore, self.delete_btn))
        self.name = QLineEdit()
        self.name.setAccessibleName("提示词名称")
        self.name.setPlaceholderText("为这个模式取个名字")
        self.name.setMaxLength(40)
        page.addWidget(self.name)
        page.addWidget(label("提示词内容", "caption"))
        self.body = QPlainTextEdit()
        self.body.setAccessibleName("提示词内容")
        self.body.setPlaceholderText("描述希望模型如何回答，例如只翻译划线的句子。")
        self.body.setTabChangesFocus(True)
        page.addWidget(self.body, 1)
        self.privacy = label("识别时，这段文字会和截图一起发给当前模型。", "note")
        self.privacy.setWordWrap(True)
        page.addWidget(self.privacy)
        self.error = label("", "warning")
        self.error.setWordWrap(True)
        self.error.hide()
        page.addWidget(self.error)
        page.addWidget(rule())
        cancel = Action("取消")
        cancel.clicked.connect(self.reject)
        self.save_btn = Action("保存并使用", "capture")
        self.save_btn.clicked.connect(self.save)
        page.addLayout(row(None, cancel, self.save_btn))
        outer.addLayout(page, 1)

        self.rows = {}
        self.section("内置模式")
        for uid in BUILTINS:
            self.add_item(uid)
        self.section("自定义")
        for uid in self.draft:
            if uid not in BUILTINS:
                self.add_item(uid)
        self.list.currentItemChanged.connect(self.display)
        self.list.setCurrentItem(self.rows[prompts.active])
        self.name.textChanged.connect(self.edit)
        self.body.textChanged.connect(self.edit)
        if prompts.warning:
            self.warn(prompts.warning)

    def section(self, title):
        item = QListWidgetItem()
        item.setFlags(Qt.NoItemFlags)
        item.setSizeHint(self.add_btn.sizeHint())
        self.list.addItem(item)
        self.list.setItemWidget(item, label("  " + title, "note"))

    def add_item(self, uid):
        item = QListWidgetItem()
        item.setData(Qt.UserRole, uid)
        self.list.addItem(item)
        self.rows[uid] = item
        self.update_row(uid)

    def update_row(self, uid):
        item = self.rows[uid]
        name = self.draft[uid].name or "未命名"
        item.setText(("✓  " if uid == self.prompts.active else "") + name)
        item.setToolTip(name)

    def warn(self, text):
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def display(self, item):
        if not item or not item.data(Qt.UserRole):
            return
        self.uid = uid = item.data(Qt.UserRole)
        builtin = uid in BUILTINS
        prompt = self.draft[uid]
        self.heading.setText(prompt.name if builtin else "自定义提示词")
        self.name.setVisible(not builtin)
        self.delete_btn.setVisible(not builtin)
        self.restore.setVisible(builtin)
        self.restore.setEnabled(builtin and prompt != BUILTINS[uid])
        with QSignalBlocker(self.name), QSignalBlocker(self.body):
            self.name.setText(prompt.name)
            self.body.setPlainText(prompt.text)
        self.warn("")

    def edit(self):
        uid = self.uid
        self.draft[uid] = Prompt(self.name.text().strip(), self.body.toPlainText())
        self.restore.setEnabled(uid in BUILTINS and self.draft[uid] != BUILTINS[uid])
        self.update_row(uid)
        self.warn("")

    def create(self):
        uid = secrets.token_hex(12)
        self.draft[uid] = Prompt("", "")
        self.add_item(uid)
        self.list.setCurrentItem(self.rows[uid])
        self.list.scrollToItem(self.rows[uid])
        self.name.setFocus()

    def restore_default(self):
        if self.uid in BUILTINS:
            self.body.setPlainText(BUILTINS[self.uid].text)

    def delete(self):
        uid = self.uid
        if uid in BUILTINS:
            return
        if uid in self.prompts.items:
            answer = QMessageBox.question(
                self,
                "删除提示词",
                f"删除「{self.prompts.items[uid].name}」？保存后生效。",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        del self.draft[uid]
        selected = self.prompts.active if self.prompts.active in self.draft else DEFAULT_MODE
        self.list.setCurrentItem(self.rows[selected])
        self.list.takeItem(self.list.row(self.rows.pop(uid)))

    def save(self):
        try:
            self.prompts.save(self.draft, self.uid)
        except PromptError as exc:
            self.list.setCurrentItem(self.rows[exc.uid])
            self.warn(str(exc))
        except (OSError, ValueError) as exc:
            self.warn(str(exc))
        else:
            self.accept()
