# Your first Lua mod · a visit counter

[Русский](Tutorial.ru.md) · [Complete script](first-visit.lua) · [API 1.5.0 reference](Reference.en.md)

Build `local.firstvisit-1.0.0.svsmod` and try it in an isolated profile. Keep the game closed for the editor exercises.

## 1. Print the map ID

In **Game editor → Scripts**, save your previous work. Choose **New**, set the mod ID to `local.firstvisit` and use version `1.0.0`. Replace the entire template with the following code.

```lua
svs.on("field.enter", function(e)
    print("Map #" .. e.map)
end)
```

**Check** validates syntax. Select `field.enter` as the simulated event and press **F5**. Look for `Map #108001` in the output below the code. A new document uses the lobby as its test map. If you see “No handler for event”, match the event selector to the quoted event name.

`svs.on` registers a function to run when you enter a map. Its parameter `e` is a table of event data. Read the `map` field, join it to the label with `..` and display it with `print`. Keep the literal event name in quotes so Studio can include the subscription in the package.

## 2. Count visits

Replace the entire script again. Register the event only once.

```lua
svs.on("field.enter", function(e)
    local labels = { [108001] = "Lobby" }
    local function caption(id)
        return labels[id] or ("Map #" .. id)
    end
    local visits = (svs.state.get("visits") or 0) + 1
    svs.state.set("visits", visits)
    local line = caption(e.map) .. " / " .. visits
    print(line)
    svs.ui.notify(line)
end)
```

- `local` limits a variable to its enclosing block. The `labels` table associates the numeric key 108001 with Lobby.
- The function `caption` looks up that label. If no entry exists, the right side of `or` supplies a fallback such as `Map #102001`.
- On the first visit there is no stored value. Start with `or 0`, add one and keep the result for the next event with `svs.state.set`. All maps share this counter.
- `print` writes to the log. `svs.ui.notify` requests an in-game notification. Studio shows the command on a line with an arrow.

Choose **Reset**, then press **F5** twice, waiting for each reply. Expect `Lobby / 1` followed by `Lobby / 2`. Reset and press F5 again to see `Lobby / 1`. Reset only clears local preview data. Press **F1** for help on the command at the cursor.

## 3. Save and export

1. Press **Ctrl+S** and check `Scripts/local.firstvisit/` inside your projects folder. The source is in `main.lua`. The ID, version and subscriptions are in `script.json`. If the ID is taken, open the existing file or choose an unused ID containing a dot.
2. Choose **Export** and copy the path from the “Exported package” line. Look for `local.firstvisit-1.0.0.svsmod` under `Lua` in the export folder.
3. To review the contents, choose **Import…** in Scripts. This opens a draft and adds a suffix if the ID is taken. To update the original, open its `main.lua` and bump the version to `1.0.1`.

## 4. Enable and disable the mod

Open **Mods → Import and profiles…** in the manager. Create a separate profile named `Lesson`. Use **Choose packages…** to select these three files for one import.

- `SDK/Runtime/local.svs.extender-1.0.0.svsmod` from Studio
- `SDK/Runtime/local.svs.studio.lua-1.5.0.svsmod` from the same Studio build
- Your `local.firstvisit-1.0.0.svsmod` from step 3

Choose **Preview size**, review dependencies and choose **Import into profile**. In the **Mods** tab the Lesson profile now has three active packages. Clear the checkbox for `local.firstvisit`, review the changes and confirm. Two packages remain active. Check the box to enable the mod again. Clear it when finished. The package stays in the library.

Changing a profile leaves the installed game untouched. An optional game test requires a prepared test client with BepInEx and SvS Fix. With the game closed, apply the enabled profile to that client. Start it and enter a map. Expect a notification with its label or ID and a visit number. Close the client and roll back the deployment afterwards. Local F5 state stays in the editor.

## 5. Separate exercise with a door

Save your counter. In **Map objects**, select a door locator, choose **Object Lua script** and close the 3D window. Keep the generated ID and `object.interact` event. Examine the map number, `e.id` check and the argument to `svs.object.get`. An NPC uses `e.handle` instead. Keep the generated locator numbers separate from character catalog IDs.

Save and press **F5**. For a named locator, look for a notification command containing its name. Increase only the number compared with `e.id` by one and run again. There should be no notification after the new run starts. Restore the original number before saving. Actual interaction requires a separate deployment to the test client.
