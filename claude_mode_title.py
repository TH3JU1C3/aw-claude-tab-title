import ctypes
import re
import sys
import time

import psutil
from pywinauto.controls.uiawrapper import UIAWrapper
from pywinauto.uia_element_info import UIAElementInfo

WM_SETTEXT = 0x000C
# Tab name in the app -> label used in the window title.
# The app currently names its two tabs "Claude" (chat) and "Code".
MODES = {"Claude": "Chat", "Chat": "Chat", "Cowork": "Cowork", "Code": "Code"}
TAB_TYPES = ("TabItem", "RadioButton")
MODE_SUFFIX = re.compile(r"\s*\[(?:%s)\]$" % "|".join(set(MODES.values())))
POLL_FOCUSED = 2   # seconds between checks while Claude is focused
POLL_IDLE = 5      # seconds between checks otherwise

user32 = ctypes.windll.user32
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                ctypes.c_size_t, ctypes.c_wchar_p]
user32.SendMessageW.restype = ctypes.c_ssize_t

_tab_cache = {}


def foreground_claude():
    """Return a UIA wrapper for the focused window if it belongs to claude.exe."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    try:
        if psutil.Process(pid.value).name().lower() != "claude.exe":
            return None
        return UIAWrapper(UIAElementInfo(hwnd))
    except Exception:
        return None


def is_selected(ctrl):
    try:
        return bool(ctrl.is_selected())
    except Exception:
        pass
    try:
        return bool(ctrl.iface_selection_item.CurrentIsSelected)
    except Exception:
        return False


def find_tabs(win):
    tabs = {}
    for c in win.descendants():
        try:
            info = c.element_info
            if info.name in MODES and info.control_type in TAB_TYPES:
                tabs[info.name] = c
        except Exception:
            continue
    return tabs


def detect_mode(win):
    """Check cached tab controls first; rebuild the cache once if stale."""
    global _tab_cache
    for _ in range(2):
        if not _tab_cache:
            _tab_cache = find_tabs(win)
        for name, ctrl in _tab_cache.items():
            if is_selected(ctrl):
                return MODES[name]
        _tab_cache = {}
    return None


def title_for(current, mode):
    """Keep the app's own title and put the mode at the end, replacing any old one."""
    return f"{MODE_SUFFIX.sub('', current) or 'Claude'} [{mode}]"


def set_title(win, title):
    user32.SendMessageW(win.handle, WM_SETTEXT, 0, title)


def update_title(win):
    mode = detect_mode(win)
    if mode:
        current = win.window_text()
        want = title_for(current, mode)
        if current != want:
            set_title(win, want)


def dump():
    print("Switch to the Claude window now (5 seconds)...")
    time.sleep(5)
    win = foreground_claude()
    if not win:
        print("Foreground window is not claude.exe")
        return
    for c in win.descendants():
        try:
            info = c.element_info
            if info.name in MODES and info.control_type in TAB_TYPES:
                print(info.control_type, repr(info.name), "selected =", is_selected(c))
        except Exception:
            pass


def main():
    while True:
        win = foreground_claude()
        if win:
            update_title(win)
            time.sleep(POLL_FOCUSED)
        else:
            time.sleep(POLL_IDLE)


if __name__ == "__main__":
    dump() if "--dump" in sys.argv else main()