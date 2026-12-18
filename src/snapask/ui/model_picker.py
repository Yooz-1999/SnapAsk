"""Review model IDs locally. Checking a result never applies a provider setting."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout

from snapask.ui.theme import Action, Appearance, label, row


class ModelPicker(QDialog):
    def __init__(self, parent, options, chosen):
        super().__init__(parent)
        self.setWindowTitle("选择模型")
        self.resize(506, 456)
        self.appearance = Appearance(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        self.count = label("", "note")
        layout.addLayout(row(label("选择模型", "heading"), None, self.count))
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索模型，或输入完整 ID 手动添加")
        self.add_btn = Action("添加", "alternate", "plus")
        self.add_btn.clicked.connect(self.add)
        self.search.returnPressed.connect(self.add)
        layout.addLayout(row(self.search, self.add_btn))
        self.list = QListWidget()
        self.list.setUniformItemSizes(True)
        layout.addWidget(self.list)
        self.rows = {}
        for name in dict.fromkeys([*chosen, *options]):
            self.insert(name, name in chosen)
        self.search.textChanged.connect(self.refresh)
        self.list.itemChanged.connect(self.refresh)
        layout.addWidget(label("选好后用「测试看图」确认能否读图。", "note"))
        self.ok = Action("更新列表", "capture")
        self.ok.clicked.connect(self.accept)
        cancel = Action("取消")
        cancel.clicked.connect(self.reject)
        layout.addLayout(row(None, cancel, self.ok))
        for btn in (self.add_btn, self.ok, cancel):
            btn.setAutoDefault(False)
        self.refresh()
        self.search.setFocus()

    def insert(self, name, selected):
        item = QListWidgetItem(name)
        item.setCheckState(Qt.Checked if selected else Qt.Unchecked)
        self.list.addItem(item)
        self.rows[name] = item

    def selected(self):
        return tuple(name for name, item in self.rows.items() if item.checkState() == Qt.Checked)

    def add(self):
        name = self.search.text().strip()
        if not name or not name.isprintable():
            return
        if name not in self.rows:
            self.insert(name, True)
        else:
            self.rows[name].setCheckState(Qt.Checked)
        self.search.clear()
        self.list.scrollToItem(self.rows[name])

    def refresh(self):
        text = self.search.text().strip().casefold()
        for name, item in self.rows.items():
            item.setHidden(text not in name.casefold())
        count = len(self.selected())
        self.count.setText(f"已选 {count} / {len(self.rows)}")
        self.ok.setEnabled(count > 0)
        self.add_btn.setEnabled(bool(text))
