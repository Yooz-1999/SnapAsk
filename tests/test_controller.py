from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from snapask import main, platform
from snapask.capture import CaptureError, Target
from snapask.settings import Preferences


@pytest.fixture
def desktop(qapp, qtbot, monkeypatch, tmp_path):
    monkeypatch.setattr("snapask.prompts.prompt_path", lambda: tmp_path / "prompts.json")
    monkeypatch.setattr(main, "read_settings", Preferences)
    monkeypatch.setattr(main.Profiles, "load", main.Profiles)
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
    for window in (c.window, c.outline, c.preview, c.selector, c.answer):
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


def test_only_selected_crop_sent_and_answer_can_stop(selection_session, server, qtbot):
    import base64
    import json

    from PySide6.QtGui import QImage

    from snapask.model import Model

    c, s, frame = selection_session
    c.model = Model(server.address, "asked")
    c.update_model()
    partial = json.dumps({"model": "reported", "choices": [{"delta": {"content": "答案是"}}]})
    server.parts = [f"data: {partial}\n\n".encode(), None, b"data: [DONE]\n\n"]
    drag(qtbot, s, (101, 80), (321, 219))
    assert not server.requests
    qtbot.mouseClick(s.ask, Qt.LeftButton)
    qtbot.waitUntil(lambda: c.answer.text.toPlainText() == "答案是")
    assert not c.preview.isVisible() and c.answer.isVisible()
    assert c.client.running and c.client.result.model == "reported"
    assert c.answer.stop_btn.isVisible() and s.frame is None
    _, _, body = server.requests[0]
    image = body["messages"][0]["content"][1]["image_url"]["url"]
    decoded = QImage.fromData(base64.b64decode(image.split(",")[1]))
    expected = frame.copy(202, 160, 440, 278).toImage()
    expected.setDevicePixelRatio(1)
    assert decoded.convertToFormat(expected.format()) == expected
    c.ask()
    c.select()
    assert not c.busy and len(server.requests) == 1
    c.answer.stop_btn.click()
    assert "已停止" in c.answer.status.text()
    assert c.answer.text.toPlainText() == "答案是"
    c.toggle()
    assert not c.answer.isVisible()
    c.toggle()
    assert c.answer.isVisible()
    server.parts = [b'{"choices":[{"message":{"content":"<b>safe</b>"}}]}']
    c.answer.retry.click()
    server.release.set()
    qtbot.waitUntil(lambda: not c.client.running)
    assert c.answer.text.toPlainText() == "<b>safe</b>"
    assert len(server.requests) == 2 and server.requests[1][2] == body
    c.clear()
    assert not c.answer.isVisible() and not c.answer.text.toPlainText()
    assert not c.client.result.text


def test_fixed_and_clipboard_never_auto_send(controller, server, qtbot, monkeypatch):
    from snapask.model import Model

    c = controller
    c.model = Model(server.address, "m")
    server.parts = [b'data: {"choices":[{"delta":{"content":"first"}}]}\r\n\r\n']
    c.trigger()
    qtbot.waitUntil(lambda: not c.busy)
    assert not server.requests
    assert c.window.canvas.image is not None, c.window.info.text()
    assert (
        c.window.ai_btn.isEnabled() and not c.stopped and not main.QApplication.activeModalWidget()
    )
    c.window.ai_btn.click()
    assert c.client.running, (c.window.info.text(), c.phase)
    qtbot.waitUntil(lambda: not c.client.running)
    assert "未完成" in c.answer.status.text() and c.answer.text.toPlainText() == "first"
    clipboard_image = QPixmap(42, 77)
    clipboard_image.fill(Qt.blue)
    monkeypatch.setattr(main.images, "read_clipboard", lambda _: clipboard_image)
    c.paste()
    assert not c.answer.text.toPlainText() and not c.answer.available
    assert len(server.requests) == 1
    server.parts = [b'{"choices":[{"message":{"content":"second"}}]}']
    c.window.ai_btn.click()
    qtbot.waitUntil(lambda: not c.client.running)
    assert len(server.requests) == 2 and c.answer.text.toPlainText() == "second"
    c.stop()
    assert not c.answer.isVisible()


