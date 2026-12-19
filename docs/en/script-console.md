# Console, live stand and Lua reload

The command field is at the bottom of **Scripts**. With **Live stand** unchecked, it is a local console using the current document’s test state. With it checked, the field queries an active mod on the shared test stand. Updating code on the stand uses a separate command and requires permission in the game.

## Evaluate a local expression

Enter each line separately and press `Enter` or **Evaluate**.

| Input | Result |
|---|---|
| `print(math.ceil(288 / 25))` | `12` |
| `local f = svs.enemy.get(110) print(f.id, f.hp)` | `110 288` in the default test |
| `svs.state.set("scan.110", 7)` | Stores a value in the document’s local state |
| `print(svs.state.get("scan.110"))` | `7` |

The editor wraps your input in a `timer` handler and runs it separately from the code above. Local functions in the document are unavailable. Use `print` to see an expression's value. If you then run the [counter example](script-local.md) in the same document without **Reset**, it should produce `sample 8 HP 288`.

## Read a running mod’s state

1. Install the [tested package](script-packages.md) and a compatible Lua module on Studio’s shared stand. Wait for an active map. Developer controls are available on the prepared test client for build `11797782`.
2. Press `Ctrl+F11` in the game window. Look for `Lua DEV`. In the editor, open the desired script, verify its ID and enable **Live stand**.
3. Enter `print(svs.map.get().id)` in the lower field and click **Query**. The reply in the log carries the mod ID.
4. Use this command to compare the map with the current hero. For a single-line input field, join the lines with spaces.

```lua
local m = svs.map.get()
local h = svs.hero.get()
print(m and m.id, h and h.id, h and h.hp)
```

A stand query can contain up to 4,096 characters. Read the [snapshot](script-snapshots.md), `svs.state.get` and `svs.quest.status`. Attempting to write a value or issue an action returns **Read-only console**. Outside a pause, `F5` still runs a local test. Use [Attach](script-debug.md) to intercept a real event.

## Reload a handler without restarting

1. Finish debugging. On an active map, press `Ctrl+Shift+F11` in the game. Look for `Lua EDIT`. This combination toggles permission to reload. From a disconnected state it opens edit mode directly.
2. In the editor, try changing the threshold from `300` to `280` in the [portable scout version](script-start.md). Check the text locally.
3. Confirm the ID of an enabled mod and click **Reload on stand**. Studio sends the current text up to 128 KiB and checks handler registration. Look for **Updated until restart** and a list of events, or **Unchanged**.
4. Trigger the event again. Reload preserves state and quests. A code change clears the mod’s panels and releases its routes and scene. The new subscriptions apply to the current session.
5. Press `Ctrl+F11` in the game to close the connection. Look for `Lua OFF`. To keep the update, save your project and release a new package version.

A map change, a debugging session in progress or a missing handler can block a reload. Check the active map, `Lua EDIT` mode and the installed mod ID. The editor text and installed package file remain separate copies.
