# Scenes, camera, sound and effects

A scene combines presentation commands and waits in one sequence. The worker validates the entire sequence, then the adapter runs its steps on the field. Waits do not count against Lua handler execution time.

## Show a warp point

The `MapLocator_WARP_1` locator on map `108001` sits at `(-136, 10, 0)`. For a practice shot, place the camera four units along positive X and two units higher. This is a command calculation example. Visibility and obstructions at the proposed camera position still require a separate check.

```lua
svs.on("field.enter", function(e)
    if e.map ~= 108001 then return end
    local ui = svs.ui.get()
    local title = ui and ui.language == "ru" and "Переход" or "Warp"
    svs.scene.begin("relay.warp")
    svs.scene.shot(-132, 12, 0, -136, 10, 0, 0.8)
    svs.scene.wait(1.0)
    svs.ui.notify(title)
    svs.scene.wait(2.5)
    svs.scene.finish()
end)

svs.on("scene.end", function(e)
    if e.key == "relay.warp" then
        print("warp", e.reason)
    end
end)
```

1. Press `F5` on `field.enter`. Look for one `scene.play` command keyed `relay.warp` containing four steps. The standard test lacks `ui.current`, so the caption will be `Warp`.
2. Change the first wait from `1.0` to `0.01` and repeat. Expect a duration error. Restore `1.0`. The 0.8-second camera move does not block the queue. The first wait allows one second for it, then another 2.5 seconds for the caption.
3. To test the second handler send the [worker](script-worker.md) a `scene.end` event with `data = {"key":"relay.warp","map":108001,"reason":"skip"}`. Expect `warp skip`. Inspecting the command queue locally does not generate this event.

## Build a sequence

- Start with `svs.scene.begin(key)` and close with `svs.scene.finish()`. The key follows the [state key limits](script-state.md). A handler may contain one scene with no nesting. Finishing must be the final queued command.
- Include at least one `svs.scene.wait(seconds)`. Each wait lasts at least 0.05 seconds and the sum cannot exceed 60 seconds. The 32-command limit applies before steps are combined.
- In `svs.scene.shot(x, y, z, targetX, targetY, targetZ, seconds)` the first triple is the camera destination and the second is its look target. Keep the two points at least 0.1 units apart. The transition takes 0.05–10 seconds. Position and orientation blend together.
- `svs.camera.focus(x, y, z, seconds)` turns the main camera toward a point for 0.05–60 seconds without moving it. In a scene it cancels the current camera transition. Outside a scene an active focus prevents a scene from starting.

## Allowed steps

| Call | Requirements |
|---|---|
| `svs.dialogue.say(speaker, text)` and `svs.ui.notify(text)` | Display a [temporary notice](script-panels.md). Add a wait for reading before the next step |
| `svs.animation.play(hero, state)` | Requires an active hero with that state on animator layer 0. The crossfade takes 0.12 s. A clip name in an external catalog alone does not establish that the state exists |
| `svs.sound.play(cue)` | A system effect from `GameSoundHeader.EnumSeCueSystem` excluding `MAX` and `INVALID`. String names are case-sensitive. An audio file path will not work |
| `svs.effect.play(name, x, y, z)` | An already prepared `GameEffect` must have this exact name. The call cannot load a file |

These steps and `camera.focus` also work individually. Panels, item grants and actor movement cannot go inside the sequence.

## Starting and ending on the field

A ready field, UI, camera and controlled hero are required. Pause, combat, a game event, an active focus or another scene blocks startup. The adapter temporarily pauses player and camera control. On exit it restores camera position and rotation, saved animator states and the previous notice.

Use `Backspace` to skip. A separate handler can cancel its own scene with `svs.scene.cancel("relay.warp")`. The owner receives `scene.end` with `complete`, `cancel`, `skip`, `timeout` after 65 seconds or `failed`. A field change or unloading the mod may end the scene without an event. Look for `lua.scene` with `begin`, `step` and `end` in the log.
