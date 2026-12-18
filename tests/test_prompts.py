"""Local prompt settings do not depend on a model, a credential or a network."""

import json
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QMessageBox

from snapask.prompts import BUILTINS, DEFAULT_MODE, Prompt, Prompts
from snapask.ui.prompt_options import PromptOptions


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "prompts.json"
    monkeypatch.setattr("snapask.prompts.prompt_path", lambda: path)
    return path


def editor(qtbot, book):
    dialog = PromptOptions(None, book)
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog


def test_clean_default_and_correct_mode_names(store):
    book = Prompts.load()
    assert book.current == BUILTINS[DEFAULT_MODE]
    assert [p.name for p in book.items.values()] == [
        "极简回答",
        "简短解析",
        "详细解题",
        "截图翻译",
        "提取文字",
        "代码分析",
    ]
    assert not store.exists()


def test_edit_and_restore_builtin_survives_restart(store, qtbot):
    book = Prompts.load()
    dialog = editor(qtbot, book)
    dialog.body.setPlainText("只输出图中日期。")
    dialog.list.setCurrentItem(dialog.rows["brief"])
    dialog.list.setCurrentItem(dialog.rows[DEFAULT_MODE])
    assert dialog.body.toPlainText() == "只输出图中日期。"
    dialog.save_btn.click()
    assert Prompts.load().current.text == "只输出图中日期。"
    assert json.loads(store.read_bytes())["overrides"] == {DEFAULT_MODE: "只输出图中日期。"}
    dialog = editor(qtbot, Prompts.load())
    assert dialog.restore.isEnabled()
    dialog.restore.click()
    assert dialog.body.toPlainText() == BUILTINS[DEFAULT_MODE].text
    dialog.save_btn.click()
    assert Prompts.load().current == BUILTINS[DEFAULT_MODE]
    assert json.loads(store.read_bytes())["overrides"] == {}


def test_add_rename_and_delete_custom(store, qtbot, monkeypatch):
    book = Prompts.load()
    dialog = editor(qtbot, book)
    dialog.add_btn.click()
    dialog.name.setText("我的模板")
    dialog.body.setPlainText("分行抄写原文。\n保留空格与大小写。")
    uid = dialog.uid
    dialog.save_btn.click()
    book = Prompts.load()
    assert book.active == uid and book.current.name == "我的模板"
    assert book.current.text == "分行抄写原文。\n保留空格与大小写。"
    dialog = editor(qtbot, book)
    dialog.name.setText("日期提取")
    dialog.body.setPlainText("只返回日期。")
    dialog.save_btn.click()
    assert Prompts.load().current == Prompt("日期提取", "只返回日期。")
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    dialog = editor(qtbot, book)
    dialog.delete_btn.click()
    dialog.reject()
    assert book.active == uid and Prompts.load().active == uid
    dialog = editor(qtbot, book)
    dialog.delete_btn.click()
    dialog.save_btn.click()
    assert book.active == DEFAULT_MODE and uid not in Prompts.load().items


def test_empty_custom_and_duplicate_names_do_not_replace_builtin(store, qtbot):
    book = Prompts.load()
    dialog = editor(qtbot, book)
    dialog.add_btn.click()
    uid = dialog.uid
    dialog.name.setText("极简回答")
    dialog.body.setPlainText("测试")
    dialog.save_btn.click()
    assert dialog.isVisible() and dialog.uid == uid and "重复" in dialog.error.text()
    dialog.name.setText("另一种模式")
    dialog.body.setPlainText("  ")
    dialog.save_btn.click()
    assert "内容" in dialog.error.text()
    dialog.delete_btn.click()
    assert dialog.uid == DEFAULT_MODE and not dialog.delete_btn.isVisible()
    assert not store.exists() and book.items == BUILTINS


def test_cancel_and_write_failure_leave_original_unchanged(store, qtbot, monkeypatch):
    book = Prompts.load()
    book.save(book.items, "detailed")
    before = store.read_bytes()
    dialog = editor(qtbot, book)
    dialog.list.setCurrentItem(dialog.rows["code"])
    dialog.body.setPlainText("未保存")
    monkeypatch.setattr("snapask.prompts.write_json", Mock(side_effect=OSError("只读目录")))
    dialog.save_btn.click()
    assert dialog.isVisible() and "只读" in dialog.error.text()
    dialog.reject()
    assert book.active == "detailed" and book.items == BUILTINS
    assert before == store.read_bytes()


@pytest.mark.parametrize(
    "data",
    [
        "",
        "{}",
        '{"active":"missing","overrides":{},"custom":{}}',
        '{"active":"broken","overrides":{},"custom":{"broken":{"name":123,"text":null}}}',
    ],
)
def test_missing_or_invalid_choice_defaults_to_minimal(store, data):
    store.write_text(data, encoding="utf-8")
    assert Prompts.load().current == BUILTINS[DEFAULT_MODE]
    assert store.read_text(encoding="utf-8") == data
