# Breakpoints and variables

Local debugging pauses a simulated event before the marked line runs. The stand debugger waits for a real event in an installed mod. Both modes show local variables and let you compare state before the call with state at the current line.

## Step through a state write

Create a document, choose `enemy.spawn` and leave **Live stand** unchecked. This script estimates how many hypothetical hits of 25 HP would cover the current health. It deals no damage.

```lua
svs.on("enemy.spawn", function(e)
    local ref = e.enemy or e.handle
    local foe = ref and svs.enemy.get(ref)
    if type(foe) ~= "table" or not foe.hp then return end
    local quota = math.ceil(foe.hp / 25)
    svs.state.set("quota", quota)
    print("hits", quota)
end)
```

1. Click **Reset**. Put the caret on line 6 at `svs.state.set` and press `F9` or click its number. A `●` marks the breakpoint.
2. Click **Debug**. In **Variables**, look under **Locals** for `ref = 110`, `foe.hp = 288` and `quota = 12`. **Before call** and **Current state** are still empty.
3. Click **Step** or press `F10`. The highlight moves to line 7. **Current state** now shows `quota = 12` and **Before call** stays empty.
4. Click **Continue** or press `F5`. The log shows `hits 12`. Start debugging again. At the beginning of the second call, `quota` is already saved.
5. To cancel a paused local call, click **Stop** or press `Shift+F5`. The editor discards the result of that call. Press `F9` again to remove an unwanted breakpoint.

Code and the main document controls are locked during a pause. The pane shows up to 64 locals. Tables show the first 12 fields without recursive expansion, strings up to 256 bytes. For a nested field, assign it to a local variable and pause below the assignment.

## Intercept one call on the stand

1. Prepare the [stand connection](script-console.md) with `Ctrl+F11`. Verify that the editor text matches the active source for this ID. The comparison normalizes Windows line endings and the leading UTF-8 mark.
2. Select an event to which the mod subscribes. Set 1 to 128 breakpoints on executable lines. Enable **Live stand** and click **Attach**.
3. Wait for **Waiting for live event**. Trigger the event in the game. If it already occurred before attaching, trigger it again.
4. Check the paused values. Use `F10` and `F5`. After one handler finishes, attach again to repeat the test.

The selected mod's call pauses. The game and other mods continue running. Up to 64 events can be deferred for this mod and repeated timers are combined. Changing maps can cause a stale result to be discarded.

**Detach** or `Shift+F5` on the stand releases the debugger. A handler that already started continues and can apply game commands. If contact is lost for about eight seconds, the debugger also detaches.

## If execution does not pause

Check the selected event, any early `return` and the line number. Comments and blank lines may never trigger a stop. For **Source differs from the installed script**, open the installed source or [reload it](script-console.md) and attach again. If the debugger is busy, end the previous connection.
