# Testing Lua on the command line

The `svs-lua.exe` beside the Studio executable reads one line of JSON from standard input and answers on standard output. Supply custom events and snapshots without starting the game. The worker runs your handler and returns a command list for inspection.

## Test two HP values

Take the **second** version of [studio.scout](script-start.md) with `e.handle` support and save it as `main.lua` in a test folder. Create `scout_test.py` alongside it. Use Python 3 with its standard library.

```python
import json
import subprocess
import sys
from pathlib import Path

worker = Path(sys.argv[1]).resolve()
source = Path(sys.argv[2]).read_text(encoding="utf-8-sig")

def request(mode, **fields):
    req = dict(protocol=1, mode=mode, source=source, **fields)
    line = json.dumps(req, ensure_ascii=False) + "\n"
    proc = subprocess.run([str(worker)], input=line.encode("utf-8"),
                          capture_output=True, timeout=5, check=True)
    reply = json.loads(proc.stdout)
    if not reply["ok"]:
        raise ValueError(reply["line"], reply["error"])
    return reply

print(request("check")["version"])
print(request("bind", event="timer")["events"])
state, quests = {}, {}
for hp in (288, 322):
    unit = dict(id=110, handle=10000004, hp=hp, maxHp=322)
    reply = request("run", event="enemy.spawn",
                    data=dict(id=110, handle=10000004, map=108001),
                    world={"enemy": {"10000004": unit}},
                    state=state, quests=quests)
    print(reply["handled"], reply["logs"], reply["commands"])
    state, quests = reply["state"], reply["quests"]
```

In PowerShell supply the worker and script paths. This example assumes all three files are in the current folder. For an installed copy of Studio, replace the second path with its full quoted path to `svs-lua.exe`.

```powershell
py -3 .\scout_test.py .\svs-lua.exe .\main.lua
```

```text
Lua 5.4
['enemy.spawn']
True ['Scout #110 / 288 HP'] []
True ['Guard #110 / 322 HP'] []
```

The 322 HP case is a synthetic record to test the threshold of 300. Both events carry instance handle `10000004`. The empty queue at the end of each line is expected because this script only logs text.

## Request

Send a UTF-8 object on one line of at most 1 MiB including the newline. Encode multiline Lua inside `source` as in the `json.dumps` example. Unknown field names are rejected. Closing standard input ends the process.

| Field | How to supply it |
|---|---|
| `protocol`, `mode`, `source` | Required. Number `1`, mode string and full Lua source |
| `event` | One of the [21 names](script-events.md). Required except for `api` and `check`. Use `timer` for `bind` |
| `data` | Object the handler receives as `e` |
| `world` | [Snapshot](script-snapshots.md) grouped by domain. Write numeric keys as strings. A read without an argument needs `current` |
| `state`, `quests` | State and quest book objects for this mod. For consecutive calls supply current values from the previous successful response |
| `breakpoints` | Array of one-based line numbers for `debug` |

You can send many lines sequentially to a single process. Each creates a clean Lua environment. For simplicity this example starts a separate process for each request. Returned commands do not update `world`. Make any required changes yourself in the next request.

## Modes and responses

| Mode | Behavior |
|---|---|
| `api` | Returns `events`, `domains`, `actions` and `functions`. Supply an empty source string |
| `check` | Compiles source. Returns `checked` and `version` on success |
| `bind` | Runs top-level code and lists subscribed `events`. Requires at least one handler. Does not dispatch the event |
| `run` | Runs top-level code and calls the selected handler if present |
| `inspect` | Executes a read-only query. State writes, commands, quest changes and scenes are forbidden |
| `debug` | Runs with breakpoints and waits for debugger commands |

Use this request to list the available API.

```json
{"protocol":1,"mode":"api","source":""}
```

In an execution response `ok` reports success and `handled` says whether a handler was found. The `logs` array contains strings. The `commands` array contains objects with `op` and `args`. Fields `state` and `quests` carry updated data. The `profile` object supplies `micros`, `memory` and `instructionBlocks`. On error expect `ok = false`, `error` and `line`. A zero line means that a source location could not be determined.

## Debugger conversation

For `debug` leave the process open. When a reply has `paused = true` read `line` and `variables` with `locals`, `saved` and `current`. Next send a plain line containing `step`, `continue`, `detach` or `stop` without JSON quotes. The first takes one step, the second continues to the next breakpoint, the third disables stops for this invocation and the last ends this invocation with an error. Repeat until the final response.

The one-shot `subprocess.run` in this exercise closes standard input immediately after the request and cannot support an interactive session. For stepping use the [editor](script-debug.md) or bidirectional streams with `subprocess.Popen`. See the protocol in [main.rs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/src/main.rs).
