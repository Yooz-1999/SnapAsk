from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from snapask import main, platform
from snapask.capture import CaptureError, Target
from snapask.settings import Preferences


@pytest.fixture
def desktop(qapp, qtbot, monkeypatch):
    monkeypatch.setattr(main, "read_settings", Preferences)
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
    for window in (c.window, c.outline, c.preview, c.selector):
        qtbot.addWidget(window)
    yield c
    c.stop()


def test_capture_toggle_clear(controller, desktop, qtbot):
    c = controller
    c.window.hide()
    c.action.emit("capture")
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


@pytest.fixture
def selection_session(controller, monkeypatch, qtbot, qapp):
    # The pixel pattern makes a wrong origin, a resample, or an overlaid
    # selection border show up in the final crop.
    from PySide6.QtGui import QPainter

    frame = QPixmap(qapp.primaryScreen().geometry().size() * 2)
    frame.fill(Qt.white)
    with QPainter(frame) as p:
        p.fillRect(202, 160, 440, 278, Qt.green)
        p.fillRect(210, 162, 30, 37, Qt.blue)
    frame.setDevicePixelRatio(2)
    monkeypatch.setattr(Target, "freeze", lambda _: frame)
    controller.select()
    qtbot.waitUntil(lambda: controller.selector.isVisible())
    return controller, controller.selector, frame


def drag(qtbot, selector, start, end):
    from PySide6.QtCore import QPoint

    qtbot.mousePress(selector, Qt.LeftButton, pos=QPoint(*start))
    qtbot.mouseMove(selector, QPoint(*end))
    qtbot.mouseRelease(selector, Qt.LeftButton, pos=QPoint(*end))


def test_reverse_selection_in_memory(selection_session, qtbot, monkeypatch):
    c, s, frame = selection_session
    copy = Mock()
    save = Mock()
    monkeypatch.setattr(main.images, "copy_image", copy)
    monkeypatch.setattr(main.images, "pick_destination", save)
    drag(qtbot, s, (321, 219), (101, 80))
    assert s.bar.isVisible()
    qtbot.keyClick(s, Qt.Key_Return)
    assert c.window.canvas.image.toImage() == frame.copy(202, 160, 440, 278).toImage()
    assert s.frame is None and not s.isVisible() and not c.busy
    assert s.rect_selected.isEmpty() and c.preview.isVisible()
    copy.assert_not_called()
    save.assert_not_called()


def test_escape_retains_previous(selection_session, qtbot):
    c, s, _ = selection_session
    previous = QPixmap(8, 7)
    c.window.show_crop(previous, "上次")
    drag(qtbot, s, (90, 100), (220, 200))
    qtbot.keyClick(s, Qt.Key_Escape)
    assert c.window.canvas.image is previous
    assert not s.isVisible() and s.frame is None and not c.busy


def test_toolbar_resize_move_retry(selection_session, qtbot):
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QPushButton

    c, s, _ = selection_session
    drag(qtbot, s, (95, 75), (255, 190))
    drag(qtbot, s, (155, 100), (160, 105))
    assert s.rect_selected == QRect(100, 80, 160, 115)
    drag(qtbot, s, (260, 195), (300, 210))
    assert s.rect_selected == QRect(100, 80, 200, 130)
    qtbot.mouseClick(s.bar.findChild(QPushButton, "retry"), Qt.LeftButton)
    assert not s.bar.isVisible() and s.rect_selected.isEmpty()
    qtbot.mouseClick(s, Qt.LeftButton)
    qtbot.keyClick(s, Qt.Key_Return)
    assert c.busy and s.isVisible()
    qtbot.mouseClick(s, Qt.RightButton)
    assert not c.busy and c.window.canvas.image is None


def test_quick_in_memory(selection_session, qtbot, monkeypatch):
    c, s, _ = selection_session
    s.quick = True
    copy = Mock()
    monkeypatch.setattr(main.images, "copy_image", copy)
    drag(qtbot, s, (100, 70), (201, 148))
    assert c.window.canvas.image.width() == 202
    assert not c.busy and not s.isVisible()
    copy.assert_not_called()


def test_save_selected_png(selection_session, tmp_path, qtbot, monkeypatch):
    from PySide6.QtGui import QImage

    c, s, frame = selection_session
    path = tmp_path / "测试图片.png"
    monkeypatch.setattr(main.images, "pick_destination", lambda _: path)
    drag(qtbot, s, (101, 80), (321, 219))
    qtbot.keyClick(s, Qt.Key_S, modifier=Qt.ControlModifier)
    saved = QImage(str(path))
    expected = frame.copy(202, 160, 440, 278).toImage()
    assert not saved.isNull()
    assert saved.size() == expected.size()
    assert saved.convertToFormat(expected.format()) == expected
    assert not c.busy and s.frame is None


