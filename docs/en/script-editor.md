# Lua editor, completion and reference

In **Game editor → Scripts**, document controls, ID and version are at the top. Code and line numbers occupy the center. Below them, select an event, read the log and enter a short console command. A `●` beside the path indicates unsaved changes.

## Manage a document

| Action | Shortcut or control |
|---|---|
| New document with a template | `Ctrl+N` |
| Open a `.lua` file | `Ctrl+O` |
| Save source and metadata under projects | `Ctrl+S` |
| Select a saved project | **In project**. Opening the list scans `Scripts` subdirectories for `main.lua` |
| Complete a name or event | `Ctrl+Space` |
| Open the article at the caret | `F1` |
| Run locally, or continue while paused | `F5` |
| Toggle a breakpoint | `F9` or click a line number |
| Step while paused | `F10` |
| End a pause | `Shift+F5`. On the stand this detaches the debugger |
| Evaluate a console command | `Enter` with focus in the lower field |

The editor highlights visible lines and checks syntax about 400 ms after an edit. Hover over the status for the full error. Click the status to jump to a known error line. **Check** also writes to the log. After compilation the editor compares event names in direct `svs.on` calls with the built-in list. For **Unknown event**, check the spelling and case. [Run the handler](script-local.md) to check values and arguments.

## Complete a call

1. Type `svs.ene` and press `Ctrl+Space`. Select `svs.enemy.get` with the arrow keys. Confirm with `Enter`, `Tab` or a double click. Studio inserts parentheses and places the caret between them.
2. For an event name, start with `svs.on("battle.` and press `Ctrl+Space`. Selecting `battle.end` inserts the name alone. Close the string and complete the handler.
3. `Esc` dismisses the list. Put the caret on a method name and press `F1`. A recognized name opens its reference article.

**Lua reference** has 79 articles. Search covers names, descriptions and notes in the current language. Methods include signatures and types, events list fields. The suggested `F5` event appears on the right. **Copy example** places the text on the clipboard. To test it separately, close the reference, create a new document and replace the template.

## Example library

Click **Examples** in the reference. Filter by task, level and environment. Search covers title, number, code, event and expected result.

| Environment | What Studio creates |
|---|---|
| Lua · F5, 40 examples | **Open copy** creates a draft with an ID such as `local.lessonNN` and selects the event. For paired mods, check the recipient ID after copying |
| Graph, 4 examples | **Create copy** saves JSON for the [battle graph](script-graph.md#s3) |
| Python SDK, 4 examples | A separate folder with `lesson.py` and `planeptune.py`. Running Python creates data to [import into the graph](world-rules.md) |
| Catalog filter, 2 examples | A separate JSON file. Move it to the [catalog extensions](script-filters.md) folder and reopen the window |

File copies live under `Examples` in the projects folder. Save a Lua draft first. Use **Watch file** to work with an [external editor](script-packages.md).
