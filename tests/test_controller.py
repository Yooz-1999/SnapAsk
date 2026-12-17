from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from snapask import main, platform
from snapask.capture import CaptureError, Target


@pytest.fixture
def desktop(qapp, qtbot, monkeypatch):
    for constant in ("DELAY_MS", "FRAME_MS", "SETTLE_MS"):
        monkeypatch.setattr(main, constant, 140 if constant == "FRAME_MS" else 35)
    hotkeys = Mock()
    hotkeys.register.return_value = True
    monkeypatch.setattr(platform, "native_hotkeys", lambda: hotkeys)
    monkeypatch.setattr(platform, "permitted", lambda: True)
    cursor = Mock()
    cursor.pos.return_value = qapp.primaryScreen().geometry().center()
    monkeypatch.setattr(main, "QCursor", cursor)
    # Never capture real user pixels in the default test suite.
    image = QPixmap(1600, 600)
    image.fill(Qt.GlobalColor.cyan)
    grab = Mock(return_value=image)
    monkeypatch.setattr(Target, "grab", grab)
    return hotkeys, grab


@pytest.fixture
def controller(desktop, qtbot):
    c = main.Controller()
    for window in (c.window, c.outline, c.preview):
        qtbot.addWidget(window)
    yield c
    c.stop()


def test_capture_toggle_clear(controller, desktop, qtbot):
    c = controller
    c.window.hide()
    c.capture_pressed.emit()
    qtbot.waitUntil(lambda: c.outline.isVisible())
    c.trigger()  # don't queue a second capture
    assert not c.preview.isVisible()
    qtbot.waitUntil(lambda: not c.busy)
    desktop[1].assert_called_once()
    assert not c.outline.isVisible()
    assert c.preview.isVisible()
    assert not c.window.isVisible()
    assert c.preview.image is c.window.canvas.image
    flags = c.preview.windowFlags()
    for flag in (
        Qt.WindowType.WindowStaysOnTopHint,
        Qt.WindowType.WindowTransparentForInput,
        Qt.WindowType.WindowDoesNotAcceptFocus,
    ):
        assert flags & flag
    c.toggle()
    assert not c.preview.isVisible()
    c.toggle()
    assert c.preview.isVisible()
    c.preview.timer.start(10)
    qtbot.waitUntil(lambda: not c.preview.isVisible())
    assert c.window.canvas.image is not None
    c.clear()
    c.toggle()
    assert not c.preview.isVisible() and c.window.canvas.image is None


def test_permission_missing(controller, desktop, monkeypatch):
    monkeypatch.setattr(platform, "permitted", lambda: False)
    controller.trigger()
    assert not controller.window.permission.isHidden()
    assert "权限" in controller.window.info.text()
    assert not controller.busy
    desktop[1].assert_not_called()


def test_revoked_while_selecting(controller, desktop, monkeypatch, qtbot):
    controller.trigger()
    assert controller.outline.isVisible()
    monkeypatch.setattr(platform, "permitted", lambda: False)
    qtbot.waitUntil(lambda: not controller.busy)
    desktop[1].assert_not_called()
    assert not controller.outline.isVisible()
    assert "权限" in controller.window.info.text()
    monkeypatch.setattr(platform, "permitted", lambda: True)
    controller.trigger()
    qtbot.waitUntil(lambda: not controller.busy)
    assert desktop[1].call_count == 1, controller.window.info.text()


def test_failure_does_not_block_next_capture(controller, desktop, qtbot):
    desktop[1].side_effect = CaptureError("模拟断开")
    controller.trigger()
    qtbot.waitUntil(lambda: not controller.busy)
    assert controller.window.info.text() == "模拟断开"
    assert controller.window.capture.isEnabled()
    assert not controller.preview.isVisible()


def test_stop_during_countdown(controller, desktop, qtbot):
    controller.delayed()
    controller.stop()
    qtbot.wait(125)
    desktop[1].assert_not_called()
    desktop[0].close.assert_called_once()


def test_conflict_keeps_button_usable(desktop, qtbot):
    desktop[0].register.return_value = False
    c = main.Controller()
    try:
        assert "占用" in c.window.info.text()
        c.window.capture.click()
        qtbot.waitUntil(lambda: not c.busy)
        desktop[1].assert_called_once()
        assert c.preview.isVisible()
    finally:
        c.stop()
        c.window.close()
