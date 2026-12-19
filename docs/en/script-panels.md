# A progress panel with a button

A panel shows a title, current and maximum values, a progress bar and a button. Reuse its key to update the same panel. The UI selects a label language automatically.

## Test three marks without the game

```lua
local function meter(n)
    svs.ui.panel("relay", "Контрольные точки", "Checkpoints", n, 3,
        "Отметить", "Mark")
end

svs.on("field.enter", function(e)
    meter(0)
end)

svs.on("ui.click", function(e)
    if e.key ~= "relay" then return end
    local nextValue = e.value + 1
    print("relay", nextValue, "slot", e.slot)
    if nextValue >= e.maximum then
        svs.ui.close(e.key)
        svs.ui.notify(e.language == "ru" and "Готово" or "Done")
    else
        meter(nextValue)
    end
end)
```

1. Insert the code in a new script. Click **Reset**, select `field.enter` and press `F5`. Look for `ui.panel` with the key `relay`, starting value `0` and maximum `3`.
2. Switch the event to `ui.click`. Two more presses of `F5` produce `relay 1 slot 1` and `relay 2 slot 1`. Each line is followed by a command with the updated value.
3. Press `F5` a third time on this event. Expect `relay 3 slot 1` followed by `ui.close` and `ui.notify` with **Done** in the English UI. Further test clicks do nothing until the next `field.enter`.

The editor does not draw the in-game button. It tracks the first local panel, updates it by that key and supplies slot 1 data during a `ui.click` test. A new `field.enter` clears it before the handler runs. To keep progress across maps use [state](script-state.md) and rebuild the panel after each transition.

## Parameters and limits

| Arguments to `svs.ui.panel` | Purpose |
|---|---|
| `key` | Unique within this mod. Use 1–96 ASCII letters, digits, `.`, `_` or `-` |
| `ru`, `en` | Russian and English titles |
| `value`, `maximum` | Integers. Maximum from 1 to 999,999. Current value from zero through maximum |
| `buttonRu`, `buttonEn` | Two labels for the same button |

All four labels must be nonblank, up to 64 characters each, without control characters. Short titles fit better beside the number. The game uses the SVS Fix menu language when available, otherwise the system UI language. Other languages fall back to English.

## What the player sees

Up to four panels across all mods share the right side of the screen on the field. Use `F1`, `F2`, `F3` and `Insert` or left-click a button when the cursor is visible. The `F11` menu hides panels. They also remain hidden while loading or outside a field.

Only the owning mod receives `ui.click` with `key`, `value`, `maximum`, `slot`, `map` and `language`. Removing a panel belonging to another mod may change your slot. Match by `key`. Calling `svs.ui.panel` again with the same key updates the meter. Calling `svs.ui.close(key)` on your already closed panel is safe.

For simple text, `svs.ui.notify(text)` displays a notice for four seconds. The call `svs.dialogue.say(speaker, text)` shows a name and a line for six seconds. They share a display area, so the second notice can replace the first. For several lines use a [scene with pauses](script-scenes.md).
