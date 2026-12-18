"""An explicit Apply is the only way to write preferences."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QDialog,
    QFormLayout,
    QKeySequenceEdit,
    QSpinBox,
    QVBoxLayout,
)

from snapask.settings import ACTIONS, Preferences
from snapask.ui.theme import Action, Appearance, label, row, rule


def spin(low, high, unit):
    field = QSpinBox()
    field.setRange(low, high)
    field.setSuffix(unit)
    field.setMinimumWidth(102)
    return field


class Options(QDialog):
    def __init__(self, parent, settings, apply):
        super().__init__(parent)
        self.setWindowTitle("截图设置")
        self.setMinimumWidth(456)
        self.apply = apply
        self.appearance = Appearance(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)
        layout.addWidget(label("自由框选", "heading"))
        self.quick = QCheckBox("松开鼠标直接预览，跳过工具栏且不复制")
        layout.addWidget(self.quick)
        layout.addWidget(rule())
        layout.addWidget(label("固定区域", "heading"))
        screens = QApplication.screens()
        self.w = spin(100, max(settings.width, 800, *(s.size().width() for s in screens)), " px")
        self.h = spin(100, max(settings.height, 300, *(s.size().height() for s in screens)), " px")
        self.delay = spin(0, 3000, " 毫秒")
        self.delay.setSingleStep(100)
        self.width_px = spin(1, 6, " px")
        self.color = Action("选取颜色", "alternate")
        self.color.clicked.connect(self.pick_color)
        form = QFormLayout()
        form.setSpacing(10)
        form.setHorizontalSpacing(28)
        form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.addRow(label("宽度与高度"), row(self.w, label("×"), self.h, None))
        form.addRow(label("边框颜色与粗细"), row(self.color, self.width_px, None))
        form.addRow(label("快捷键截图延时"), row(self.delay, None))
        for i in range(form.rowCount()):
            form.itemAt(i, QFormLayout.LabelRole).widget().setMinimumWidth(106)
        layout.addLayout(form)
        self.follow = QCheckBox("让固定区域边框跟随鼠标")
        layout.addWidget(self.follow)
        layout.addWidget(rule())
        layout.addWidget(label("全局快捷键", "heading"))
        layout.addWidget(label("点按快捷键后，输入新的组合键。", "note"))
        keys = QFormLayout()
        keys.setSpacing(8)
        keys.setHorizontalSpacing(28)
        keys.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        keys.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.editors = {}
        for name, title in ACTIONS.items():
            field = QKeySequenceEdit()
            field.setMaximumSequenceLength(1)
            self.editors[name] = field
            keys.addRow(label(title), field)
        layout.addLayout(keys)
        self.error = label("", "note")
        self.error.setWordWrap(True)
        self.error.setObjectName("warning")
        self.error.hide()
        layout.addWidget(self.error)
        layout.addWidget(rule())
        defaults = Action("恢复默认", "settings", "retry")
        defaults.clicked.connect(lambda: self.load(Preferences()))
        cancel = Action("取消")
        cancel.clicked.connect(self.reject)
        save = Action("保存设置", "capture")
        save.clicked.connect(self.save)
        layout.addLayout(row(defaults, None, cancel, save))
        self.load(settings)

    def record(self, shortcut):
        # Existing global shortcuts arrive via the OS instead of the Qt input.
        focus = QApplication.focusWidget()
        for editor in self.editors.values():
            if editor is focus or (focus and editor.isAncestorOf(focus)):
                editor.setKeySequence(QKeySequence(shortcut))
                break

    def set_color(self, color):
        self.hex = color
        self.color.setText(color.upper())
        swatch = QPixmap(16, 16)
        swatch.fill(QColor(color))
        self.color.setIcon(QIcon(swatch))

    def pick_color(self):
        color = QColorDialog.getColor(QColor(self.hex), self, "预览边框颜色")
        if color.isValid():
            self.set_color(color.name())

    def load(self, settings):
        self.w.setValue(settings.width)
        self.h.setValue(settings.height)
        self.delay.setValue(settings.delay)
        self.width_px.setValue(settings.thickness)
        self.set_color(settings.color)
        self.quick.setChecked(settings.quick)
        self.follow.setChecked(settings.follow)
        for action, editor in self.editors.items():
            editor.setKeySequence(QKeySequence(getattr(settings, action)))
        self.error.clear()
        self.error.hide()

    def save(self):
        values = {name: field.keySequence().toString() for name, field in self.editors.items()}
        try:
            self.apply(
                Preferences(
                    width=self.w.value(),
                    height=self.h.value(),
                    thickness=self.width_px.value(),
                    color=self.hex,
                    delay=self.delay.value(),
                    quick=self.quick.isChecked(),
                    follow=self.follow.isChecked(),
                    **values,
                )
            )
        except (ValueError, OSError) as error:
            self.error.setText(str(error))
            self.error.show()
        else:
            self.accept()
