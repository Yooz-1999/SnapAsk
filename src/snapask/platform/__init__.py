import sys

MAC = sys.platform == "darwin"
CAPTURE_KEY = "⌥ 2" if MAC else "Ctrl + 2"
TOGGLE_KEY = "⌘ ⌥ H" if MAC else "Ctrl + Alt + H"


def native_hotkeys():
    if MAC:
        from .macos import Hotkeys
    elif sys.platform == "win32":
        from .windows import Hotkeys
    else:
        raise RuntimeError("当前版本仅支持 macOS 和 Windows")
    return Hotkeys()


def permitted():
    if MAC:
        from . import macos

        return macos.permitted()
    return True
