# Binding a script to an object or battle graph

A map object needs a map ID, a locator key and an event type. A combat graph supplies a copy of the rules and the enemy ID. Each resulting script has its own version.

## Find the chest in Planeptower

1. Open **Map objects** → `108001`, **Planeptower · Entrance Floor**. In detailed mode, find `MapLocator_TREASURE_3`. Its number is `3`, type `10` and approximate position `(-49.19, 8, -10.96)`.
2. Select the locator itself. The row with `collider_interact_` represents its zone. Scroll down in the properties pane on the right to **Object Lua script**.
3. Click the button. Record the key `11000003` next to **Opens after leaving 3D**. Click **Back** to leave the map.

> **0.1 Beta.1 limitation.** In Map objects the label changes, but you may still see the previous document on return. Studio hides the map window for reuse while the handoff waits for the window to close. Check the document ID before editing. The two files below provide a reproducible way to try the binding.

The key is `(locatorType + 1) × 1000000 + number`. For this chest, `(10 + 1) × 1000000 + 3 = 11000003`. Check the map number too. The same key can appear in another location.

| Selection | Generated event | Check |
|---|---|---|
| Zone | `trigger.enter` | `e.id` and `e.map` |
| NPC locator | `npc.interact` | `e.handle` and `e.map`. The handle here belongs to the locator |
| Door, chest, switch, warp | `object.interact` | `e.id` and `e.map` |
| Other supported locator | `field.enter` | `e.map`, then an explicit object query |

## Load a complete binding and test with F5

1. In your [projects folder](settings.md) create an empty `Scripts/guide.chest` directory. If the name is taken, keep your work in a separate backup and avoid overwriting it.
2. Download [script.json](../wiki/examples/script.json) and [main.lua](../wiki/examples/main.lua) into that directory. Check both file names and extensions. Studio reads `target` from the adjacent `script.json` when the opened file is named `main.lua`.
3. In **Scripts**, open **In project** and select `guide.chest`. You can also use **Open…** to open `main.lua` directly. Clear **Live stand**, select `object.interact` and click **Reset**, then press `F5`.
4. Expect `target MapLocator_TREASURE_3 11000003` in the log. Exporting produces `Export/Lua/guide.chest-1.0.0.svsmod` with two payload files. In-game use requires the [Lua runtime](script-packages.md).

### What script.json supplies

The `target` object provides the local test data. The logged name comes from this object. This checks the condition and the API call. An actual interaction with the chest in the game needs its own test.

```json
{
  "format": 1,
  "id": "guide.chest",
  "version": "1.0.0",
  "enabled": true,
  "order": 0,
  "events": [
    "object.interact"
  ],
  "target": {
    "map": 108001,
    "id": 11000003,
    "name": "MapLocator_TREASURE_3",
    "event": "object.interact"
  }
}
```

### How main.lua works

```lua
svs.on("object.interact", function(e)
    if e.map ~= 108001 or e.id ~= 11000003 then return end
    local chest = svs.object.get(e.id)
    if type(chest) == "table" then
        print("target", chest.name, e.id)
    end
end)
```

In a [new, unbound document](script-local.md) the default `e.id` is `110`. Pasting only `main.lua` causes the handler to return before `print`. To target another chest, copy the project under a new ID, check the map, key and name in `target`, then update both numbers in the Lua condition.

## Convert two rules to Lua

In **Encounter → Custom mechanics → Logic graph**, use Dogoo `#110` for the example. Begin with an empty graph. Click **+ Rule** twice, connect **Out** on the first node to the input of the second, and set these fields.

| Node | Start | Signal | Action | HP ≤ % | Amount % | Delay (s) | Uses |
|---|---|---|---|---:|---:|---:|---:|
| 1 | Battle start | HP loss | Recover % | 55 | 18 | 1 | 1 |
| 2 | After #1 | Timer | Set HP to % | 80 | 62 | 3 | 1 |

1. Click **Simulate**. The graph simulator uses a maximum of 100 HP and sets HP to 50 at one second. The first rule restores HP to 68. At four seconds the second sets it to 62. The result at ten seconds is 62 HP.
2. Choose **Create Lua script**. Studio opens a draft named `local.logic.enemy110` or a free variant of that ID. The default event is `battle.start`. **Apply** in the graph itself saves rules into the encounter project.
3. Inspect the handlers for `battle.start`, `battle.hit` and `timer`. The first resets the previous sample and counters. The others compare actual HP with the last sample and update timers. When the result changes, one `svs.battle.hp` command is queued.
4. With `F5` the enemy stays at 288 HP and time 0. Use the [worker](script-worker.md) for your own data. With a maximum of 288, a drop to 144 at one second and no further hits, expect commands setting HP to 196 and then 179.

## Conversion limits

The graph accepts up to 12 rules. Generated scripts look up the enemy by ID. With several copies of the same enemy, check the target and use an [instance handle](script-snapshots.md) for custom logic. Hit events and a one-second timer sample HP at a different frequency from built-in encounter rules.

Save the original graph with **Save file…** before conversion. Arbitrary Lua cannot be imported back as nodes. Check the active encounter rules and separate Lua package to avoid applying one mechanic twice. See the [graph editor](world-rules.md) for JSON and Python exchange.
