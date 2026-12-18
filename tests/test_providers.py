import json
from dataclasses import replace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QMessageBox

from snapask.client import ChatClient
from snapask.model import Completion, Model, ModelError
from snapask.profiles import Profiles
from snapask.providers import CHAT, GEMINI, MESSAGES, PROVIDERS, RESPONSES, endpoint, model_ids
from snapask.ui.model_options import ModelOptions
from snapask.ui.model_picker import ModelPicker


@pytest.fixture
def file(tmp_path, monkeypatch):
    path = tmp_path / "profiles.json"
    monkeypatch.setattr("snapask.profiles.model_path", lambda: path)
    return path


@pytest.fixture
def vault(monkeypatch):
    secrets = {}
    service = Mock()
    service.get_password.side_effect = lambda slot, user: secrets.get(slot)
    service.set_password.side_effect = lambda slot, user, password: secrets.update({slot: password})
    service.delete_password.side_effect = lambda slot, user: secrets.pop(slot)
    monkeypatch.setattr("snapask.profiles.native_store", lambda: service)
    return secrets


def test_legacy_and_profile_lifetime(file, vault):
    old_file = file.with_name("model.json")
    old_file.write_text(
        json.dumps(
            {"address": "https://old.test/v1", "name": "old", "stream": False, "key": "ignored"}
        )
    )
    catalog = Profiles.load()
    legacy = catalog.active
    assert catalog.current() == Model("https://old.test/v1", "old", stream=False)
    config = Model(
        "https://new.test/v1", "new", "test-secret", remember=True, alternatives=("other",)
    )
    catalog.save("", config)
    assert file.exists() and "ignored" in old_file.read_text()
    saved = catalog.active
    assert len(vault) == 1 and "test-secret" not in file.read_text()
    restored = Profiles.load()
    assert restored.current() == config
    assert restored.switch(saved, "other").key == "test-secret"
    assert Profiles.load().current().name == "other"
    with pytest.raises(ValueError):
        restored.switch(legacy, "old")
    assert restored.active == saved
    restored.delete(saved)
    assert not vault and not restored.active
    assert not Profiles.load().current().name and list(Profiles.load().items) == [legacy]


def test_credentials_are_bound_to_address_and_profile(file, vault):
    profiles = Profiles.load()
    original = Model("https://a.test/v1", "test", "private", remember=True)
    profiles.save("", original)
    first = profiles.active
    profiles.save("", replace(original, title="second", key="another"))
    assert len(vault) == 2
    info = json.loads(file.read_text())
    info["profiles"][first]["address"] = "https://unrelated.test"
    file.write_text(json.dumps(info))
    assert not Profiles.load().resolve(first).key
    profiles.save(first, replace(original, address="https://b.test", key="changed"))
    assert sorted(vault.values()) == ["another", "changed"]
    profiles.save(first, replace(original, remember=False))
    assert list(vault.values()) == ["another"]
    assert not Profiles.load().current().key
    assert profiles.current().key == "private"


def test_write_failure_and_no_plaintext_fallback(file, vault, monkeypatch):
    profiles = Profiles()
    config = Model("https://cloud.test", "id", "one", remember=True)
    profiles.save("", config)
    monkeypatch.setattr("snapask.profiles.write_json", Mock(side_effect=OSError))
    with pytest.raises(OSError):
        profiles.save(profiles.active, replace(config, key="rotated"))
    assert profiles.current() == config and list(vault.values()) == ["one"]
    monkeypatch.setattr("snapask.profiles.native_store", Mock(side_effect=RuntimeError))
    with pytest.raises(OSError, match="系统凭据"):
        profiles.save(profiles.active, replace(config, key="never-in-json"))
    assert "never-in-json" not in file.read_text()
    assert Profiles.load().current().key == ""


