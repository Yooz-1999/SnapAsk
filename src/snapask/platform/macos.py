"""Only register the requested combinations. No keyboard or mouse event tap."""

import os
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
from itertools import count

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices

from snapask.settings import combination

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
# ANSI virtual key codes from Carbon Events.h. Qt maps Control to Command on Mac.
# fmt: off
VIRTUAL_KEYS = {
    "0": 0x1D, "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "5": 0x17,
    "6": 0x16, "7": 0x1A, "8": 0x1C, "9": 0x19, "A": 0x00, "B": 0x0B,
    "C": 0x08, "D": 0x02, "E": 0x0E, "F": 0x03, "G": 0x05, "H": 0x04,
    "I": 0x22, "J": 0x26, "K": 0x28, "L": 0x25, "M": 0x2E, "N": 0x2D,
    "O": 0x1F, "P": 0x23, "Q": 0x0C, "R": 0x0F, "S": 0x01, "T": 0x11,
    "U": 0x20, "V": 0x09, "W": 0x0D, "X": 0x07, "Y": 0x10, "Z": 0x06,
}
# fmt: on
MODIFIERS = {
    Qt.ControlModifier: COMMAND,
    Qt.AltModifier: OPTION,
    Qt.MetaModifier: 1 << 12,
    Qt.ShiftModifier: 1 << 9,
}
_ids = count(1)


class Hotkeys:
    def __init__(self):
        self.target = carbon.GetApplicationEventTarget()
        self.handler = c_void_p()
        self.callbacks = {}
        self.refs = {}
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

    def register(self, shortcut, callback):
        if not self.ready:
            return False
        ref = c_void_p()
        number = next(_ids)
        key, mods = combination(shortcut)
        flags = sum(code for mod, code in MODIFIERS.items() if mods & mod)
        status = carbon.RegisterEventHotKey(
            VIRTUAL_KEYS[key],
            flags,
            HotKeyID(SIGNATURE, number),
            self.target,
            EXCLUSIVE,
            byref(ref),
        )
        if status:
            return False
        self.refs[shortcut] = (number, ref)
        self.callbacks[number] = callback
        return True

    def unregister(self, key):
        number, ref = self.refs.pop(key)
        carbon.UnregisterEventHotKey(ref)
        self.callbacks.pop(number)

    def close(self):
        for key in list(self.refs):
            self.unregister(key)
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


def prepare_selector(view_id):
    """Let the interactive panel cover the menu bar on the selected display."""
    join_fullscreen(view_id)
    window = _get_window(view_id, objc.sel_registerName(b"window"))
    _set_flags(window, objc.sel_registerName(b"setLevel:"), 25)


# Keep a PID, not a borrowed Objective-C pointer, while the selection is open.
objc.objc_getClass.argtypes = [c_char_p]
objc.objc_getClass.restype = c_void_p
_get_pid = CFUNCTYPE(c_int32, c_void_p, c_void_p)(("objc_msgSend", objc))
_app_for_pid = CFUNCTYPE(c_void_p, c_void_p, c_void_p, c_int32)(("objc_msgSend", objc))
_activate = CFUNCTYPE(c_bool, c_void_p, c_void_p, c_ulong)(("objc_msgSend", objc))


def foreground_pid():
    workspace = _get_window(
        objc.objc_getClass(b"NSWorkspace"), objc.sel_registerName(b"sharedWorkspace")
    )
    active = _get_window(workspace, objc.sel_registerName(b"frontmostApplication"))
    return _get_pid(active, objc.sel_registerName(b"processIdentifier"))


def return_focus(pid):
    if pid != os.getpid() and foreground_pid() == os.getpid():
        application = _app_for_pid(
            objc.objc_getClass(b"NSRunningApplication"),
            objc.sel_registerName(b"runningApplicationWithProcessIdentifier:"),
            pid,
        )
        if application:
            _activate(application, objc.sel_registerName(b"activateWithOptions:"), 0)