@pytest.mark.parametrize("method", ["button", "double_click", "shortcut"])
def test_copy_selected_and_import_without_resizing(selection_session, qtbot, monkeypatch, method):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QPushButton

    c, s, frame = selection_session
    clipboard = Mock()
    monkeypatch.setattr(main.QApplication, "clipboard", lambda: clipboard)
    save = Mock()
    monkeypatch.setattr(main.images, "pick_destination", save)
    drag(qtbot, s, (101, 80), (321, 219))
    clipboard.setImage.assert_not_called()
    if method == "button":
        done = s.bar.findChild(QPushButton, "copy")
        assert done.text() == "完成并复制"
        qtbot.mouseClick(done, Qt.LeftButton)
    elif method == "double_click":
        center = QPoint(210, 140)
        qtbot.mouseClick(s, Qt.LeftButton, pos=center)
        clipboard.setImage.assert_not_called()
        qtbot.mouseDClick(s, Qt.LeftButton, pos=center)
    else:
        qtbot.keyClick(s, Qt.Key_C, modifier=Qt.ControlModifier)
    assert not c.busy and not s.isVisible() and s.frame is None
    assert c.preview.caption == "已复制" and c.preview.isVisible()
    save.assert_not_called()
    clipboard.setImage.assert_called_once()
    copied = clipboard.setImage.call_args.args[0]
    expected = frame.copy(202, 160, 440, 278).toImage()
    expected.setDevicePixelRatio(1)
    assert copied.devicePixelRatio() == 1 and copied == expected
    assert c.window.canvas.image.devicePixelRatio() == 2
    c.clear()
    assert c.window.canvas.image is None
    clipboard.image.return_value = copied
    monkeypatch.setattr(platform, "permitted", lambda: False)
    c.paste()
    previous = c.window.canvas.image
    assert previous.toImage() == copied
    clipboard.image.return_value = QImage()
    c.paste()
    assert c.window.canvas.image is previous
    assert "没有图片" in c.window.info.text()
    clipboard.setImage.assert_called_once()


def test_outside_double_click_and_preview_leave_clipboard_untouched(
    selection_session, qtbot, monkeypatch
):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QPushButton

    c, s, _ = selection_session
    copy = Mock()
    monkeypatch.setattr(main.images, "copy_image", copy)
    qtbot.mouseDClick(s, Qt.LeftButton, pos=QPoint(80, 90))
    drag(qtbot, s, (101, 80), (321, 219))
    qtbot.mouseDClick(s, Qt.LeftButton, pos=QPoint(80, 90))
    assert c.busy and s.isVisible()
    preview = s.bar.findChild(QPushButton, "preview")
    assert preview is not None
    qtbot.mouseClick(preview, Qt.LeftButton)
    assert not c.busy and c.window.canvas.image is not None
    copy.assert_not_called()


@pytest.mark.parametrize("method", ["button", "near_handle"])
def test_finish_pastes_original_pixels_in_isolated_clipboard(
    selection_session, qtbot, qapp, method
):
    from PySide6.QtWidgets import QPushButton

    if qapp.platformName() != "offscreen":
        pytest.skip("never overwrite the desktop clipboard")
    c, s, frame = selection_session
    clipboard = qapp.clipboard()
    clipboard.setText("previous")
    try:
        drag(qtbot, s, (101, 80), (321, 219))
        assert clipboard.text() == "previous"
        if method == "button":
            done = s.bar.findChild(QPushButton, "copy")
            assert done is not None
            qtbot.mouseClick(done, Qt.LeftButton)
        else:
            pos = s.rect_selected.bottomRight()
            qtbot.mouseClick(s, Qt.LeftButton, pos=pos)
            assert clipboard.text() == "previous"
            qtbot.mouseDClick(s, Qt.LeftButton, pos=pos)
        expected = frame.copy(202, 160, 440, 278).toImage()
        expected.setDevicePixelRatio(1)
        assert clipboard.image() == expected
        c.clear()
        assert clipboard.image() == expected
    finally:
        clipboard.clear()


def test_cancel_save_or_write_failure_preserves_image(controller, monkeypatch, tmp_path):
    c = controller
    previous = QPixmap(20, 17)
    previous.fill(Qt.green)
    c.window.show_crop(previous, "测试")
    for path in [None, tmp_path / "wrong.png.txt", tmp_path / "missing" / "image.png"]:
        monkeypatch.setattr(main.images, "pick_destination", Mock(return_value=path))
        c.save()
        assert c.window.canvas.image is previous
        assert not c.busy and not list(tmp_path.iterdir())


def test_display_removed_during_drag(selection_session, qtbot):
    c, s, _ = selection_session
    drag(qtbot, s, (88, 60), (180, 100))
    c.screen_removed(c.target.screen)
    assert "断开" in c.window.info.text()
    assert not c.busy and s.frame is None and not s.isVisible()
    assert c.window.canvas.image is None


def test_fixed_settings_and_follow_do_not_grab_until_requested(controller, desktop, qtbot):
    c = controller
    c.settings = Preferences(
        width=356, height=188, color="#555555", thickness=5, delay=70, follow=True
    )
    c.configure()
    c.window.hide()
    c.follow()
    assert c.outline.isVisible()
    assert c.outline.size().toTuple() == (356, 188)
    assert c.outline.color == "#555555" and c.outline.thickness == 5
    desktop[1].assert_not_called()
    c.trigger()
    assert c.timer.interval() == 70 and not c.outline.isVisible()
    qtbot.waitUntil(lambda: c.phase == "outline")
    assert c.outline.isVisible()
    qtbot.waitUntil(lambda: not c.busy)
    assert not c.outline.isVisible()
    desktop[1].assert_called_once()


def test_tray_resumes_and_keeps_memory_on_close(controller, qapp, monkeypatch):
    from PySide6.QtWidgets import QSystemTrayIcon

    from snapask.ui.tray import Tray

    c = controller
    # Create a real menu but don't install an icon on the user's desktop.
    monkeypatch.setattr(QSystemTrayIcon, "show", lambda self: None)
    monkeypatch.setattr(QSystemTrayIcon, "isVisible", lambda self: True)
    c.tray = Tray(c)
    c.window.show()
    c.window.show_crop(QPixmap(32, 16), "测试")
    c.window.close()
    assert not c.window.isVisible() and not c.stopped
    c.tray.menu.actions()[0].trigger()
    assert c.window.isVisible()
    assert c.window.canvas.image.size().toTuple() == (32, 16)
    c.stop()
    assert not c.keys.registered and c.window.canvas.image is None