def test_drafts_and_secret_isolation(file, qtbot, monkeypatch):
    profiles = Profiles()
    profiles.save("", Model("https://gateway.test/v1", "a", "secret"))
    d = ModelOptions(None, profiles)
    qtbot.addWidget(d)
    d.show()
    d.add_btn.click()
    assert (
        not d.uid and d.source == "deepseek" and d.address.text() == PROVIDERS["deepseek"].address
    )
    assert not d.key.text() and d.tabs.isVisible()
    d.provider.setCurrentIndex(d.provider.findData("google"))
    d.key.setText("google-key")
    d.modes["第三方平台"].click()
    assert not d.key.text() and "siliconflow" in d.target.text()
    d.key.setText("third-key")
    d.modes["自定义 API"].click()
    assert d.address.text() == d.key.text() == ""
    d.address.setText("https://test.example/proxy/v1")
    d.key.setText("only-this-address")
    d.address.setText("https://changed.test/v1")
    assert not d.key.text()
    d.modes["官方服务"].click()
    assert d.source == "google" and d.key.text() == "google-key"
    d.save_btn.click()
    assert len(profiles.items) == 2 and profiles.current().provider == "google"
    d2 = ModelOptions(None, profiles)
    qtbot.addWidget(d2)
    assert d2.key.text() == "google-key"
    d2.saved.setCurrentRow(0)
    assert d2.key.text() == "secret" and d2.source == "custom"
    d2.address.setText("https://other.test")
    d2.reject()
    assert profiles.current().provider == "google"
    assert all(key not in file.read_text() for key in ("secret", "google-key", "third-key"))
    d3 = ModelOptions(None, profiles)
    qtbot.addWidget(d3)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    d3.delete_btn.click()
    assert not profiles.active and len(profiles.items) == 1


def test_preset_endpoint_protection_and_custom_bases():
    for provider, preset in PROVIDERS.items():
        if provider == "custom":
            continue
        config = Model(
            preset.address,
            preset.suggestions[0],
            "abc",
            provider=provider,
            protocol=preset.protocol,
        )
        assert config.validate().startswith("https://")
        with pytest.raises(ValueError):
            replace(config, address="https://wrong.example").validate()
    assert (
        endpoint("https://example.net/base/v1/responses", RESPONSES, listing=True)
        == "https://example.net/base/v1/models"
    )
    assert endpoint("https://example.net/base", MESSAGES) == "https://example.net/base/v1/messages"
    assert (
        endpoint("https://example.net/v1beta/models", GEMINI, "models/x")
        == "https://example.net/v1beta/models/x:generateContent"
    )
    with pytest.raises(ValueError):
        endpoint("https://example.net", GEMINI, "../../other")


def packet(obj):
    return ("data: " + json.dumps(obj, ensure_ascii=False) + "\r\n\r\n").encode()


@pytest.mark.parametrize(
    "proto,endpoint_tail,auth,secret",
    [
        (CHAT, "/chat/completions", "Authorization", "Bearer auth-token"),
        (RESPONSES, "/responses", "Authorization", "Bearer auth-token"),
        (MESSAGES, "/messages", "x-api-key", "auth-token"),
        (GEMINI, "/models/demo:streamGenerateContent?alt=sse", "x-goog-api-key", "auth-token"),
    ],
)
def test_protocol_roundtrip(proto, endpoint_tail, auth, secret, server, qtbot):
    model = Model(server.address + "/gateway/v1", "demo", "auth-token", protocol=proto)
    client = ChatClient(None)
    listing = {"data": [{"id": "demo"}, {"id": "demo"}]}
    if proto == GEMINI:
        listing = {
            "models": [
                {"name": "models/demo", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/skip", "supportedGenerationMethods": ["embedContent"]},
            ]
        }
    server.parts = [json.dumps(listing).encode()]
    with qtbot.waitSignal(client.ended) as end:
        client.discover(model)
    assert end.args == [""] and client.candidates == ["demo"]
    assert server.requests[0][0].split("?")[0] == "/gateway/v1/models"
    assert server.wire[0][0] == "GET" and server.wire[0][1][auth] == secret
    assert server.requests[0][2] is None
    if proto == CHAT:
        normal = {"model": "actual", "choices": [{"message": {"content": "测试"}}]}
        events = [{"model": "actual", "choices": [{"delta": {"content": "测试"}}]}]
    elif proto == MESSAGES:
        normal = {
            "model": "actual",
            "content": [{"type": "thinking", "thinking": "hide"}, {"type": "text", "text": "测试"}],
        }
        events = [
            {"type": "message_start", "message": {"model": "actual"}},
            {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "测试"}},
            {"type": "message_stop"},
        ]
    elif proto == GEMINI:
        normal = {
            "modelVersion": "actual",
            "candidates": [
                {
                    "content": {"parts": [{"thought": True, "text": "hide"}, {"text": "测试"}]},
                    "finishReason": "STOP",
                }
            ],
        }
        events = [normal]
    else:
        normal = {
            "status": "completed",
            "model": "actual",
            "output": [{"type": "message", "content": [{"type": "output_text", "text": "测试"}]}],
        }
        events = [
            {"type": "response.output_text.delta", "delta": "测试"},
            {"type": "response.completed", "response": normal},
        ]
    image = QImage(100, 60, QImage.Format_RGB32)
    image.fill(Qt.green)
    for stream in (False, True):
        server.parts = (
            [packet(obj) for obj in events] + ([b"data: [DONE]\n\n"] if proto == CHAT else [])
            if stream
            else [json.dumps(normal).encode()]
        )
        with qtbot.waitSignal(client.ended) as end:
            client.start(replace(model, stream=stream), "question", image)
        assert end.args == [""] and client.result.text == "测试" and client.result.model == "actual"
        path, _, data = server.requests[-1]
        assert path == "/gateway/v1" + (
            endpoint_tail
            if stream
            else endpoint_tail.replace("streamGenerateContent?alt=sse", "generateContent")
        )
        assert server.wire[-1][1][auth] == secret and server.wire[-1][0] == "POST"
        if auth != "Authorization":
            assert "Authorization" not in server.wire[-1][1]
        if proto == MESSAGES:
            assert server.wire[-1][1]["anthropic-version"] == "2023-06-01"
            assert data["messages"][0]["content"][1]["source"]["data"].startswith("iVBOR")
        elif proto == GEMINI:
            assert data["contents"][0]["parts"][1]["inlineData"]["data"].startswith("iVBOR")
        elif proto == RESPONSES:
            assert data["input"][0]["content"][1]["type"] == "input_image"
            assert not data["store"]
        else:
            assert data["messages"][0]["content"][1]["type"] == "image_url"
        assert "auth-token" not in json.dumps(data)
    client.deleteLater()


