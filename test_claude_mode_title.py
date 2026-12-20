"""Run with: .venv\\Scripts\\python.exe -m unittest -v"""
import unittest
from types import SimpleNamespace
from unittest import mock

import psutil
import win32gui
from pywinauto import Desktop

import claude_mode_title as m


class FakeControl:
    def __init__(self, name, selected=False, control_type="RadioButton"):
        self.element_info = SimpleNamespace(name=name, control_type=control_type)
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

    def select(self, mode):
        self.chat.selected = mode == "Chat"
        self.code.selected = mode == "Code"

    def descendants(self):
        self.walks += 1
        return [self.chat, self.code, *self.others]

    def window_text(self):
        return self.title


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
