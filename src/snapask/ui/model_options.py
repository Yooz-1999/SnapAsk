"""Manage independent service profiles and test them without reading the desktop."""

import re
import secrets

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from snapask.client import ChatClient
from snapask.model import TEXT_CHECK, VISION_CHECK, Model
from snapask.providers import PROTOCOLS, PROVIDERS, endpoint
from snapask.ui.model_picker import ModelPicker
from snapask.ui.theme import Action, Appearance, Choice, colors, glyph, label, row, rule

COLORS = {"红": ("#e01818", "red"), "蓝": ("#1449ef", "blue"), "绿": ("#009440", "green")}


def challenge():
    number = str(secrets.randbelow(900) + 100)
    color = secrets.choice(list(COLORS))
    image = QImage(512, 256, QImage.Format_RGB32)
    image.fill(Qt.white)
    with QPainter(image) as p:
        font = QFont("Arial")
        font.setPixelSize(112)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 18)
        p.setFont(font)
        p.setPen(QColor(COLORS[color][0]))
        p.drawText(image.rect(), Qt.AlignCenter, number)
    return image, (number, color)


def matches(answer, expected):
    number, color = expected
    names = {
        name
        for name, (_, en) in COLORS.items()
        if name in answer or re.search(rf"\b{en}\b", answer, re.IGNORECASE)
    }
    digits = re.sub(r"(?<=\d)\s+(?=\d)", "", answer)
    return names == {color} and re.findall(r"\d+", digits) == [number]


class ProfileRow(QStyledItemDelegate):
    """Name and active model stay readable even for long gateway identifiers."""

    def paint(self, painter, option, index):
        c = colors()
        bounds = option.rect.adjusted(0, 1, 0, -1)
        name, model = index.data().split("\n", 1)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if option.state & (QStyle.State_Selected | QStyle.State_MouseOver):
            painter.setPen(Qt.NoPen)
            painter.setBrush(
                QColor(c.selected if option.state & QStyle.State_Selected else c.hover)
            )
            painter.drawRoundedRect(bounds, 7, 7)
        box = bounds.adjusted(11, 6, -10, -5)
        font = QFont(option.font)
        font.setPixelSize(13)
        font.setWeight(QFont.Medium)
        painter.setFont(font)
        painter.setPen(QColor(c.text))
        title = box.adjusted(0, 0, -19, 0)
        title.setHeight(20)
        painter.drawText(
            title,
            Qt.AlignVCenter,
            painter.fontMetrics().elidedText(name, Qt.ElideRight, title.width()),
        )
        if index.data(Qt.UserRole + 1):
            painter.drawPixmap(box.right() - 15, box.y() + 3, glyph("check", c.text, 15))
        font.setPixelSize(12)
        font.setWeight(QFont.Normal)
        painter.setFont(font)
        painter.setPen(QColor(c.muted))
        painter.drawText(
            box.adjusted(0, 20, 0, 0),
            Qt.AlignVCenter,
            painter.fontMetrics().elidedText(model, Qt.ElideMiddle, box.width()),
        )
        painter.restore()


def column(caption, widget):
    layout = QVBoxLayout()
    layout.setSpacing(5)
    layout.addWidget(label(caption, "caption"))
    layout.addWidget(widget)
    return layout


