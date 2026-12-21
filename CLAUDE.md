# aw-claude-tab-title

A small Windows background script that puts the Claude desktop app's active tab at the end of its window title, keeping the app's own text: `My session — Claude [Code]` or `Claude [Chat]`. ActivityWatch categorises time by app name and window title, so this lets it separate chat use from coding.

The script is `aw_claude_tab_title.py`; its tests are in `test_aw_claude_tab_title.py`.

## Commands

```powershell
# Setup
py -m venv .venv
.venv\Scripts\pip install -e .

# Run (Ctrl+C to stop)
.venv\Scripts\python.exe aw_claude_tab_title.py

# Test
.venv\Scripts\python.exe -m unittest -v

# Diagnose: focus the Claude window within 5 seconds
.venv\Scripts\python.exe aw_claude_tab_title.py --dump
```

Most tests use fake controls. The event tests use real Windows events from a throwaway window. One reads the real Claude window (read-only, skipped if Claude isn't running) and fails if an app update renames the tabs. No test switches tabs in the real app, so check that by hand: Chat -> Code -> Chat.

## How it works

1. `Watcher` waits for Windows events (`SetWinEventHook`): focus changes everywhere, plus title, selection and state changes in Claude's process while it is focused. Each one triggers a check, and a backup check runs every `BACKUP_INTERVAL` seconds in case an event is missed.
2. A check carries on only if the foreground window belongs to `claude.exe`.
3. Find the tab controls through Windows UI Automation and see which one is selected.
4. Set the title with `WM_SETTEXT` if it isn't already right.

## Packaging

Users download a single `aw-claude-tab-title.exe` from the GitHub release and put it next to `aw-qt.exe`. Build it into `dist/` (pyinstaller must be installed in `.venv`):

```powershell
.venv\Scripts\pyinstaller --onefile --windowed --name aw-claude-tab-title --add-data "LICENSE;aw-claude-tab-title" aw_claude_tab_title.py
```

- The README links to `releases/latest/download/aw-claude-tab-title.exe`, so every release must include a file with exactly that name.
- ActivityWatch's tray app (aw-qt) finds `aw-*` programs in its own folder and on PATH, and saves the ones ticked in its Modules menu to `autostart_modules` in `aw-qt.toml`. Renaming the program breaks that for users.
- aw-qt stops modules by terminating the process, so no cleanup code runs. The single-file `.exe` is a launcher with the program as its child, so the program exits when the launcher goes away, and deletes unpacked `_MEI*` folders left by earlier runs. The bundled `aw-claude-tab-title` folder (from `--add-data`) marks which of those are ours.
- After changing any of this, start the `.exe`, terminate the launcher, and check that both processes exit.
- The `.exe` has no console, so `--dump` shows a message box there.
- `pyproject.toml` also supports installing with pip.

## Things to know

- The app's accessibility names differ from our labels: the chat tab is a RadioButton named `Claude`, not `Chat`. `MODES` maps app names to title labels. If the app renames its tabs, update `MODES`.
- If no tab is detected as selected, the title is left alone, so a missing name shows up as a title stuck on the previous mode. Run `--dump` first: it should list every tab, with exactly one `selected = True`.
- `--dump` only prints names already in `MODES`. To find a renamed tab, list all RadioButton/TabItem controls instead.
- `TAB_TYPES` is deliberately narrow, so that other controls named "Claude" or "Code" don't match.
- The app sets its own titles too (e.g. the session name), so the title has to be checked whenever it changes, not only when the mode does.
- Event callbacks must only schedule a check, never run one: Windows can deliver events in the middle of a check. They also need the message loop in `Watcher.step` to arrive at all.
- Controls can disappear in the middle of a check, e.g. when Claude's window is closed to the tray, and pywinauto then raises more than `COMError`. Don't use `win.descendants()`, which wraps every control and crashes on this; use `iter_tabs`.
- Page content can fire many state events, so checks from those are limited by `CONTENT_THROTTLE`.
- Walking the UI tree is the expensive part. Keep the tab cache and the foreground-only check so the script stays light.
- Don't patch the app itself (`app.asar`): updates would overwrite the change.
