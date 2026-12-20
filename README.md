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

You need Windows, the Claude desktop app and [ActivityWatch](https://activitywatch.net/downloads/) 0.14.1 or later.

1. **[Download aw-claude-tab-title.exe](https://github.com/TH3JU1C3/aw-claude-tab-title/releases/latest/download/aw-claude-tab-title.exe)**.
2. Move it into your ActivityWatch folder, next to `aw-qt.exe`. This is usually `C:\Program Files (x86)\ActivityWatch`. Windows may ask for permission; select **Continue**.
3. Quit ActivityWatch from its icon near the clock, then open it again.
4. Right-click the ActivityWatch icon, open **Modules** and tick **aw-claude-tab-title**.

ActivityWatch remembers the tick and starts the program with it from then on.

To check that it works, switch between Chat and Code in Claude, staying on each for a few seconds. In ActivityWatch's **Timeline**, hover over the newest `claude.exe` blocks: their titles should end in `[Chat]` or `[Code]`.

The file isn't code-signed, so your browser, Windows or antivirus may warn you about it. If you'd rather not run it, you can [install from source](#install-from-source) instead.

To update, quit ActivityWatch and replace the file with the new version.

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

First check that `aw-claude-tab-title` is ticked in ActivityWatch's **Modules** menu. If it isn't listed, check that the file is in the same folder as `aw-qt.exe`, then restart ActivityWatch.

If it's ticked but the label is missing or stuck, open PowerShell in that folder, run this, and click on the Claude window within 5 seconds:

```powershell
.\aw-claude-tab-title.exe --dump
```

A message should appear listing both tabs, with the one you're in marked `True`:

```
RadioButton 'Claude' selected = False
RadioButton 'Code' selected = True
```

`Claude` is the app's own name for the Chat tab. If a tab is missing from the list, the app has probably changed; please open an issue and include the output.

## Uninstall

Untick `aw-claude-tab-title` in ActivityWatch's **Modules** menu, quit ActivityWatch, and delete the file from its folder.

## Install from source

This needs [Python](https://www.python.org/downloads/windows/) 3.10 or later, and Python's per-user `Scripts` folder on your PATH so that ActivityWatch can find the program:

```powershell
py -m pip install --user https://github.com/TH3JU1C3/aw-claude-tab-title/archive/refs/heads/main.zip
```

Then follow steps 3 and 4 above. To remove it, run `py -m pip uninstall aw-claude-tab-title`.

## Development

```powershell
py -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\python.exe -m unittest -v
```

To build the single-file `.exe` into `dist`:

```powershell
.venv\Scripts\pip install pyinstaller
.venv\Scripts\pyinstaller --onefile --windowed --name aw-claude-tab-title --add-data "LICENSE;aw-claude-tab-title" aw_claude_tab_title.py
```

One test reads the real Claude window, without changing it, and is skipped if Claude isn't running.

## License

[MIT](LICENSE). This is an unofficial project, not affiliated with Anthropic or ActivityWatch.
