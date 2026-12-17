# Debugging and upgrading mods · Lua 1.5.0

[Русский](Debug.ru.md) · [First mod](Tutorial.en.md) · [Reference](Reference.en.md)

Save your work. Start a fresh draft for each exercise and replace the entire script between blocks. Use Check and then F5 with the specified event. Read the output below the code. In adapter logs look for lua.error, lua.log and lua.done with your mod ID. Check validates syntax. Run the handler to detect runtime errors.

The first four pairs show the problem followed by the fix. For a closer look set a breakpoint with F9 on an executable line of the corrected example. Start Debug and step with F10. Shift+F5 ends the pause.

## 1. Unclosed call

Select field.enter. The first block lacks a closing parenthesis after end. Look for expected and a main.lua line number. The corrected version prints 108001 in a fresh document. Skip export for broken code. After disabling the corrected version the next entry should produce no 108001 line from this mod.

```lua
svs.on("field.enter", function(e)
    print(e.map)
end
```

```lua
svs.on("field.enter", function(e)
    print(e.map)
end)
```

## 2. Missing ID

Run field.enter. Reading hp on nil fails with attempt to index a nil value. The second version checks for a target and prints 288 for the sample Slaynu. An empty snapshot produces No target. For a particular instance use the handle from enemy.spawn. Disabling the script stops both outputs.

```lua
svs.on("field.enter", function()
    print(svs.enemy.get(999999).hp)
end)
```

```lua
svs.on("field.enter", function()
    local enemy = svs.enemy.get(110)
    if enemy then print(enemy.hp) else print("No target") end
end)
```

## 3. Duplicate handler

Run field.enter. Expect duplicate event handler even if the syntax check passed. Combine both actions into a single function. Expect A followed by B once each. Neither line should appear after disabling the script.

```lua
svs.on("field.enter", function() print("A") end)
svs.on("field.enter", function() print("B") end)
```

```lua
svs.on("field.enter", function()
    print("A")
    print("B")
end)
```

## 4. Missed timer

Ticks occur about once per second and can carry fractional times. Try timer at 0, 4.9, 5.2 and 5.4 seconds. The first example never prints Due. The fix prints Due once at 5.2 and moves the next deadline forward. Entering a map resets the previous schedule.

F5 supplies seconds = 0. For a manual test temporarily assign each value to e.seconds inside the handler, for example 5.2. Run again without resetting. Remove the assignment before export. After disabling the script wait past the next deadline and verify no new Due lines appear.

```lua
svs.on("timer", function(e)
    if e.seconds == 5 then print("Due") end
end)
```

```lua
svs.on("timer", function(e)
    local due = svs.state.get("due") or (e.seconds + 5)
    if e.seconds >= due then
        print("Due")
        due = e.seconds + 5
    end
    svs.state.set("due", due)
end)
svs.on("field.enter", function()
    svs.state.set("due", nil)
end)
```

## 5. Keep progress across versions

Enter the first block with ID local.progress and version 1.0.0. Run field.enter. Replace the code in the same document without resetting and set version 1.1.0. Expect Migrated and 3. Repeating produces only 3. Renaming old to count without migrating would have returned nil.

Back up the test slot and its corresponding PlaneptuneLua data before a live upgrade. Keep the mod ID and schema version key. A new ID has independent state. Disabling the script stops output. Re-enabling version 1.1.0 in the same slot should still log 3 without repeating the migration. Rolling back code alone cannot restore a deleted key.

```lua
svs.on("field.enter", function()
    svs.state.set("old", 3)
    svs.state.set("v", 1)
    print("v1")
end)
```

```lua
svs.on("field.enter", function()
    if svs.state.get("v") == 1 then
        svs.state.set("count", svs.state.get("old"))
        svs.state.set("old", nil)
        svs.state.set("v", 2)
        print("Migrated")
    end
    print(svs.state.get("count"))
end)
```

## 6. Sender and receiver

Use IDs local.lesson39 and local.lesson40 for the two documents respectively. Start with only the first enabled. The adapter reports unknown recipient. Enable both and trigger field.enter. Look for Received 108001 on map 108001 in the receiver log. Disabling the sender stops delivery. Disabling only the receiver brings back the error. Disable the sender first when retiring the pair.

F5 shows the message.send request without delivering it to another document. Use a shared session for delivery. Verify IDs after creating copies. Avoid unconditional replies. Message chains are limited to eight hops.

```lua
svs.on("field.enter", function(e)
    svs.message.send("local.lesson40", "map", tostring(e.map))
end)
```

```lua
svs.on("message", function(e)
    if e.sender == "local.lesson39" and e.name == "map" then
        print("Received", e.value)
    end
end)
```

## Check after disabling

Close the test client, uncheck the mod in Mods, apply the changed profile to the test client and repeat the event after restarting. Compare new lines for the target ID. Old logs and slot data remain. The svs.mod.disable() command lasts until restart. Reset in Studio clears local preview state. Roll back the deployment to restore the original client.
