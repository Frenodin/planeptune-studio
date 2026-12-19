# Your first Lua script in Planeptune Studio

In a single local test you can subscribe to an enemy spawn, read its HP and print a result. All you need for this exercise is **Game editor → Scripts**. The built-in worker uses Lua 5.4 and Studio API 1.5.0. You can leave the game closed and the mod uninstalled.

## Create studio.scout

You can [download scout.lua](../wiki/examples/scout.lua) and paste its contents in step 3.

1. Open **Scripts**. Save any document you are already editing. Click **New** or press `Ctrl+N`.
2. Set the ID to `studio.scout` and version to `1.0.0`. If this project exists, open it from **In project** or choose another ID such as `studio.scout2`.
3. Leave **Live stand** unchecked. Replace the entire template with the following code.

```lua
svs.on("enemy.spawn", function(e)
    local foe = svs.enemy.get(e.enemy)
    if not foe or not foe.hp then return end
    local tag = foe.hp < 300 and "Scout" or "Guard"
    print(tag .. " #" .. e.enemy .. " / " .. foe.hp .. " HP")
end)
```

4. Click **Check**. The **Syntax OK** status means the text parses as Lua.
5. Choose `enemy.spawn` in the simulated event list. Click **Run locally** or press `F5`.
6. Expect `Scout #110 / 288 HP` in the log. Save with `Ctrl+S`. Studio creates `Scripts/studio.scout/main.lua` and `Scripts/studio.scout/script.json` under the projects folder.

The local example supplies Dogoo's number `110` in `e.enemy`. The function `svs.enemy.get` reads its record from the test snapshot. The condition `288 < 300` selects the `Scout` label. Change the threshold to `280` and press `F5` again. Expect `Guard #110 / 288 HP`. The HP value itself stays the same.

## Prepare a handler for the game

[Download the version that handles in-game events](../wiki/examples/scout-runtime.lua)

The built-in test includes extra fields. In the game, `enemy.spawn` supplies `id`, `handle` and `map`. If two Dogoos share a map, use the `handle` for the specific instance. For a version that works with both data sources, replace the previous script with this block.

```lua
svs.on("enemy.spawn", function(e)
    local ref = e.enemy or e.handle
    if not ref then return end
    local foe = svs.enemy.get(ref)
    if not foe or not foe.hp then return end
    local tag = foe.hp < 300 and "Scout" or "Guard"
    print(tag .. " #" .. foe.id .. " / " .. foe.hp .. " HP")
end)
```

Choose `enemy.spawn` again and press `F5`. The local log should show the same result. In the game, output depends on the enemy detected. See the [world snapshot](script-snapshots.md) to inspect data and [projects and packages](script-packages.md) for distribution.

## If the line is missing

- **No handler for event** means a different event is selected. A new document normally starts with `field.enter`.
- If an error appears, click the status. To inspect values, set a [breakpoint](script-debug.md) on the line containing `local tag`.
- If the document has two `svs.on` calls for the same event, keep one block. A script can register one handler for each of the [21 events](script-events.md).

For another exercise, try [repeated calls with state](script-local.md) or [binding a map object](script-graph.md).
