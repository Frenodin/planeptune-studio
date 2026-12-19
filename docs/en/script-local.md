# What F5 tests

**Run locally** executes the document against the editor's test data. Each press dispatches one selected event. The log shows messages and prepared commands. Mod state, local quests and panel data can persist between runs. The game stays unchanged.

## Two appearances of the same enemy

Create a document, replace the template, select `enemy.spawn` and click **Reset**.

```lua
svs.on("enemy.spawn", function(e)
    local ref = e.enemy or e.handle
    local foe = ref and svs.enemy.get(ref)
    if type(foe) ~= "table" or not foe.hp then return end
    local key = "scan." .. foe.id
    local n = (svs.state.get(key) or 0) + 1
    svs.state.set(key, n)
    print("sample", n, "HP", foe.hp)
    if n == 2 then svs.ui.notify("Sample complete") end
end)
```

| Action | Expected log |
|---|---|
| First `F5` | `sample 1 HP 288` |
| Second `F5` | `sample 2 HP 288` and the command `→ svs.ui.notify ["Sample complete"]` |
| Third `F5` | `sample 3 HP 288` |
| **Reset**, then `F5` | `sample 1 HP 288` again |

The script stores a counter by ID in `svs.state`. The local variable `n` is recomputed each time. The notification command appears in the log. Editing the code alone leaves the counter intact.

## Data supplied by the editor

A regular new document uses the following test data. It is independent of the SvS save you have open.

| Source | Fields |
|---|---|
| Argument `e` for most events | `map=108001`, `id=110`, `handle=110`, `hero=1`, `enemy=110`, `level=1`, `slot=1`, `damage=1`, `seconds=0` |
| `svs.map.get()` | `id=108001` |
| `svs.battle.get()` | `active=true`, `seconds=0` |
| `svs.hero.get(1)` | `id=1`, `level=1` |
| `svs.enemy.get(110)` | `id=110`, `level=1`, `hp=288`, `maxHp=288` |

Use explicit hero and enemy numbers in this test. The parameterless `svs.hero.get()` and `svs.enemy.get()` have no `current` entry here. For an object query without a [binding](script-graph.md), check `type(obj) == "table"` before reading fields. For example, `svs.object.get(110)` without a target can return `userdata` from a null record.

In a script generated from a battle graph, the project supplies `e.enemy` and the enemy key in the snapshot. A map script changes `map`, `id`, `handle` and the target object. After creating a [panel](script-panels.md), `ui.click` uses its key, value, maximum, language, slot and map. Testing `field.enter` clears the local panel.

## Where the simulation ends

- **Check** compiles the text. Run it to catch duplicate subscriptions, invalid arguments and attempts to read missing fields.
- `F5` shows queued commands. Damage or healing leaves the next HP test record unchanged. The timer never advances on its own, `battle.end` has no actual battle outcome and `battle.hit` lacks a full target and prior HP.
- **Reset** clears output, current metrics, local state, quests and panel. Creating or opening a document also starts a clean test. Clear [profiler](script-profile.md) samples separately in its own window.
- Use the [command line](script-worker.md) for custom input. For live scene fields, see the [stand console](script-console.md) and [event list](script-events.md).
