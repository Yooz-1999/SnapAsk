"""Layout and interaction checks using synthetic fixtures only."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from snapask.profiles import Profiles
from snapask.ui.art import landscape
from snapask.ui.model_options import ModelOptions
from snapask.ui.theme import Action
from snapask.ui.windows import Window


def test_empty_canvas_capture_and_local_preview(qtbot):
    window = Window()
    qtbot.addWidget(window)
    actions = []
    window.select.clicked.connect(lambda: actions.append("select"))
    window.toggle.clicked.connect(lambda: actions.append("toggle"))
    window.ai_btn.clicked.connect(lambda: actions.append("send"))
    window.show()
    assert window.tools.isHidden()
    qtbot.mouseClick(window.canvas, Qt.LeftButton)
    assert actions == ["select"]
    image = QPixmap(500, 200)
    image.fill(Qt.red)
    window.show_crop(image, "自由框选")
    assert window.tools.isVisible() and window.ai_btn.isVisible()
    assert window.select.objectName() == "alternate"
    qtbot.mouseClick(window.canvas, Qt.LeftButton)
    assert actions == ["select", "toggle"]
    assert window.canvas.image is image
    window.clear()
    assert window.tools.isHidden() and window.select.objectName() == "capture"
    assert all(btn.text() or btn.accessibleName() for btn in window.findChildren(Action))


def test_model_results_and_long_endpoint_fit_at_minimum_width(qtbot):
    dialog = ModelOptions(None, Profiles())
    qtbot.addWidget(dialog)
    dialog.resize(dialog.minimumSize())
    dialog.show()
    dialog.modes["自定义 API"].click()
    base = "https://gw.example/" + "path" * 60 + "/v1"
    dialog.address.setText(base)
    dialog.name.setText("vision-" * 25)
    assert dialog.result_box.isHidden()
    assert dialog.target.text().endswith(base + "/chat/completions")
    assert dialog.target.isReadOnly() and dialog.target.cursorPosition() == 0
    dialog.report.setPlainText("成功\nOK")
    dialog.message("x" * 360)
    qtbot.waitUntil(
        lambda: dialog.result_box.isVisible() and dialog.scroll.horizontalScrollBar().maximum() == 0
    )
    qtbot.waitUntil(lambda: dialog.report.verticalScrollBar().maximum() == 0)
    assert dialog.notice.toolTip() == "x" * 360
    assert dialog.rect().contains(
        dialog.save_btn.mapTo(dialog, dialog.save_btn.rect().bottomRight())
    )
    dialog.name.setText("another")
    assert dialog.result_box.isHidden() and dialog.test_help.isVisible()


def test_viewfinder_variants_are_distinct(qapp):
    light = landscape(False).toImage()
    dark = landscape(True).toImage()
    assert not light.isNull() and light.size() == dark.size() and light != dark
    assert light.pixelColor(light.rect().center()).alpha() == 255
    assert dark.pixelColor(dark.rect().center()).alpha() == 255