class ModelOptions(QDialog):
    def __init__(self, parent, profiles):
        super().__init__(parent)
        self.profiles = profiles
        self.drafts = {}
        self.uid = ""
        self.source = ""
        self.chosen = ()
        self.setWindowTitle("模型设置")
        self.appearance = Appearance(self)
        self.resize(800 if profiles.items else 588, 628)
        self.setMinimumSize(705 if profiles.items else 510, 455)
        self.client = ChatClient(self)
        self.client.ended.connect(self.test_ended)
        self.finished.connect(lambda _: self.client.cancel())
        self.expected = None

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(212)
        panel = QVBoxLayout(side)
        panel.setContentsMargins(14, 22, 14, 17)
        panel.setSpacing(12)
        self.add_btn = Action("添加", "settings", "plus", tip="添加配置")
        self.add_btn.clicked.connect(lambda: self.open_profile(""))
        panel.addLayout(row(label("  我的配置", "heading"), None, self.add_btn))
        self.saved = QListWidget()
        self.saved.setObjectName("config")
        self.saved.setItemDelegate(ProfileRow(self.saved))
        self.saved.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.saved.setTextElideMode(Qt.ElideRight)
        panel.addWidget(self.saved, 1)
        for uid, m in profiles.items.items():
            item = QListWidgetItem(f"{m.label}\n{m.name}")
            item.setData(Qt.UserRole + 1, uid == profiles.active)
            item.setSizeHint(QSize(0, 55))
            item.setToolTip(f"{m.label}  ·  {m.name}")
            item.setData(Qt.UserRole, uid)
            self.saved.addItem(item)
        self.saved.itemSelectionChanged.connect(self.pick_profile)
        self.empty = label("可从托盘菜单切换模型", "note")
        panel.addWidget(self.empty)
        side.setVisible(bool(profiles.items))
        outer.addWidget(side)

        form = QVBoxLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(0)
        outer.addLayout(form, 1)
        scroll = self.scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page = QWidget()
        page.setObjectName("page")
        scroll.setWidget(page)
        form.addWidget(scroll, 1)
        body = QVBoxLayout(page)
        body.setContentsMargins(24, 22, 24, 12)
        body.setSpacing(14)
        self.edit_heading = label("", "heading")
        body.addWidget(self.edit_heading)
        self.tabs = QFrame()
        self.tabs.setObjectName("tabs")
        strip = QHBoxLayout(self.tabs)
        strip.setContentsMargins(4, 4, 4, 4)
        strip.setSpacing(4)
        self.group = QButtonGroup(self)
        self.modes = {}
        self.last_provider = {}
        for group in dict.fromkeys(p.group for p in PROVIDERS.values()):
            tab = Action(group, "tab")
            tab.setCheckable(True)
            tab.clicked.connect(lambda checked=False, g=group: self.change_group(g))
            self.modes[group] = tab
            self.group.addButton(tab)
            strip.addWidget(tab, 1)
        body.addWidget(self.tabs)
        self.hint = label("", "note")
        self.hint.setWordWrap(True)
        body.addWidget(self.hint)
        self.provider = Choice()
        self.provider.currentIndexChanged.connect(self.provider_changed)
        self.title = QLineEdit()
        self.title.setMaxLength(50)
        self.protocol = Choice()
        for key, name in PROTOCOLS.items():
            self.protocol.addItem(name, key)
        self.protocol.currentIndexChanged.connect(self.reset_result)
        self.provider_box = QWidget()
        self.provider_box.setLayout(column("提供商", self.provider))
        self.provider_box.layout().setContentsMargins(0, 0, 0, 0)
        self.protocol_box = QWidget()
        self.protocol_box.setLayout(column("接口协议", self.protocol))
        self.protocol_box.layout().setContentsMargins(0, 0, 0, 0)
        fields = QHBoxLayout()
        fields.addWidget(self.provider_box, 1)
        fields.addWidget(self.protocol_box, 1)
        fields.addLayout(column("配置名称", self.title), 1)
        body.addLayout(fields)

        self.address = QLineEdit()
        self.address.setPlaceholderText("https://gateway.example/v1  或  http://localhost:11434/v1")
        self.address.textChanged.connect(self.address_changed)
        self.address_box = QWidget()
        self.address_box.setLayout(column("API 地址", self.address))
        self.address_box.layout().setContentsMargins(0, 0, 0, 0)
        body.addWidget(self.address_box)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.textChanged.connect(self.reset_result)
        self.reveal = Action("", "icon", "eye", tip="显示密钥")
        self.reveal.setCheckable(True)
        self.reveal.toggled.connect(self.reveal_key)
        key_layout = QVBoxLayout()
        key_layout.setSpacing(5)
        key_layout.addWidget(label("API Key", "caption"))
        key_layout.addLayout(row(self.key, self.reveal))
        body.addLayout(key_layout)
        self.remember = QCheckBox("用系统凭据记住密钥")
        self.remember.setToolTip(
            "不勾选时，密钥只在本次运行中保留。取消勾选并保存会删除原有系统凭据。"
        )
        self.stream = QCheckBox("流式输出")
        self.stream.toggled.connect(self.reset_result)
        body.addLayout(row(self.remember, None, self.stream))
        body.addWidget(rule())
        self.combo = Choice()
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(QComboBox.NoInsert)
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setCompleter(None)
        self.name = self.combo.lineEdit()
        self.name.setPlaceholderText("选择或输入模型 ID")
        self.name.textChanged.connect(self.reset_result)
        self.fetch_btn = Action("获取可用模型", "alternate", "retry")
        self.fetch_btn.clicked.connect(self.discover)
        self.manage_btn = Action("管理列表", "settings", "plus")
        self.manage_btn.clicked.connect(lambda: self.choose_models(()))
        model_layout = QVBoxLayout()
        model_layout.setSpacing(5)
        model_layout.addLayout(row(label("当前模型", "caption"), None, self.manage_btn))
        model_actions = row(self.combo, self.fetch_btn)
        model_actions.setStretch(0, 1)
        model_layout.addLayout(model_actions)
        body.addLayout(model_layout)
        self.target = QLineEdit()
        self.target.setReadOnly(True)
        self.target.setObjectName("destination")
        self.target.setAccessibleName("请求地址")
        self.target.setAttribute(Qt.WA_MacShowFocusRect, False)
        body.addWidget(self.target)
        body.addWidget(rule())
        self.connect_btn = Action("测试连接", "alternate")
        self.vision_btn = Action("测试看图", "alternate")
        self.connect_btn.clicked.connect(lambda: self.test(False))
        self.vision_btn.clicked.connect(lambda: self.test(True))
        self.stop_btn = Action("停止", "delete", "stop")
        self.stop_btn.clicked.connect(self.client.cancel)
        self.stop_btn.hide()
        body.addLayout(row(self.connect_btn, self.vision_btn, None, self.stop_btn))
        self.test_help = label("测试只发送文字或随机数字图，可能消耗模型额度。", "note")
        self.test_help.setWordWrap(True)
        body.addWidget(self.test_help)
        self.sample = label("")
        self.sample.hide()
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.result_box = QWidget()
        self.result_box.setFixedHeight(74)
        result = row(self.sample, self.report)
        result.setContentsMargins(0, 0, 0, 0)
        self.result_box.setLayout(result)
        self.result_box.hide()
        body.addWidget(self.result_box)
        self.report.textChanged.connect(self.show_results)
        scroll.verticalScrollBar().rangeChanged.connect(self.keep_results_visible)
        body.addStretch()

        self.notice = label("", "note")
        self.notice.setWordWrap(True)
        self.notice.setMinimumWidth(1)
        self.delete_btn = Action("删除配置", "delete", "trash")
        self.delete_btn.clicked.connect(self.delete)
        self.save_btn = Action("保存并使用", "capture")
        self.save_btn.clicked.connect(self.save)
        cancel = Action("取消")
        cancel.clicked.connect(self.reject)
        form.addWidget(rule())
        footer = QVBoxLayout()
        footer.setContentsMargins(20, 10, 20, 13)
        footer.setSpacing(6)
        footer.addWidget(self.notice)
        footer.addLayout(row(self.delete_btn, None, cancel, self.save_btn))
        form.addLayout(footer)
        self.fields = [
            self.tabs,
            self.saved,
            self.add_btn,
            self.delete_btn,
            self.provider,
            self.protocol,
            self.title,
            self.address,
            self.key,
            self.stream,
            self.remember,
            self.save_btn,
            self.fetch_btn,
            self.manage_btn,
            self.combo,
            self.connect_btn,
            self.vision_btn,
        ]
        if profiles.active:
            self.saved.setCurrentRow(list(profiles.items).index(profiles.active))
        else:
            self.open_profile("")
        if profiles.warning:
            self.message(profiles.warning, True)

    def keep_results_visible(self):
        if self.result_box.isVisible():
            self.scroll.ensureWidgetVisible(self.result_box, 0, 12)

    def show_results(self):
        visible = not self.report.document().isEmpty()
        self.test_help.setVisible(not visible)
        self.result_box.setVisible(visible)
        if visible:
            QTimer.singleShot(0, self.keep_results_visible)

    def message(self, text="", error=False):
        self.notice.setToolTip(text)
        if not error:
            text = self.notice.fontMetrics().elidedText(
                text, Qt.ElideMiddle, max(374, self.scroll.viewport().width() - 42)
            )
        self.notice.setText(text)
        self.notice.setObjectName("warning" if error else "note")
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.notice.setVisible(bool(text))

    def reveal_key(self, checked):
        self.key.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password)
        self.reveal.symbol = "eye-off" if checked else "eye"
        self.reveal.update_icon()
        self.reveal.setToolTip("隐藏密钥" if checked else "显示密钥")
        self.reveal.setAccessibleName(self.reveal.toolTip())

    def pick_profile(self):
        selected = self.saved.selectedItems()
        if selected:
            self.open_profile(selected[0].data(Qt.UserRole))

    def save_draft(self):
        if self.source:
            self.drafts[(self.uid, self.source)] = (self.config(), self.chosen)

    def open_profile(self, uid):
        self.save_draft()
        self.uid = uid
        self.source = ""
        if not uid:
            with QSignalBlocker(self.saved):
                self.saved.setCurrentRow(-1)
            self.key.setFocus()
        self.tabs.setVisible(not uid)
        self.delete_btn.setVisible(bool(uid))
        self.provider.setEnabled(not uid)
        self.hint.setVisible(not uid)
        self.add_btn.setEnabled(bool(uid))
        self.edit_heading.setVisible(bool(uid))
        if uid:
            self.edit_heading.setText("编辑配置")
        self.scroll.verticalScrollBar().setValue(0)
        provider = self.profiles.items[uid].provider if uid else "deepseek"
        self.change_group(PROVIDERS[provider].group, provider)

    def change_group(self, group, provider=None):
        self.modes[group].setChecked(True)
        self.hint.setText(
            {
                "官方服务": "使用模型厂商提供的 API Key 直接连接。",
                "第三方平台": "使用聚合平台提供的密钥和模型 ID。",
                "自定义 API": "连接中转站或本机服务，选择与服务端一致的协议。",
            }[group]
        )
        with QSignalBlocker(self.provider):
            self.provider.clear()
            for id_, preset in PROVIDERS.items():
                if preset.group == group:
                    self.provider.addItem(preset.title, id_)
            provider = provider or self.last_provider.get(group)
            if provider:
                self.provider.setCurrentIndex(self.provider.findData(provider))
        self.provider_changed()

    def provider_changed(self):
        source = self.provider.currentData()
        if not source or source == self.source:
            return
        self.save_draft()
        self.source = source
        spec = PROVIDERS[source]
        self.last_provider[spec.group] = source
        draft = self.drafts.get((self.uid, source))
        error = ""
        if draft:
            model, chosen = draft
        elif self.uid:
            try:
                model = self.profiles.resolve(self.uid)
            except OSError as exc:
                model = self.profiles.items[self.uid]
                error = str(exc)
            chosen = model.names
        else:
            chosen = ()
            model = Model(
                spec.address,
                spec.suggestions[0] if spec.suggestions else "",
                protocol=spec.protocol,
                provider=source,
            )
        custom = source == "custom"
        self.provider_box.setVisible(not custom)
        self.protocol_box.setVisible(custom)
        self.address_box.setVisible(custom)
        self.title.setPlaceholderText("自定义名称，可选" if custom else spec.title)
        self.title.setText(model.title)
        self.reveal.setChecked(False)
        self.address.setText(model.address)
        self.protocol.setCurrentIndex(self.protocol.findData(model.protocol))
        self.key.setText(model.key)
        self.key.setPlaceholderText("本机服务可留空" if custom else f"填写 {spec.title} 的 API Key")
        self.remember.setChecked(model.remember)
        self.stream.setChecked(model.stream)
        self.populate(chosen, model.name)
        self.reset_result()
        if error:
            self.message(error, True)

    def populate(self, chosen, current):
        self.chosen = chosen
        with QSignalBlocker(self.name):
            self.combo.clear()
            self.combo.addItems(list(chosen or PROVIDERS[self.source].suggestions))
            self.combo.setCurrentText(current)
        self.manage_btn.symbol = "options" if chosen else "plus"
        self.manage_btn.update_icon()
        self.manage_btn.setText(f"管理模型 ({len(chosen)})" if chosen else "添加模型")
        self.reset_result()

    def config(self):
        current = self.name.text().strip()
        return Model(
            self.address.text().strip(),
            current,
            self.key.text().strip(),
            self.stream.isChecked(),
            self.protocol.currentData(),
            self.source,
            self.title.text().strip(),
            tuple(n for n in self.chosen if n != current),
            self.remember.isChecked(),
        )

    def reset_result(self):
        if not self.source:
            return
        self.sample.hide()
        self.report.clear()
        self.message()
        model = self.config()
        try:
            target = endpoint(model.address, model.protocol, model.name, model.stream)
            text = (
                f"{PROTOCOLS[model.protocol]}    {target}"
                if self.source != "custom"
                else f"请求地址  {target}"
            )
        except ValueError as exc:
            text = str(exc)
        self.target.setText(text)
        self.target.setCursorPosition(0)
        self.target.setToolTip(text)

    def address_changed(self):
        self.reset_result()
        if self.key.text():
            self.key.setText("")
            self.key.setPlaceholderText("地址已修改，请填写对应的密钥")
        self.remember.setChecked(False)

    def pending(self, busy):
        for item in self.fields:
            item.setDisabled(busy)
        self.provider.setDisabled(busy or bool(self.uid))
        self.add_btn.setDisabled(busy or not self.uid)
        self.stop_btn.setVisible(busy)

    def discover(self):
        if self.client.running:
            return
        self.reset_result()
        try:
            self.client.discover(self.config())
        except ValueError as exc:
            self.message(str(exc), True)
            return
        self.pending(True)
        self.report.setPlainText("正在获取模型列表…")

    def choose_models(self, options):
        current = self.name.text().strip()
        chosen = self.chosen
        if current and current not in chosen and (not options or current in options or self.uid):
            chosen = (current, *chosen)
        dialog = ModelPicker(self, options or PROVIDERS[self.source].suggestions, chosen)
        if dialog.exec():
            selected = dialog.selected()
            self.populate(selected, current if current in selected else selected[0])
        dialog.deleteLater()

    def test(self, vision):
        if self.client.running:
            return
        self.reset_result()
        config = self.config()
        try:
            config.validate()
        except ValueError as error:
            self.message(str(error), True)
            return
        self.expected = image = None
        if vision:
            image, self.expected = challenge()
            self.sample.setPixmap(
                QPixmap.fromImage(image).scaledToWidth(96, Qt.SmoothTransformation)
            )
            self.sample.show()
        self.pending(True)
        self.report.setPlainText("正在测试看图…" if vision else "正在测试文字连接…")
        self.client.start(config, VISION_CHECK if vision else TEXT_CHECK, image)

    def test_ended(self, error):
        self.pending(False)
        if self.client.listing:
            self.report.clear()
            if error:
                self.message(error if error == "已停止" else error + " 也可手动输入模型 ID。", True)
            else:
                self.choose_models(self.client.candidates)
            return
        result = self.client.result
        if error:
            title = error
        elif self.expected is None:
            title = "文字连接成功，尚未验证看图能力。"
        elif matches(result.text, self.expected):
            title = "看图正确，数字和颜色都匹配。"
        else:
            title = f"本次未匹配，正确结果为{self.expected[1]}色 {self.expected[0]}。"
        self.report.setPlainText(f"{title}  {self.client.elapsed:.2f} 秒\n{result.text}")
        self.message(f"请求模型  {self.name.text()}    返回模型  {result.model or '未提供'}")
        result.text = ""

    def save(self):
        try:
            self.profiles.save(self.uid, self.config())
        except (OSError, ValueError) as error:
            self.message(str(error), True)
        else:
            self.accept()

    def delete(self):
        name = self.profiles.items[self.uid].label
        confirm = QMessageBox.question(
            self,
            "删除配置",
            f"删除「{name}」及其保存的密钥？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm == QMessageBox.Yes:
            try:
                self.profiles.delete(self.uid)
            except OSError as exc:
                self.message(str(exc), True)
            else:
                self.accept()