def test_missing_model_opens_settings_without_sending(
    controller, qtbot, server, tmp_path, monkeypatch, qapp
):
    from PySide6.QtCore import QTimer

    from snapask.model import Model

    c = controller
    c.model = Model()
    monkeypatch.setattr("snapask.profiles.model_path", lambda: tmp_path / "model.json")
    c.trigger()
    qtbot.waitUntil(lambda: not c.busy)

    def configure():
        dialog = qapp.activeModalWidget()
        dialog.modes["自定义 API"].click()
        dialog.address.setText(server.address)
        dialog.name.setText("test")
        dialog.save_btn.click()

    QTimer.singleShot(20, configure)
    c.window.ai_btn.click()
    assert c.model.name == "test" and c.window.canvas.image is not None
    assert not c.client.running and not server.requests


def test_copy_full_answer_in_isolated_clipboard(controller, qapp, server, qtbot):
    from snapask.model import Model

    if qapp.platformName() != "offscreen":
        pytest.skip("never change the real clipboard")
    c = controller
    c.model = Model(server.address, "vision")
    text = b"answer " * 1000
    server.parts = [b'{"choices":[{"message":{"content":"' + text + b'"}}]}']
    c.trigger()
    qtbot.waitUntil(lambda: not c.busy)
    c.ask()
    qtbot.waitUntil(lambda: not c.client.running)
    c.answer.copy_btn.click()
    assert qapp.clipboard().text() == text.decode()
    qapp.clipboard().clear()


def test_tray_switch_changes_real_outgoing_request(
    controller, qtbot, server, tmp_path, monkeypatch
):
    from PySide6.QtWidgets import QSystemTrayIcon

    from snapask.model import Model
    from snapask.ui.tray import Tray

    c = controller
    monkeypatch.setattr("snapask.profiles.model_path", lambda: tmp_path / "model.json")
    monkeypatch.setattr(QSystemTrayIcon, "show", lambda self: None)
    c.profiles.save(
        "",
        Model(server.address + "/a/v1", "first", "one", title="first", alternatives=("vision-a",)),
    )
    c.profiles.save("", Model(server.address + "/b/v1", "vision-b", "two", title="second"))
    c.apply_model(c.profiles.current())
    c.tray = Tray(c)
    c.trigger()
    qtbot.waitUntil(lambda: not c.busy)
    server.parts = [b'{"choices":[{"message":{"content":"ok"}}]}']
    c.ask()
    qtbot.waitUntil(lambda: not c.client.running)
    c.tray.update_models(c)
    c.tray.models.actions()[0].menu().actions()[1].trigger()
    assert not c.answer.available and c.window.canvas.image is not None
    c.ask()
    qtbot.waitUntil(lambda: not c.client.running)
    assert [(path, auth, body["model"]) for path, auth, body in server.requests] == [
        ("/b/v1/chat/completions", "Bearer two", "vision-b"),
        ("/a/v1/chat/completions", "Bearer one", "vision-a"),
    ]


def sent_text(server):
    return [body["messages"][0]["content"][0]["text"] for _, _, body in server.requests]


def test_prompt_menu_and_model_are_independent(controller, server, qtbot, monkeypatch):
    from PySide6.QtWidgets import QSystemTrayIcon

    from snapask.model import Model
    from snapask.prompts import BUILTINS, Prompts
    from snapask.ui.tray import Tray

    c = controller
    monkeypatch.setattr(QSystemTrayIcon, "show", lambda self: None)
    c.tray = Tray(c)
    model = Model(server.address + "/prefix/v1", "vision", "example-key")
    c.apply_model(model)
    c.trigger()
    qtbot.waitUntil(lambda: not c.busy)
    assert c.window.mode.currentText() == "极简回答"
    c.window.mode.setCurrentIndex(c.window.mode.findData("translate"))
    assert Prompts.load().active == "translate" and c.model == model
    c.tray.update_modes(c)
    modes = {a.text(): a for a in c.tray.modes.actions()}
    assert modes["截图翻译"].isChecked()
    modes["代码分析"].trigger()
    assert c.window.mode.currentText() == "代码分析" and Prompts.load().active == "code"
    assert not server.requests
    c.apply_model(Model(server.address, "changed"))
    assert c.prompts.active == "code"
    server.parts = [b'{"choices":[{"message":{"content":"ok"}}]}']
    c.tray.menu.aboutToShow.emit()
    assert c.tray.ask.isEnabled()
    c.tray.ask.trigger()
    qtbot.waitUntil(lambda: not c.client.running)
    assert sent_text(server) == [BUILTINS["code"].text]
    assert c.answer.mode.text() == "代码分析"
    assert server.requests[0][2]["model"] == "changed"


