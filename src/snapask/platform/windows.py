"""WM_HOTKEY is delivered to Qt's GUI thread even without an active window."""

from ctypes import WinDLL, wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication

WM_HOTKEY = 0x0312
CTRL, ALT, NO_REPEAT = 0x0002, 0x0001, 0x4000
KEYS = {"capture": (CTRL, "2"), "toggle": (CTRL | ALT, "H")}
user32 = WinDLL("user32", use_last_error=True)
user32.RegisterHotKey.argtypes = [wintypes.HWND, wintypes.INT, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, wintypes.INT]


class Hotkeys(QAbstractNativeEventFilter):
    def __init__(self):
        super().__init__()
        self.callbacks = {}
        QCoreApplication.instance().installNativeEventFilter(self)

    def register(self, action, callback):
        modifiers, key = KEYS[action]
        number = 0x5341 + len(self.callbacks)
        if not user32.RegisterHotKey(None, number, modifiers | NO_REPEAT, ord(key)):
            return False
        self.callbacks[number] = callback
        return True

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            event = wintypes.MSG.from_address(int(message))
            if event.message == WM_HOTKEY and event.wParam in self.callbacks:
                self.callbacks[event.wParam]()
                return True, 0
        return False, 0

    def close(self):
        QCoreApplication.instance().removeNativeEventFilter(self)
        for number in self.callbacks:
            user32.UnregisterHotKey(None, number)
        self.callbacks.clear()
