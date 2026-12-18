import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from snapask.client import ChatClient
from snapask.model import TEXT_CHECK, Model
from snapask.profiles import Profiles
from snapask.ui.model_options import ModelOptions


@pytest.fixture
def client(qapp):
    c = ChatClient(None)
    yield c
    c.cancel()
    c.deleteLater()


def test_split_network_bytes_stop_and_replace(qtbot, client, server):
    request = Model(server.address + "/gateway/v1", "user-id", "test-key")
    line = 'data: {"choices":[{"delta":{"content":"答案"}}]}\n\n'.encode()
    i = line.index("答".encode()) + 1
    server.parts = [line[:i], line[i:], None, line, b"data: [DONE]\n\n"]
    seen = []
    errors = []
    client.updated.connect(seen.append)
    client.ended.connect(errors.append)
    assert client.start(request, "1")
    assert not client.start(request, "2")
    qtbot.waitUntil(lambda: seen == ["答案"])
    assert client.running and len(server.requests) == 1
    assert server.requests[0][:2] == ("/gateway/v1/chat/completions", "Bearer test-key")
    client.cancel()
    assert errors == ["已停止"] and client.result.text == "答案"
    server.parts = [b'{"model":"actual","choices":[{"message":{"content":"next"}}]}']
    assert client.start(Model(server.address, "user-id", stream=False), "3")
    server.release.set()
    qtbot.waitUntil(lambda: not client.running)
    assert len(server.requests) == 2 and seen == ["答案", "next"] and errors == ["已停止", ""]
    assert client.result.text == "next" and client.result.model == "actual"
    assert client.first is not None and client.first <= client.elapsed
    assert server.requests[1][1] is None and not server.requests[1][2]["stream"]


def test_no_late_upload_if_cancelled_before_post(client, server, qtbot):
    image = QImage(400, 200, QImage.Format_RGB32)
    image.fill(Qt.red)
    server.parts = [b'{"choices":[{"message":{"content":"ok"}}]}']
    config = Model(server.address, "model")
    client.start(config, "old", image)
    client.cancel()
    client.start(config, "next")
    qtbot.waitUntil(lambda: not client.running)
    qtbot.wait(60)
    assert len(server.requests) == 1 and server.requests[0][2]["messages"][0]["content"] == "next"


@pytest.mark.parametrize(
    ("status", "detail", "phrase"),
    [
        (307, "", "跳转"),
        (401, "secret", "认证失败"),
        (429, "limit", "17 秒"),
        (429, "insufficient_quota", "额度"),
        (400, "unsupported image_url", "图片"),
        (503, "secret", "不可用"),
        (404, "secret", "模型 ID"),
    ],
)
def test_errors_do_not_leak_or_resend(status, detail, phrase, client, server, qtbot):
    server.status = status
    server.headers = {"Retry-After": "17", "Location": server.address + "/other"}
    server.parts = [("secret " + detail).encode()]
    with qtbot.waitSignal(client.ended, timeout=2500) as end:
        client.start(Model(server.address, "demo"), "test")
    assert phrase in end.args[0] and "secret" not in end.args[0]
    assert len(server.requests) == 1 and not client.running


def test_total_timeout(client, qtbot, server, monkeypatch):
    server.parts = [None]
    monkeypatch.setattr("snapask.client.TIMEOUT_MS", 140)
    with qtbot.waitSignal(client.ended, timeout=2500) as end:
        client.start(Model(server.address, "demo"), "test")
    assert "超时" in end.args[0] and len(server.requests) == 1 and not client.running


def test_connection_and_random_picture_are_separate(server, qtbot, monkeypatch):
    profiles = Profiles()
    profiles.items["local"] = Model(server.address, "test")
    profiles.active = "local"
    dialog = ModelOptions(None, profiles)
    qtbot.addWidget(dialog)
    dialog.show()
    server.parts = [b'{"choices":[{"message":{"content":"OK"}}]}']
    dialog.connect_btn.click()
    qtbot.waitUntil(lambda: not dialog.client.running)
    assert server.requests[0][2]["messages"][0]["content"] == TEXT_CHECK
    assert "尚未验证" in dialog.report.toPlainText()
    monkeypatch.setattr("snapask.ui.model_options.secrets.randbelow", lambda n: 634)
    monkeypatch.setattr("snapask.ui.model_options.secrets.choice", lambda items: "蓝")
    server.parts = [json.dumps({"choices": [{"message": {"content": "734 蓝色"}}]}).encode()]
    dialog.vision_btn.click()
    qtbot.waitUntil(lambda: not dialog.client.running)
    parts = server.requests[1][2]["messages"][0]["content"]
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert "734" not in parts[0]["text"] and "蓝" not in parts[0]["text"]
    assert "看图正确" in dialog.report.toPlainText()
    server.parts = [b'{"choices":[{"message":{"content":"OK"}}]}']
    dialog.vision_btn.click()
    qtbot.waitUntil(lambda: not dialog.client.running)
    assert "未匹配" in dialog.report.toPlainText()
