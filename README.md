# aw-claude-tab-title

Shows whether the Claude desktop app is in Chat or Code in its window title, so [ActivityWatch](https://activitywatch.net) can track them separately. Windows only.

![ActivityWatch timeline with Claude time split into Chat and Code](docs/timeline.png)

*Claude time in ActivityWatch, coloured with two [category rules](#add-category-rules): purple is Code, yellow is Chat.*

ActivityWatch sorts your time by app name and window title, but Claude's title doesn't say which tab you're in. This small background program adds it to the end:

| Before | After |
|---|---|
| `Claude` | `Claude [Chat]` |
| `Fix login bug — Claude` | `Fix login bug — Claude [Code]` |

Your normal window data then tells the two apart. The program doesn't send anything to ActivityWatch itself, so it adds no bucket and no extra line to your timeline.

If you want to know what Claude Code was doing (projects, tasks, tools), use one of the ActivityWatch watchers made for Claude Code instead. They work alongside this.

## Install

You need Windows, the Claude desktop app, ActivityWatch and Python 3.10 or later.

1. Install the program:

   ```powershell
   py -m pip install --user https://github.com/th3ju1c3/aw-claude-tab-title/archive/refs/heads/main.zip
   ```

2. Check that Windows can find it:

   ```powershell
   where.exe aw-claude-tab-title
   ```

   If it can't, add the folder printed by this command to your user PATH, then sign out of Windows and back in:

   ```powershell
   py -c "import sysconfig; print(sysconfig.get_path('scripts', 'nt_user'))"
   ```

3. Open `%LOCALAPPDATA%\activitywatch\activitywatch\aw-qt\aw-qt.toml`. Under `[aw-qt]`, add the program to `autostart_modules`, removing the `#` at the start of the line if there is one:

   ```toml
   [aw-qt]
   autostart_modules = ["aw-server", "aw-watcher-afk", "aw-watcher-window", "aw-claude-tab-title"]
   ```

   If you already have your own list, keep it and add `"aw-claude-tab-title"` to the end.

4. Quit ActivityWatch from its tray icon and open it again. `aw-claude-tab-title` should now be ticked in the tray's module list.

You can also run `aw-claude-tab-title` on its own, without ActivityWatch starting it.

## Add category rules

In ActivityWatch's category settings, add these as regular expressions to the categories you want:

- `Claude \[Code\]`
- `Claude \[Chat\]`

## How it works

The program uses Windows UI Automation, the interface screen readers use, to see which tab is selected. It then sets the window title with a standard Windows message. It doesn't modify the Claude app's files.

It waits for Windows to report that the focus, the title or a control in Claude has changed, and also checks every 2 seconds in case it missed something. It only inspects the Claude window while that window is focused, and it makes no network connections.

## Limitations

- It relies on how the Claude app names its tabs, so an app update could stop it working.
- ActivityWatch may occasionally record a title just before the label is added or updated.
- It has only been tested on Windows 11 with Python 3.13.

## Troubleshooting

If the label is missing or stuck, run this and click on the Claude window within 5 seconds:

```powershell
py -m aw_claude_tab_title --dump
```

It should list both tabs, with the one you're in marked `True`:

```
RadioButton 'Claude' selected = False
RadioButton 'Code' selected = True
```

`Claude` is the app's own name for the Chat tab. If a tab is missing from the list, the app has probably changed; please open an issue and include the output.

## Uninstall

Quit ActivityWatch, remove `"aw-claude-tab-title"` from `autostart_modules`, then run:

```powershell
py -m pip uninstall aw-claude-tab-title
```

## Development

```powershell
py -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\python.exe -m unittest -v
```

One test reads the real Claude window, without changing it, and is skipped if Claude isn't running.

## License

[MIT](LICENSE). This is an unofficial project, not affiliated with Anthropic or ActivityWatch.
