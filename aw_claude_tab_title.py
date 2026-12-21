import ctypes
import re
import shutil
import sys
import time
from ctypes import wintypes
from pathlib import Path

import psutil
from pywinauto.controls.uiawrapper import UIAWrapper
from pywinauto.uia_element_info import UIAElementInfo

APP_NAME = "aw-claude-tab-title"
WM_SETTEXT = 0x000C
# Tab name in the app -> label used in the window title.
# The app currently names its two tabs "Claude" (chat) and "Code".
MODES = {"Claude": "Chat", "Chat": "Chat", "Cowork": "Cowork", "Code": "Code"}
TAB_TYPES = ("TabItem", "RadioButton")
MODE_SUFFIX = re.compile(r"\s*\[(?:%s)\]$" % "|".join(set(MODES.values())))
BACKUP_INTERVAL = 2      # seconds between checks when no event arrives
CONTENT_THROTTLE = 0.25  # minimum seconds between checks caused by page content

EVENT_SYSTEM_FOREGROUND = 0x0003
EVENT_OBJECT_SELECTION = 0x8006
EVENT_OBJECT_STATECHANGE = 0x800A
EVENT_OBJECT_NAMECHANGE = 0x800C
# Events hooked only in Claude's own process, and only while it is focused.
APP_EVENTS = (EVENT_OBJECT_SELECTION, EVENT_OBJECT_STATECHANGE, EVENT_OBJECT_NAMECHANGE)
OBJID_WINDOW = 0
WINEVENT_OUTOFCONTEXT = 0
QS_ALLINPUT = 0x04FF
MWMO_INPUTAVAILABLE = 0x0004
PM_REMOVE = 1

WinEventProc = ctypes.WINFUNCTYPE(
    None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG,
    wintypes.LONG, wintypes.DWORD, wintypes.DWORD)

# A private instance, so these signatures don't affect other libraries.
user32 = ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                ctypes.c_size_t, ctypes.c_wchar_p]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE,
                                   WinEventProc, wintypes.DWORD, wintypes.DWORD,
                                   wintypes.DWORD]
user32.SetWinEventHook.restype = wintypes.HANDLE
user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
user32.NotifyWinEvent.argtypes = [wintypes.DWORD, wintypes.HWND, wintypes.LONG,
                                  wintypes.LONG]
user32.MsgWaitForMultipleObjectsEx.argtypes = [wintypes.DWORD, ctypes.c_void_p,
                                               wintypes.DWORD, wintypes.DWORD,
                                               wintypes.DWORD]
user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]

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


def iter_tabs(win):
    """Yield (name, control type, wrapper) for each tab control in the window."""
    # Not win.descendants(): it wraps every control, and raises KeyError if one
    # disappears while being wrapped, as they do when the window closes.
    for info in win.element_info.descendants():
        try:
            name, control_type = info.name, info.control_type
            if name not in MODES or control_type not in TAB_TYPES:
                continue
            tab = UIAWrapper(info)
        except Exception:
            continue
        yield name, control_type, tab


def find_tabs(win):
    return {name: tab for name, _, tab in iter_tabs(win)}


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


class Watcher:
    """Checks the title when Windows reports a relevant change, or every
    BACKUP_INTERVAL seconds if it reports nothing."""

    def __init__(self):
        self.pid = None
        self.app_hooks = []
        self.last = 0.0
        self.due = 0.0  # when the next check should run
        self._callback = WinEventProc(self._on_event)  # must outlive the hooks
        self._focus_hook = self._hook(EVENT_SYSTEM_FOREGROUND)

    def _hook(self, event, pid=0):
        handle = user32.SetWinEventHook(event, event, None, self._callback, pid, 0,
                                        WINEVENT_OUTOFCONTEXT)
        if not handle:
            raise OSError(f"SetWinEventHook failed for event {event:#x}")
        return handle

    def _on_event(self, hook, event, hwnd, obj, child, thread, ms):
        # Only schedule here: Windows can deliver events in the middle of a check.
        now = time.monotonic()
        if event in (EVENT_OBJECT_SELECTION, EVENT_OBJECT_STATECHANGE):
            self.due = min(self.due, max(now, self.last + CONTENT_THROTTLE))
        elif obj == OBJID_WINDOW:
            self.due = now

    def _follow(self, pid):
        """Listen to this process's events; None stops listening."""
        if pid == self.pid:
            return
        for handle in self.app_hooks:
            user32.UnhookWinEvent(handle)
        self.app_hooks = [self._hook(event, pid) for event in APP_EVENTS] if pid else []
        self.pid = pid

    def check(self):
        self.last = time.monotonic()
        self.due = self.last + BACKUP_INTERVAL
        win = foreground_claude()
        self._follow(win.process_id() if win else None)
        if win:
            try:
                update_title(win)
            except Exception:
                # The window closed or changed mid-check, which can raise almost
                # anything from the UI Automation libraries. The next check retries.
                pass

    def step(self, max_wait=BACKUP_INTERVAL):
        """Wait for an event or the next due check, then check if one is due."""
        wait = min(max(self.due - time.monotonic(), 0), max_wait)
        user32.MsgWaitForMultipleObjectsEx(0, None, int(wait * 1000) + 1,
                                           QS_ALLINPUT, MWMO_INPUTAVAILABLE)
        msg = wintypes.MSG()
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
            user32.DispatchMessageW(ctypes.byref(msg))
        if time.monotonic() >= self.due:
            self.check()

    def close(self):
        self._follow(None)
        user32.UnhookWinEvent(self._focus_hook)


def dump():
    if sys.stdout:
        print("Switch to the Claude window now (5 seconds)...")
    time.sleep(5)
    report = "\n".join(describe_tabs(foreground_claude()))
    if sys.stdout:
        print(report)
    else:  # the .exe has no console
        user32.MessageBoxW(None, report, APP_NAME, 0)


def describe_tabs(win):
    if not win:
        return ["Foreground window is not claude.exe"]
    lines = [f"{control_type} {name!r} selected = {is_selected(tab)}"
             for name, control_type, tab in iter_tabs(win)]
    return lines or ["No tabs found"]


def remove_old_unpacks(current):
    """The single-file .exe unpacks itself to a temporary folder, which it can't
    delete if it is force-stopped. Remove any left by earlier runs."""
    for folder in current.parent.glob("_MEI*"):
        if folder == current or not (folder / APP_NAME).is_dir():
            continue  # in use by us, or belongs to another program
        try:
            if time.time() - folder.stat().st_mtime < 60:
                continue  # another copy may still be starting
            # Windows refuses this while a running copy is using the folder.
            unused = folder.rename(folder.with_name(folder.name + "_old"))
        except OSError:
            continue
        shutil.rmtree(unused, ignore_errors=True)


def run():
    launcher = None
    if getattr(sys, "frozen", False):
        # The .exe is a launcher with this program as its child. ActivityWatch
        # force-stops only the launcher, so stop when it goes away.
        launcher = psutil.Process().parent()
        remove_old_unpacks(Path(sys._MEIPASS))
    watcher = Watcher()
    try:
        while launcher is None or launcher.is_running():
            watcher.step()
    except KeyboardInterrupt:
        pass
    finally:
        watcher.close()


def main():
    dump() if "--dump" in sys.argv else run()


if __name__ == "__main__":
    main()