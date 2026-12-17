import sys

MAC = sys.platform == "darwin"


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
