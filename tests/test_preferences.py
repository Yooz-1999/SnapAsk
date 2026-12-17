from dataclasses import replace
from unittest.mock import Mock

import pytest

from snapask import settings
from snapask.settings import Bindings, Preferences


def test_preferences_and_registration_rollback(tmp_path, monkeypatch, qapp):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(settings, "settings_path", lambda: path)
    old = Preferences()
    proposed = replace(
        old, width=602, delay=1400, thickness=5, follow=True, quick=True, select="Alt+8"
    )
    backend = Mock()
    backend.register.return_value = True
    keys = Bindings(backend, old, Mock())
    backend.register.return_value = False
    with pytest.raises(ValueError, match="占用"):
        keys.apply(proposed)
    backend.unregister.assert_not_called()
    assert not path.exists() and keys.actions == old.bindings()
    backend.register.return_value = True
    keys.apply(proposed)
    backend.unregister.assert_called_once_with(old.select)
    assert settings.read_settings() == proposed
    assert set(keys.registered) == set(proposed.bindings())
    monkeypatch.setattr(settings, "write_settings", Mock(side_effect=OSError))
    with pytest.raises(OSError):
        keys.apply(old)
    backend.unregister.assert_called_with(old.select)
    assert keys.actions == proposed.bindings()


@pytest.mark.parametrize(
    "shortcut", ["Ctrl+C", "Ctrl+S", "Shift+5", "A", "", "Alt+2, Ctrl+3", "Ctrl+Alt+V"]
)
def test_invalid_or_duplicate_shortcut(shortcut):
    with pytest.raises(ValueError):
        Preferences(select=shortcut).validate()


def test_import_clipboard_in_isolated_backend(qapp):
    from PySide6.QtGui import QColor, QPixmap

    from snapask.images import copy_image, read_clipboard

    if qapp.platformName() != "offscreen":
        pytest.skip("keep the desktop clipboard untouched")
    source = QPixmap(33, 19)
    source.fill(QColor("#13975f"))
    clipboard = qapp.clipboard()
    copy_image(clipboard, source)
    assert read_clipboard(clipboard).toImage() == source.toImage()
    clipboard.clear()


def test_default_keys_work_with_windows_modifiers(monkeypatch):
    monkeypatch.setattr(settings, "MAC", False)
    for text in ("Ctrl+Shift+2", "Ctrl+2", "Ctrl+Alt+H", "Ctrl+Alt+V"):
        assert settings.combination(text)[0] == text[-1]


def test_dialog_records_one_shortcut_and_updates_values(qtbot):
    from PySide6.QtCore import Qt

    from snapask.ui.options import Options

    save = Mock()
    dialog = Options(None, Preferences(), save)
    qtbot.addWidget(dialog)
    dialog.show()
    key = dialog.editors["select"]
    key.setFocus()
    qtbot.keyClick(key, Qt.Key_K, modifier=Qt.AltModifier | Qt.ControlModifier)
    dialog.w.setValue(650)
    dialog.quick.setChecked(True)
    dialog.save()
    new = save.call_args.args[0]
    new.validate()
    assert new.select == "Ctrl+Alt+K" and new.width == 650 and new.quick


def test_real_file_chooser_with_png_suffix(tmp_path, qapp, monkeypatch, qtbot):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit

    from snapask.images import pick_destination

    if qapp.platformName() != "offscreen":
        pytest.skip("isolate dialog and keep user preferences unchanged")
    monkeypatch.setattr("snapask.images.QStandardPaths.writableLocation", lambda _: str(tmp_path))

    # The offscreen platform has no system file manager.
    def accept():
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, QFileDialog)
        line = dialog.findChild(QLineEdit, "fileNameEdit")
        line.selectAll()
        qtbot.keyClicks(line, "sample")
        dialog.accept()

    QTimer.singleShot(50, accept)
    assert pick_destination(None) == tmp_path / "sample.png"
    assert not list(tmp_path.iterdir())
