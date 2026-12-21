"""Run with: .venv\\Scripts\\python.exe -m unittest -v"""
import itertools
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import psutil
import win32con
import win32gui
from pywinauto import Desktop
from pywinauto.controls.uiawrapper import UIAWrapper
from pywinauto.uia_element_info import UIAElementInfo

import aw_claude_tab_title as m


class FakeControl:
    def __init__(self, name, selected=False, control_type="RadioButton"):
        self.element_info = SimpleNamespace(name=name, control_type=control_type,
                                            control=self)
        self.selected = selected

    def is_selected(self):
        return self.selected


class FakeWindow:
    """Stands in for the Claude window; `title` changes when set_title is called."""
    handle = 1

    def __init__(self, title="Claude"):
        self.title = title
        self.chat = FakeControl("Claude")
        self.code = FakeControl("Code")
        self.others = []
        self.walks = 0
        self.element_info = SimpleNamespace(descendants=self.descendants)

    def select(self, mode):
        self.chat.selected = mode == "Chat"
        self.code.selected = mode == "Code"

    def descendants(self):
        self.walks += 1
        return [c.element_info for c in (self.chat, self.code, *self.others)]

    def window_text(self):
        return self.title


def use_fake_controls(test):
    patcher = mock.patch.object(m, "UIAWrapper", lambda info: info.control)
    patcher.start()
    test.addCleanup(patcher.stop)


class TitleFor(unittest.TestCase):
    def test_titles(self):
        for current, mode, want in [
            ("Claude", "Chat", "Claude [Chat]"),
            ("My session — Claude", "Code", "My session — Claude [Code]"),
            ("Claude [Code]", "Chat", "Claude [Chat]"),
            ("My session — Claude [Code]", "Chat", "My session — Claude [Chat]"),
            ("My session — Claude [Code]", "Code", "My session — Claude [Code]"),
            ("Fix [Code] label — Claude", "Chat", "Fix [Code] label — Claude [Chat]"),
            ("", "Code", "Claude [Code]"),
        ]:
            with self.subTest(current=current, mode=mode):
                self.assertEqual(m.title_for(current, mode), want)


class UpdateTitle(unittest.TestCase):
    def setUp(self):
        m._tab_cache = {}
        self.win = FakeWindow()
        use_fake_controls(self)
        patcher = mock.patch.object(
            m, "set_title", side_effect=lambda w, t: setattr(w, "title", t))
        self.set_title = patcher.start()
        self.addCleanup(patcher.stop)

    def test_switching_back_to_chat(self):
        for mode in ("Chat", "Code", "Chat"):
            self.win.select(mode)
            m.update_title(self.win)
            self.assertEqual(self.win.title, f"Claude [{mode}]")

    def test_mode_is_restored_when_app_changes_title(self):
        self.win.select("Code")
        m.update_title(self.win)
        self.win.title = "Another session — Claude"
        m.update_title(self.win)
        self.assertEqual(self.win.title, "Another session — Claude [Code]")

    def test_correct_title_is_not_rewritten(self):
        self.win.select("Code")
        m.update_title(self.win)
        m.update_title(self.win)
        self.assertEqual(self.set_title.call_count, 1)

    def test_title_left_alone_when_no_tab_selected(self):
        m.update_title(self.win)
        self.set_title.assert_not_called()

    def test_unrelated_controls_are_ignored(self):
        self.win.others = [FakeControl("Claude", True, "Button"),
                           FakeControl("Claude", True, "ListItem")]
        self.win.select("Code")
        m.update_title(self.win)
        self.assertEqual(self.win.title, "Claude [Code]")

    def test_tabs_are_cached_and_rebuilt_when_stale(self):
        self.win.select("Code")
        m.update_title(self.win)
        m.update_title(self.win)
        self.assertEqual(self.win.walks, 1)
        self.win.chat, self.win.code = FakeControl("Claude", True), FakeControl("Code")
        m._tab_cache["Code"].selected = False
        m.update_title(self.win)
        self.assertEqual(self.win.title, "Claude [Chat]")


