# Binding a script to an object or battle graph

The editor can create a Lua draft from a selected locator or an enemy’s rules. A locator draft includes a target and map. A battle draft contains a copy of the combat algorithm and the enemy ID. The resulting script is maintained independently.

## Bind a message to a chest in Planeptower

1. Open map `108001`, **Planeptower · Entrance Floor**, in 3D. Find `MapLocator_TREASURE_3` in the object list. Its number is `3`, type `10` and approximate position `(-49.19, 8, -10.96)`.
2. Select the locator itself. Selecting its zone would create a trigger entry handler. Click **Object Lua script**. The button changes to **Opens after leaving 3D** with number `11000003`.
3. Close the 3D window. **Scripts** opens a bound draft. If a script with this ID is already saved, Studio opens it. Only the last selected binding in one map window waits to open.
4. Keep that binding and replace the code with this handler for the test.

```lua
svs.on("object.interact", function(e)
    if e.map ~= 108001 or e.id ~= 11000003 then return end
    local chest = svs.object.get(e.id)
    if type(chest) == "table" then
        print("target", chest.name, e.id)
    end
end)
```

5. Select `object.interact` and press `F5`. Expect `target MapLocator_TREASURE_3 11000003` in the log. An ordinary blank document without `target` uses the [default test data](script-local.md) and exits at the condition.

The key is `(locatorType + 1) × 1000000 + number`. Check it together with the map number. The same key can appear in another location. The saved project uses an ID such as `local.map108001.object11000003.object.interact`.

| Selection | Generated event | Check |
|---|---|---|
| Zone | `trigger.enter` | `e.id` and `e.map` |
| NPC locator | `npc.interact` | `e.handle` and `e.map`. The handle here belongs to the locator |
| Door, chest, switch, warp | `object.interact` | `e.id` and `e.map` |
| Other supported locator | `field.enter` | `e.map`, then an explicit object query |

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
