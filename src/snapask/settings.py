"""Only non-image preferences are persisted, and only on an explicit save."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, QStandardPaths, Qt
from PySide6.QtGui import QColor, QKeySequence

from snapask.platform import MAC

ACTIONS = {
    "select": "自由框选",
    "capture": "固定区域",
    "paste": "从剪贴板导入",
    "toggle": "显示或隐藏悬浮窗",
}
DEFAULT_KEYS = {
    "select": "Ctrl+Shift+2",
    "capture": "Alt+2" if MAC else "Ctrl+2",
    "paste": "Ctrl+Alt+V",
    "toggle": "Ctrl+Alt+H",
}


def display_key(key):
    return QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText)


def combination(text):
    seq = QKeySequence(text)
    if seq.count() != 1 or seq.toString() != text:
        raise ValueError("请输入一组有效的快捷键。")
    combo = seq[0]
    key, mods = int(combo.key()), combo.keyboardModifiers()
    required = Qt.ControlModifier | Qt.AltModifier
    if MAC:
        required |= Qt.MetaModifier
    allowed = required | Qt.ShiftModifier
    # Qt flags invert differently on Windows. Only invert the numeric mask.
    if (
        not (48 <= key <= 57 or 65 <= key <= 90)
        or not (mods & required)
        or mods.value & ~allowed.value
    ):
        raise ValueError("请使用 Ctrl、Alt 或 Command 搭配字母或数字，可加 Shift。")
    if text in {"Ctrl+C", "Ctrl+S", "Ctrl+V", "Ctrl+X", "Ctrl+W", "Ctrl+Q", "Ctrl+A", "Ctrl+Z"}:
        raise ValueError("请保留常用编辑和退出快捷键，换一个组合。")
    return chr(key), mods


@dataclass(frozen=True)
class Preferences:
    width: int = 800
    height: int = 300
    color: str = "#3478ff"
    thickness: int = 2
    delay: int = 0
    follow: bool = False
    quick: bool = False
    select: str = DEFAULT_KEYS["select"]
    capture: str = DEFAULT_KEYS["capture"]
    paste: str = DEFAULT_KEYS["paste"]
    toggle: str = DEFAULT_KEYS["toggle"]

    def bindings(self):
        return {getattr(self, name): name for name in ACTIONS}

    def validate(self):
        for value, low, high in (
            (self.width, 100, 65535),
            (self.height, 100, 65535),
            (self.thickness, 1, 6),
            (self.delay, 0, 3000),
        ):
            if type(value) is not int or not low <= value <= high:
                raise ValueError("请检查截图尺寸、线宽和延时。")
        if not isinstance(self.color, str) or not QColor(self.color).isValid():
            raise ValueError("预览颜色无效。")
        if type(self.follow) is not bool or type(self.quick) is not bool:
            raise ValueError("设置值无效。")
        for name in ACTIONS:
            text = getattr(self, name)
            if not isinstance(text, str):
                raise TypeError("快捷键无效。")
            combination(text)
        if len(self.bindings()) != len(ACTIONS):
            raise ValueError("多个操作使用了相同的快捷键，请调整后保存。")


def settings_path():
    return Path(QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)) / "capture.json"


def read_settings():
    try:
        settings = Preferences(**json.loads(settings_path().read_text(encoding="utf-8")))
        settings.validate()
        return settings
    except (OSError, ValueError, TypeError):
        return Preferences()


def write_settings(settings):
    write_json(settings_path(), asdict(settings))


def write_json(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(values, indent=2).encode()
    output = QSaveFile(str(path))
    if (
        not output.open(QIODevice.WriteOnly)
        or output.write(data) != len(data)
        or not output.commit()
    ):
        raise OSError("无法写入本地设置。")


class Bindings:
    """Keep old registrations until the entire replacement has succeeded."""

    def __init__(self, backend, settings, dispatch):
        self.backend = backend
        self.dispatch = dispatch
        self.actions = settings.bindings()
        self.registered = set()
        for key in self.actions:
            if self.subscribe(key):
                self.registered.add(key)

    def subscribe(self, key):
        def activate():
            if key in self.actions:
                self.dispatch(self.actions[key])

        return self.backend.register(key, activate)

    def apply(self, settings):
        settings.validate()
        desired = settings.bindings()
        added = set()
        try:
            for key in desired.keys() - self.registered:
                if self.subscribe(key):
                    added.add(key)
                elif key not in self.actions:
                    raise ValueError(f"{display_key(key)} 被占用，原快捷键仍然有效。")
            write_settings(settings)
        except (ValueError, OSError):
            for key in added:
                self.backend.unregister(key)
            raise
        for key in self.registered - desired.keys():
            self.backend.unregister(key)
        self.registered = (self.registered & desired.keys()) | added
        self.actions = desired

    def close(self):
        self.actions.clear()
        self.registered.clear()
        self.backend.close()
