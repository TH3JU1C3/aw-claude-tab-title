# Claude mode title

A small Windows background script that puts the Claude desktop app's active tab in its window title: `Claude [Chat]` or `Claude [Code]`. ActivityWatcher categorises time by app name and window title, so this lets it separate chat use from coding.

Everything is in `claude_mode_title.py`.

## Commands

```powershell
# Setup
py -m venv .venv
.venv\Scripts\pip install pywinauto psutil

# Run (Ctrl+C to stop)
.venv\Scripts\python.exe claude_mode_title.py

# Diagnose: focus the Claude window within 5 seconds
.venv\Scripts\python.exe claude_mode_title.py --dump
```

There is no automated test suite. Check changes by running the script and switching tabs in both directions (Chat -> Code -> Chat).

## How it works

1. Poll the foreground window, and carry on only if it belongs to `claude.exe`.
2. Find the tab controls through Windows UI Automation and see which one is selected.
3. Set the title with `WM_SETTEXT` if it isn't already right.

## Things to know

- The app's accessibility names differ from our labels: the chat tab is a RadioButton named `Claude`, not `Chat`. `MODES` maps app names to title labels. If the app renames its tabs, update `MODES`.
- If no tab is detected as selected, the title is left alone, so a missing name shows up as a title stuck on the previous mode. Run `--dump` first: it should list every tab, with exactly one `selected = True`.
- `--dump` only prints names already in `MODES`. To find a renamed tab, list all RadioButton/TabItem controls instead.
- `TAB_TYPES` is deliberately narrow, so that other controls named "Claude" or "Code" don't match.
- The app sets its own titles too (e.g. the session name), so the title has to be checked on every poll, not only when the mode changes.
- Walking the UI tree is the expensive part. Keep the tab cache and the foreground-only check so the script stays light.
- Don't patch the app itself (`app.asar`): updates would overwrite the change.
