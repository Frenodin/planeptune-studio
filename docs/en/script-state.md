# Mod state and messages

Every invocation gets a fresh Lua environment. Persist a number between events with `svs.state.set`. Send a message to another mod by its ID. Within one mod each event name accepts a single handler.

## Count visits

```lua
svs.on("field.enter", function(e)
    local key = "visits." .. e.map
    local count = (svs.state.get(key) or 0) + 1
    svs.state.set(key, count)
    print("map", e.map, "visit", svs.state.get(key))
end)
```

In a new script run `field.enter` twice with `F5`. Expect `map 108001 visit 1` followed by `map 108001 visit 2`. Call `svs.state.set("visits.108001", nil)` to clear just this value. For a fresh test [reset local state](script-local.md).

A state write is visible immediately in the handler. Commands that affect the world still have to wait for the handler to finish. If it fails, the new state is discarded.

| Parameter | Accepted values |
|---|---|
| Key | 1–96 ASCII letters, digits and `.`, `_`, `-` |
| Value | A string up to 2,048 UTF-8 bytes, a finite number or a boolean |
| Absent value | Reads return `nil`. Writing `nil` removes the key |
| Per mod | Up to 256 keys and 32,768 bytes of serialized JSON |

Keep the key space bounded. In a long game one counter per map could exceed 256 entries. Split a small table into values such as `last.map` and `last.visit`. For progress with a reward, use the [quest book](script-quests.md).

## Report a sighting between two mods

Create `studio.lookout`. It sends a map number as a string when enemy 110 appears.

```lua
svs.on("enemy.spawn", function(e)
    if e.id == 110 then
        svs.message.send("studio.notebook", "sighting", tostring(e.map))
    end
end)
```

Create a second project named `studio.notebook`. It receives messages directed to this ID. Checking sender and name lets it distinguish this report from other messages.

```lua
svs.on("message", function(e)
    if e.sender ~= "studio.lookout" or e.name ~= "sighting" then return end
    local map = tonumber(e.value)
    if not map then return end
    svs.state.set("last.sighting", map)
    print("recorded", map)
end)
```

1. In the first project run `enemy.spawn`. Look for the three arguments of `message.send` in the queue — `studio.notebook`, `sighting`, `"108001"`.
2. To test the second separately send the [worker](script-worker.md) a `message` event with `data` set to `{"sender":"studio.lookout","name":"sighting","value":"108001"}`. Expect `recorded 108001`. Running `F5` in two documents does not relay messages between them.
3. For live delivery both packages must be active and the receiver must subscribe to `message`. Otherwise the log can report `unknown recipient`. Check the message name before replying. A chain can go up to eight hops deep.

Recipient and message name follow the key rules. The value is a nonblank string up to 2,048 bytes. The handler receives a table `e` with strings `sender`, `name` and `value`.

## Where state lives

Once a save is associated with the game session, the adapter uses `PlaneptuneLua/<save filename>/<mod id>.json` under that save's directory. The `.sav` extension stays in the directory name. Slots have separate files. Before this association state stays in memory. A context switch clears queued work and cached state.

After a temporary file write failure the adapter retries the write without running the handler again. Look for `lua.retry`, `lua.saved` and `lua.error`. Keep the corresponding Lua data and separate quest book with a save when moving it.

The command `svs.mod.disable()` removes this mod's subscriptions for the current session, clears its panels and releases its routes and scene. The remaining commands from that mod in the response are skipped. To keep it disabled use [package management](script-packages.md).