def test_temporary_mode_scope_retry_and_cancel(selection_session, server, qtbot):
    from snapask.model import Model
    from snapask.prompts import BUILTINS, DEFAULT_MODE, Prompts

    c, s, _ = selection_session
    c.model = Model(server.address, "example")
    server.parts = [b'{"choices":[{"message":{"content":"short"}}]}']
    drag(qtbot, s, (110, 120), (409, 250))
    assert s.mode.isVisible() and s.mode.currentText() == "极简回答"
    s.mode.setCurrentIndex(s.mode.findData("detailed"))
    assert c.prompts.active == DEFAULT_MODE and not server.requests
    s.ask.click()
    qtbot.waitUntil(lambda: not c.client.running)
    assert c.answer.mode.text() == "详细解题"
    c.answer.retry.click()
    qtbot.waitUntil(lambda: not c.client.running)
    assert sent_text(server) == [BUILTINS["detailed"].text] * 2
    assert Prompts.load().active == DEFAULT_MODE
    c.select()
    qtbot.waitUntil(s.isVisible)
    assert s.mode.currentData() == DEFAULT_MODE
    drag(qtbot, s, (20, 120), (550, 250))
    s.mode.setCurrentIndex(s.mode.findData("code"))
    qtbot.keyClick(s, Qt.Key_Escape)
    assert len(server.requests) == 2
    c.ask()
    qtbot.waitUntil(lambda: not c.client.running)
    assert sent_text(server)[-1] == BUILTINS[DEFAULT_MODE].text
    assert c.answer.height() < 200


def test_switch_while_streaming_custom_prompt_and_expansion(controller, server, qtbot):
    from snapask.model import Model
    from snapask.prompts import BUILTINS, DEFAULT_MODE, Prompt

    c = controller
    c.model = Model(server.address, "same")
    c.prompts.save({**c.prompts.items, "custom": Prompt("我的指令", "只看第一行。")}, DEFAULT_MODE)
    c.prompt_changed()
    c.trigger()
    qtbot.waitUntil(lambda: not c.busy)
    server.parts = [
        b'data: {"choices":[{"delta":{"content":"first"}}]}\n\n',
        None,
        b"data: [DONE]\n\n",
    ]
    c.ask()
    qtbot.waitUntil(lambda: c.answer.text.toPlainText() == "first")
    assert c.answer.height() < 200
    c.window.mode.setCurrentIndex(c.window.mode.findData("custom"))
    assert c.client.running and c.answer.mode.text() == "极简回答" and len(server.requests) == 1
    server.release.set()
    qtbot.waitUntil(lambda: not c.client.running)
    server.parts = [b'{"choices":[{"message":{"content":"other"}}]}']
    c.answer.retry.click()
    qtbot.waitUntil(lambda: not c.client.running)
    assert sent_text(server) == [BUILTINS[DEFAULT_MODE].text, "只看第一行。"]
    assert c.answer.mode.text() == "我的指令"
    c.switch_prompt(DEFAULT_MODE)
    server.parts = [b'{"choices":[{"message":{"content":"' + b"word " * 500 + b'"}}]}']
    c.ask()
    qtbot.waitUntil(lambda: not c.client.running)
    assert c.answer.height() >= 250 and c.answer.text.toPlainText() == "word " * 500


def test_prompt_dialog_save_and_send_custom_text(controller, server, qtbot, qapp):
    from PySide6.QtCore import QTimer

    from snapask.model import Model
    from snapask.prompts import Prompts

    c = controller
    c.model = Model(server.address, "vision")
    custom_text = "第一行保留原文。\n第二行只显示译文。"

    def configure():
        dialog = qapp.activeModalWidget()
        dialog.add_btn.click()
        dialog.name.setText("双语")
        dialog.body.setPlainText(custom_text)
        dialog.save_btn.click()

    QTimer.singleShot(30, configure)
    c.window.prompt_btn.click()
    assert c.window.mode.currentText() == "双语" and Prompts.load().current.text == custom_text
    assert not server.requests
    c.trigger()
    qtbot.waitUntil(lambda: not c.busy)
    server.parts = [b'{"choices":[{"message":{"content":"ok"}}]}']
    c.ask()
    qtbot.waitUntil(lambda: not c.client.running)
    assert sent_text(server) == [custom_text] and c.answer.mode.text() == "双语"


def test_mode_save_error_rolls_back(controller, monkeypatch):
    c = controller
    monkeypatch.setattr("snapask.prompts.write_json", Mock(side_effect=OSError("只读目录")))
    c.window.mode.setCurrentIndex(c.window.mode.findData("translate"))
    assert c.window.mode.currentText() == "极简回答"
    assert c.prompts.current.name == "极简回答" and "只读" in c.window.info.text()