def test_catalog_filter_and_search(qtbot):
    assert model_ids({"models": {"alias": {"id": "canonical"}, "ignored": 1}}, CHAT) == ["alias"]
    assert model_ids(
        {
            "data": [
                {"id": "text", "architecture": {"input_modalities": ["text"]}},
                {"id": "image", "architecture": {"input_modalities": ["image", "text"]}},
            ]
        },
        CHAT,
    ) == ["image"]
    d = ModelPicker(None, ["alpha", "beta", "beta"], ["saved"])
    qtbot.addWidget(d)
    d.search.setText("BET")
    assert d.rows["saved"].isHidden() and not d.rows["beta"].isHidden()
    d.rows["beta"].setCheckState(Qt.Checked)
    d.search.setText("extra")
    d.add_btn.click()
    assert d.selected() == ("saved", "beta", "extra")


def test_discover_before_saving_then_manual_fallback(qtbot, server, file):
    profiles = Profiles()
    d = ModelOptions(None, profiles)
    qtbot.addWidget(d)
    d.show()
    d.modes["自定义 API"].click()
    d.address.setText(server.address)
    server.parts = [b'{"data":[{"id":"one"},{"id":"two"}]}']

    def review():
        dialog = QApplication.activeModalWidget()
        if not isinstance(dialog, ModelPicker):
            QTimer.singleShot(10, review)
            return
        for item in dialog.rows.values():
            item.setCheckState(Qt.Checked)
        dialog.ok.click()

    QTimer.singleShot(10, review)
    d.fetch_btn.click()
    qtbot.waitUntil(lambda: d.name.text() == "one")
    assert not file.exists() and d.chosen == ("one", "two")
    d.combo.setCurrentIndex(1)
    server.status = 404
    d.fetch_btn.click()
    qtbot.waitUntil(lambda: not d.client.running)
    assert "手动" in d.notice.text() and d.name.text() == "two"
    d.save_btn.click()
    assert profiles.current().names == ("two", "one")


@pytest.mark.parametrize(
    "proto,obj",
    [
        (RESPONSES, {"type": "response.output_text.delta", "delta": "part"}),
        (
            MESSAGES,
            {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "part"}},
        ),
        (GEMINI, {"candidates": [{"content": {"parts": [{"text": "part"}]}}]}),
    ],
)
def test_partial_stream_is_not_a_success(proto, obj):
    result = Completion(proto)
    result.feed(packet(obj))
    with pytest.raises(ModelError):
        result.finish()
    assert result.text == "part"
