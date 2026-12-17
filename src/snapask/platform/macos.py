"""Only register the requested combinations. No keyboard or mouse event tap."""

from ctypes import (
    CDLL,
    CFUNCTYPE,
    POINTER,
    Structure,
    byref,
    c_bool,
    c_char_p,
    c_int32,
    c_uint32,
    c_ulong,
    c_void_p,
)

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

cg = CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
cg.CGPreflightScreenCaptureAccess.restype = c_bool
cg.CGRequestScreenCaptureAccess.restype = c_bool


def permitted():
    return cg.CGPreflightScreenCaptureAccess()


def request_permission():
    return cg.CGRequestScreenCaptureAccess()


def open_settings():
    return QDesktopServices.openUrl(
        QUrl("x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")
    )


# Carbon's EventTypeSpec and EventHotKeyID are both pairs of UInt32.
class EventType(Structure):
    _fields_ = [("event_class", c_uint32), ("kind", c_uint32)]


class HotKeyID(Structure):
    _fields_ = [("signature", c_uint32), ("id", c_uint32)]


carbon = CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
Handler = CFUNCTYPE(c_int32, c_void_p, c_void_p, c_void_p)
carbon.GetApplicationEventTarget.restype = c_void_p
carbon.InstallEventHandler.argtypes = [
    c_void_p,
    Handler,
    c_uint32,
    POINTER(EventType),
    c_void_p,
    POINTER(c_void_p),
]
carbon.GetEventParameter.argtypes = [
    c_void_p,
    c_uint32,
    c_uint32,
    c_void_p,
    c_uint32,
    c_void_p,
    POINTER(HotKeyID),
]
carbon.RegisterEventHotKey.argtypes = [
    c_uint32,
    c_uint32,
    HotKeyID,
    c_void_p,
    c_uint32,
    POINTER(c_void_p),
]
carbon.RemoveEventHandler.argtypes = [c_void_p]
carbon.UnregisterEventHotKey.argtypes = [c_void_p]

SIGNATURE = int.from_bytes(b"SnAk")
OPTION = 1 << 11
COMMAND = 1 << 8
EXCLUSIVE = 1
NOT_HANDLED = -9874
KEYS = {"capture": (0x13, OPTION), "toggle": (0x04, OPTION | COMMAND)}


class Hotkeys:
    def __init__(self):
        self.target = carbon.GetApplicationEventTarget()
        self.handler = c_void_p()
        self.callbacks = {}
        self.refs = []
        self._handler_proc = Handler(self._dispatch)  # keep C callback alive
        pressed = EventType(int.from_bytes(b"keyb"), 5)
        self.ready = (
            carbon.InstallEventHandler(
                self.target, self._handler_proc, 1, byref(pressed), None, byref(self.handler)
            )
            == 0
        )

    def _dispatch(self, _next, event, _context):
        key = HotKeyID()
        status = carbon.GetEventParameter(
            event,
            int.from_bytes(b"----"),
            int.from_bytes(b"hkid"),
            None,
            8,
            None,
            byref(key),
        )
        if status or key.signature != SIGNATURE or key.id not in self.callbacks:
            return NOT_HANDLED
        self.callbacks[key.id]()
        return 0

    def register(self, action, callback):
        if not self.ready:
            return False
        ref = c_void_p()
        number = len(self.refs) + 1
        status = carbon.RegisterEventHotKey(
            *KEYS[action], HotKeyID(SIGNATURE, number), self.target, EXCLUSIVE, byref(ref)
        )
        if status:
            return False
        self.refs.append(ref)
        self.callbacks[number] = callback
        return True

    def close(self):
        for ref in self.refs:
            carbon.UnregisterEventHotKey(ref)
        self.refs.clear()
        self.callbacks.clear()
        if self.handler:
            carbon.RemoveEventHandler(self.handler)
            self.handler = c_void_p()
        self.ready = False


# A Qt top-level winId() is an NSView on Cocoa. Declare a typed objc_msgSend
# for each ABI so window pointers are never truncated on Intel or arm64.
objc = CDLL("/usr/lib/libobjc.A.dylib")
objc.sel_registerName.argtypes = [c_char_p]
objc.sel_registerName.restype = c_void_p
_get_window = CFUNCTYPE(c_void_p, c_void_p, c_void_p)(("objc_msgSend", objc))
_get_flags = CFUNCTYPE(c_ulong, c_void_p, c_void_p)(("objc_msgSend", objc))
_set_flags = CFUNCTYPE(None, c_void_p, c_void_p, c_ulong)(("objc_msgSend", objc))


def join_fullscreen(view_id: int):
    """Let the two non-interactive panels accompany other apps in full screen."""
    window = _get_window(view_id, objc.sel_registerName(b"window"))
    if not window:
        raise RuntimeError("Missing native window")
    # AppKit/NSWindow.h: a nonactivating NSPanel can join the foreground
    # app's full-screen space without moving focus or changing displays.
    nonactivating_panel = 1 << 7
    mask = _get_flags(window, objc.sel_registerName(b"styleMask"))
    if not mask & nonactivating_panel:
        _set_flags(window, objc.sel_registerName(b"setStyleMask:"), mask | nonactivating_panel)
    all_spaces, fullscreen_auxiliary, all_apps = 1, 1 << 8, 1 << 18
    _set_flags(
        window,
        objc.sel_registerName(b"setCollectionBehavior:"),
        all_spaces | fullscreen_auxiliary | all_apps,
    )
