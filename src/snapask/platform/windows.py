"""WM_HOTKEY is delivered to Qt's GUI thread even without an active window."""

from ctypes import WinDLL, wintypes
from itertools import count

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, Qt

from snapask.settings import combination

WM_HOTKEY = 0x0312
MODIFIERS = {Qt.ControlModifier: 0x0002, Qt.AltModifier: 0x0001, Qt.ShiftModifier: 0x0004}
NO_REPEAT = 0x4000
user32 = WinDLL("user32", use_last_error=True)
user32.RegisterHotKey.argtypes = [wintypes.HWND, wintypes.INT, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, wintypes.INT]
_ids = count(0x5341)


class Hotkeys(QAbstractNativeEventFilter):
    def __init__(self):
        super().__init__()
        self.callbacks = {}
        self.keys = {}
        QCoreApplication.instance().installNativeEventFilter(self)

    def register(self, shortcut, callback):
        key, mods = combination(shortcut)
        modifiers = sum(code for flag, code in MODIFIERS.items() if mods & flag)
        number = next(_ids)
        if not user32.RegisterHotKey(None, number, modifiers | NO_REPEAT, ord(key)):
            return False
        self.callbacks[number] = callback
        self.keys[shortcut] = number
        return True

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            event = wintypes.MSG.from_address(int(message))
            if event.message == WM_HOTKEY and event.wParam in self.callbacks:
                self.callbacks[event.wParam]()
                return True, 0
        return False, 0

    def unregister(self, key):
        number = self.keys.pop(key)
        user32.UnregisterHotKey(None, number)
        self.callbacks.pop(number)

    def close(self):
        QCoreApplication.instance().removeNativeEventFilter(self)
        for key in list(self.keys):
            self.unregister(key)