class Events(unittest.TestCase):
    """Real Windows events from a throwaway window standing in for Claude."""

    def setUp(self):
        m._tab_cache = {}
        self.handle = win32gui.CreateWindow("STATIC", "Claude", 0, 0, 0, 0, 0, 0, 0, 0, None)
        self.addCleanup(win32gui.DestroyWindow, self.handle)
        self.win = FakeWindow()
        use_fake_controls(self)
        self.win.handle = self.handle
        self.win.window_text = lambda: win32gui.GetWindowText(self.handle)
        self.win.process_id = os.getpid
        self.win.select("Code")
        self.foreground = self.win
        # A long backup interval, so only events can explain a fast reaction.
        for name, value in (("foreground_claude", lambda: self.foreground),
                            ("BACKUP_INTERVAL", 60)):
            patcher = mock.patch.object(m, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.watcher = m.Watcher()
        self.addCleanup(self.watcher.close)
        self.watcher.step()

    def wait_for_title(self, want, timeout=2):
        start = time.monotonic()
        while win32gui.GetWindowText(self.handle) != want:
            if time.monotonic() - start > timeout:
                self.fail(f"title is {win32gui.GetWindowText(self.handle)!r}, not {want!r}")
            self.watcher.step(max_wait=0.05)

    def notify(self, event, obj=-4):  # -4: window content
        m.user32.NotifyWinEvent(event, self.handle, obj, 0)

    def test_title_change_is_corrected(self):
        self.assertEqual(win32gui.GetWindowText(self.handle), "Claude [Code]")
        win32gui.SetWindowText(self.handle, "Another session — Claude")
        self.wait_for_title("Another session — Claude [Code]")

    def test_tab_change_is_noticed(self):
        for event in (m.EVENT_OBJECT_SELECTION, m.EVENT_OBJECT_STATECHANGE):
            for mode in ("Chat", "Code"):
                with self.subTest(event=hex(event), mode=mode):
                    self.win.select(mode)
                    self.notify(event)
                    self.wait_for_title(f"Claude [{mode}]")

    def test_focus_change_is_noticed(self):
        self.foreground = None
        self.watcher.check()
        win32gui.SetWindowText(self.handle, "Claude")
        self.foreground = self.win
        self.notify(m.EVENT_SYSTEM_FOREGROUND, m.OBJID_WINDOW)
        self.wait_for_title("Claude [Code]")

    def test_claude_events_are_ignored_while_unfocused(self):
        self.foreground = None
        self.watcher.check()
        self.assertEqual(self.watcher.pid, None)
        self.assertEqual(self.watcher.app_hooks, [])

    def test_bursts_of_content_events_are_throttled(self):
        with mock.patch.object(m, "update_title") as update:
            end = time.monotonic() + 1
            while time.monotonic() < end:
                self.notify(m.EVENT_OBJECT_STATECHANGE)
                self.watcher.step(max_wait=0.005)
        self.assertGreaterEqual(update.call_count, 2)
        self.assertLessEqual(update.call_count, 1 / m.CONTENT_THROTTLE + 2)

    def test_backup_check_runs_without_events(self):
        with mock.patch.object(m, "BACKUP_INTERVAL", 0.1):
            self.watcher.check()
            self.win.select("Chat")
            self.wait_for_title("Claude [Chat]")


class SingleFileExe(unittest.TestCase):
    def test_only_our_old_unused_folders_are_removed(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            old = time.time() - 3600
            for name, ours, mtime in (("_MEI1", True, old), ("_MEI2", True, old),
                                      ("_MEI3", False, old), ("_MEI4", True, None),
                                      ("_MEI5", True, old)):
                (temp / name / (m.APP_NAME if ours else "other")).mkdir(parents=True)
                (temp / name / "file.txt").write_text("x")
                if mtime:
                    os.utime(temp / name, (mtime, mtime))
            with open(temp / "_MEI5" / "file.txt"):  # in use
                m.remove_old_unpacks(temp / "_MEI1")
            # Kept: current, another program's, just started, in use.
            self.assertEqual(sorted(p.name for p in temp.iterdir()),
                             ["_MEI1", "_MEI3", "_MEI4", "_MEI5"])

    def test_stops_when_the_launcher_goes_away(self):
        launcher = mock.Mock(**{"is_running.side_effect": [True, True, False]})
        with mock.patch.object(m.sys, "frozen", True, create=True), \
                mock.patch.object(m.sys, "_MEIPASS", tempfile.gettempdir(), create=True), \
                mock.patch.object(m, "remove_old_unpacks"), \
                mock.patch.object(m.psutil, "Process") as process, \
                mock.patch.object(m, "Watcher") as watcher:
            process.return_value.parent.return_value = launcher
            m.run()
        self.assertEqual(watcher.return_value.step.call_count, 2)
        watcher.return_value.close.assert_called_once()


class ClosingWindow(unittest.TestCase):
    """Closing Claude can remove its controls in the middle of a check."""

    def setUp(self):
        m._tab_cache = {}

    def test_control_vanishing_during_the_search(self):
        handle = win32gui.CreateWindow("STATIC", "Claude", 0, 0, 0, 100, 100, 0, 0, 0, None)
        self.addCleanup(win32gui.DestroyWindow, handle)
        win32gui.CreateWindow("BUTTON", "Code", win32con.WS_CHILD | win32con.WS_VISIBLE,
                              0, 0, 50, 20, handle, 0, 0, None)
        win = UIAWrapper(UIAElementInfo(handle))
        self.assertTrue(win.element_info.descendants(), "the button should be found")
        # pywinauto reads the type twice; a control that is gone has the type None.
        with mock.patch.object(UIAElementInfo, "control_type", new_callable=mock.PropertyMock,
                               side_effect=itertools.cycle(["RadioButton", None])):
            m.update_title(win)
        self.assertEqual(win32gui.GetWindowText(handle), "Claude")

    def test_failed_check_does_not_stop_the_watcher(self):
        win = FakeWindow()
        win.process_id = os.getpid
        with mock.patch.object(m, "foreground_claude", return_value=win):
            watcher = m.Watcher()
            self.addCleanup(watcher.close)
            for error in (KeyError(None), ValueError("NULL COM pointer access")):
                with self.subTest(error=error), \
                        mock.patch.object(m, "update_title", side_effect=error):
                    watcher.check()


class RealWindows(unittest.TestCase):
    def test_set_title_on_a_real_window(self):
        handle = win32gui.CreateWindow("STATIC", "Claude", 0, 0, 0, 0, 0, 0, 0, 0, None)
        self.addCleanup(win32gui.DestroyWindow, handle)
        m.set_title(SimpleNamespace(handle=handle), "My session — Claude [Code]")
        self.assertEqual(win32gui.GetWindowText(handle), "My session — Claude [Code]")

    def test_live_claude_app_has_one_selected_tab(self):
        """Read-only. Fails if an app update renames or restructures the tabs."""
        pids = {p.pid for p in psutil.process_iter(["name"])
                if (p.info["name"] or "").lower() == "claude.exe"}
        found = [tabs for w in Desktop(backend="uia").windows()
                 if w.process_id() in pids and (tabs := m.find_tabs(w))]
        if not pids:
            self.skipTest("Claude is not running")
        self.assertTrue(found, "no mode tabs found in any open Claude window")
        for tabs in found:
            self.assertEqual({m.MODES[n] for n in tabs}, {"Chat", "Code"})
            self.assertEqual(sum(map(m.is_selected, tabs.values())), 1)


if __name__ == "__main__":
    unittest.main()
