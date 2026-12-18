"""Protocol, persistence and failure cases, with no external network."""

import base64
import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from snapask.images import encode_image
from snapask.model import Completion, Model, ModelError, payload
from snapask.profiles import Profiles
from snapask.providers import endpoint
from snapask.ui.model_options import ModelOptions, matches


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("https://host.test/", "https://host.test/v1/chat/completions"),
        ("https://host.test/proxy/v1/", "https://host.test/proxy/v1/chat/completions"),
        ("https://host.test/custom/chat/completions/", "https://host.test/custom/chat/completions"),
        ("http://[::1]:3000", "http://[::1]:3000/v1/chat/completions"),
        ("http://localhost:11434/v1", "http://localhost:11434/v1/chat/completions"),
    ],
)
def test_endpoint(address, expected):
    assert endpoint(address) == expected


@pytest.mark.parametrize(
    "address",
    [
        "",
        "ftp://example.net",
        "http://remote.test/v1",
        "http://localhost.example.net",
        "https://a:b@host.test",
        "https://host.test?key=abc",
        "https://host.test#secret",
        "https://no space",
        "http://127.0.0.1:0",
    ],
)
def test_unsafe_address(address):
    with pytest.raises(ValueError):
        endpoint(address)


def test_only_non_secret_settings_survive(tmp_path, monkeypatch, qtbot):
    path = tmp_path / "config" / "model.json"
    monkeypatch.setattr("snapask.profiles.model_path", lambda: path)
    config = Model("https://host.test/edge/v1", "model/a", "test-secret", False)
    assert config.key not in repr(config)
    catalog = Profiles()
    catalog.items["test"] = config
    catalog.active = "test"
    dialog = ModelOptions(None, catalog)
    qtbot.addWidget(dialog)
    assert dialog.key.displayText() != config.key
    assert config.validate() in dialog.target.text()
    dialog.save_btn.click()
    info = json.loads(path.read_bytes())["profiles"]["test"]
    assert config.key not in path.read_text() and "key" not in info
    assert info["address"] == config.address and info["stream"] is False
    saved = Profiles.load().current()
    assert saved == Model(config.address, config.name, stream=False)
    with pytest.raises(ValueError, match="API Key"):
        saved.validate()
    dialog.address.setText("https://new.test")
    assert not dialog.key.text()
    path.write_text('{"address":false}')
    assert Profiles.load().current() == Model()


def test_image_bounded_metadata_removed_and_no_mutation(qapp):
    image = QImage(4096, 1024, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    image.setText("note", "clipboard metadata")
    encoded = encode_image(image)
    decoded = QImage.fromData(base64.b64decode(encoded.split(",")[1]))
    assert decoded.size().toTuple() == (2048, 512)
    assert decoded.pixelColor(10, 10) == Qt.white
    assert not decoded.text("note")
    assert image.text("note") and image.width() == 4096


def test_payload():
    model = Model("https://example.net", "vision/demo", "test-secret")
    request = payload(model, "测试", "data:image/png;base64,abcd")
    assert model.key.encode() not in request
    assert json.loads(request) == {
        "model": model.name,
        "stream": True,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "测试"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,abcd"}},
                ],
            }
        ],
    }


def test_event_boundaries():
    stream = (
        ': ping\r\n\r\ndata: {"choices":[{"delta":{"role":"assistant"}}]}\r\n\r\n'
        'data: {"choices":[{"delta":{"content":"第一"}}],\n'
        'data: "model":"service-id"}\n\n'
        'data: {"choices":[{"delta":{"content":"段🌈"}}]}\n\n'
        'data: {"choices": [], "usage": {}}\n\ndata: [DONE]\n\n'
    ).encode()
    for step in (1, 9, len(stream)):
        result = Completion()
        for i in range(0, len(stream), step):
            result.feed(stream[i : i + step])
        result.finish()
        assert result.text == "第一段🌈" and result.model == "service-id"


@pytest.mark.parametrize(
    "raw",
    [
        b'{"choices":[]}',
        b"data: [DONE]\n\n",
        b'{"choices":[{"message":{"content":""}}]}',
        b'{"error":{"message":"do-not-echo"}}',
        b'{"choices":[null]}',
        b"data: not_json\n\n",
        b'data: {"error":{"message":"do-not-echo"}}\n\n',
        b'{"choices":[{"message":{"content":"limited"},"finish_reason":"length"}]}',
    ],
)
def test_fail_closed(raw):
    result = Completion()
    with pytest.raises(ModelError) as exc:
        result.feed(raw)
        result.finish()
    assert "do-not-echo" not in str(exc.value)


def test_validation_is_not_a_substring_match():
    assert matches("蓝色 415", ("415", "蓝"))
    assert matches("4 1 5 蓝色", ("415", "蓝"))
    assert matches("415 BLUE", ("415", "蓝"))
    for answer in ("415", "红色 415", "蓝色 4150", "蓝色 415 或 514", "蓝色或者红色 415"):
        assert not matches(answer, ("415", "蓝"))
