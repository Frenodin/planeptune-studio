# Planeptune Lua 1.5.0

[Debug and upgrade](Debug.en.md) · [Graph, Python or Lua](../../gui/SDK/Routes.en.md) · [Build your first Lua mod](Tutorial.en.md) · [API reference](Reference.en.md)

## Live stand console

Apply Lua 1.1.5 and an enabled script to the shared test stand. Open a map and press Ctrl+F11 in the game. Look for the Lua DEV notice. In Scripts enter the active mod ID, select Live stand and run `print(svs.map.get().id, svs.hero.get().hp)` with Enter. The result shows the mod ID, map and HP. Use `print(svs.state.get("visits"))` to read that mod's value for the current save slot.

Commands are read only. F5 stays local. If disconnected, the editor keeps the input. Press Ctrl+F11 in the game again to disable access. Clearing Live stand only switches the editor input. Access starts disabled on every launch. Other local applications under the same Windows account can query the console while it is enabled.

## Live breakpoint

With Lua 1.1.6 or later, enable Live stand. Open the installed source, specify the active mod ID and choose an event. Press F9 on an executable line in the handler, click Attach and trigger the event in game. F10 steps, F5 continues, Shift+F5 detaches and lets the handler finish. Each attachment covers one invocation. Other mods keep running. Repeated timers for the paused mod are coalesced. Lost connections resume after eight seconds. Changing maps or slots discards stale results.

## Variables

Lua 1.1.8 shows the current frame at each local or live breakpoint. The title identifies the mod, event and next line. Press F10 to compare values after that line runs. Before call shows the state at handler entry. Current state includes pending svs.state.set changes. Detaching clears the pane. Locals are capped at 64 entries and 24 KiB with previews of up to 256 bytes per string and 12 fields per table. Nested tables are not traversed.

## Hot reload

Use Lua 1.1.7 or later on the shared stand. In game press Ctrl+Shift+F11 for Lua EDIT. Select Live stand, enter the active mod ID and click Reload on stand. Syntax or registration errors leave the last working code in place. Handler bodies can still fail when an event fires. The replacement is in memory only. State persists in the test slot. Save and export a new version separately for permanent changes.

Other applications under the same Windows account can submit scripts while Lua EDIT is enabled. Press Ctrl+F11 to close access. This keeps the current code running. To revert, apply the previous source or restart the stand.

## In-game panels

Open [panel.lua](panel.lua) for an example. Use a single runtime package, version 1.2.0 or later within major version 1. Older 1.1 scripts are still readable. New exports require runtime 1.2.

Use `svs.ui.panel(key, titleRu, titleEn, value, maximum, buttonRu, buttonEn)` to create or update an indicator with a button. Use integers from zero to a positive maximum up to 999999. Keep labels short, at most 64 characters. Press the key on the button (F1, F2, F3 or Insert) or click with a visible pointer. The owner receives `ui.click` with key, value, maximum, slot, map and language. Labels follow SVS Fix. The current locale is in `svs.ui.get().language`.

Up to four panels are shared by all scripts. Names are scoped by mod. Use `svs.ui.close(key)` to close your panel or `svs.mod.disable()` to unload your own script until restart. This keeps the profile and saved state intact. Create panels in field.enter, since changing maps clears them.

## Getting started

Install SvS Fix and BepInEx. Import the shared Extender and Studio Lua packages from SDK/Runtime into a single profile. Signed manifest versions may differ from filenames. Open Game editor → Scripts. Choose New or open a Lua example from this folder, assign a unique dotted ID and save with Ctrl+S. Files live under Scripts/<ID> in your project.

Use literal event names in svs.on("field.enter", function(e) … end). Check only compiles. F5 previews a simulated event offline. Try print(2+2) in the console. Ctrl+Space completes calls. F9 toggles a breakpoint. Click Debug, step with F10, resume with F5 or stop with Shift+F5. Reset clears preview state. Watch file reloads valid external edits while the tab is open without execution. To update the game, export a new version, apply the profile and restart. Import opens a verified Lua package as a draft. Install only trusted mods.

Select a locator in 3D, choose Object Lua script and leave the map to edit the draft. Its handle is (type + 1) × 1000000 + number. Use the handle from enemy.spawn to distinguish repeated enemies. Create Lua script in the battle graph converts rules into battle events and a one-second timer. Avoid running two copies of the same rules.

See API.json for events, domains and signatures. i is a positive integer, k a signed change, n a coordinate or duration, s a string and b a boolean. Reads such as svs.hero.get(id) return snapshot tables or nil. Use literal IDs in inventory.get, skill.get and quest.get. Changes are applied after a successful handler. A failed operation does not undo earlier Unity operations. Only active scene resources can move or play. Stat changes last until the game recalculates stats. Skill and EXE grants require the hero's DbUnlock and level. NEXT requires an installed NEXT form and a ready HDD actor in battle. Form values are normal, hdd and next. Quest start requires an available quest. Dialogue is displayed as an overlay. Battle commands adjust enemy HP directly.

svs.state.set stores a number, string or boolean next to the loaded save. Pass nil to delete. Before a slot loads, state is in memory. Different mods use separate files. The message event receives sender, name and value. Message chains stop at depth 8.

Limits per invocation include 128 KiB source, 8 MiB Lua memory, one million instructions and 32 commands. State allows 256 keys and 32 KiB per mod. File, network and native module access is unavailable. Check the BepInEx log for svs.lua, lua.error and lua.done. Microseconds and memory measure the Lua invocation.

## Compatibility and events

Use only one Planeptune Lua runtime per profile. Replace the old package, apply the profile and restart the game. Existing script packages requiring >=1.1.0 remain compatible.

- battle.start fires during setup. Check svs.battle.get().playing for the active phase. battle.hit follows the actual loss of HP and supplies source, target, skill, before, hp and damage. Direct HP edits do not count as hits.
- battle.end supplies e.map and e.result. A victory on return to the field reports VICTORY. A missing result at shutdown reports UNKNOWN. svs.battle.get().active is already false in this handler.
- Use the NPC slot or handle returned by svs.npc.get() for movement. npc.interact reports the database ID and the map locator handle.
- For story scenes dialogue.line gives the text in e.text and speaker in e.second. print accepts missing fields as nil. Commands still validate their arguments.
- camera.focus temporarily rotates the game camera. effect.play positions the playback instance. The scene must already have the effect loaded.

## Streak example

Copy [streak.lua](streak.lua) into your mod's main.lua and subscribe to field.enter and ui.click. Use Lua runtime 1.2.0 or later within 1.x. On a field map, the first button records one action. After five actions the next one starts a new streak at one. The second button disables the mod until restart. The keys are F1 and F2 when no other panels are present.

Progress belongs to the save slot and mod ID. Keep the same ID when updating. On first entry the script migrates the old count into streak and best. Later entries read the saved values. An unknown version or invalid score stops the handler and logs an error, preserving the original state.

## Field routes

Use [patrol.lua](patrol.lua) with field.enter and timer. It sends a Dogoo to two waypoints once per visit to map 101001. For an NPC use svs.npc.get(1) with its slot number, check that the model exists and pass its handle to svs.npc.route. For groups of identical enemies use the handle from enemy.spawn to choose an instance.

Runtime 1.3.0 supports svs.enemy.route(handle, speed, x1, y1, z1, x2, y2, z2) and svs.npc.route with the same arguments. Speed is 0.1 to 8 m/s, total distance up to 40 m, planned duration up to 30 seconds. Supply two world positions in an open area. Travel follows straight segments with no obstacle avoidance or walkability check. Repeat the destination for a single target.

A new route from the same mod changes the destination. Use svs.enemy.resume(handle) or svs.npc.resume(handle) to return control early. Other mods cannot replace the route. Handler failure, reload or disable clears that mod's routes. Changing map or slot, entering combat, losing the instance or reaching the timeout also ends the override. The actor stays at its current position. This does not change combat AI or spawn points.

## Dynamic quest

In runtime 1.4.0 [Watch duty](watchpost.lua) starts on entry to map 101001. Subscribe to field.enter, ui.click and inventory.changed. The mod panel offers a radio check, a report and item 200502. This mod quest has its own panel and leaves the SvS story database unchanged.

- svs.quest.create(key, ru, en, total, item, count) returns true on creation. Reusing the key returns false and keeps progress. Titles can change, objective length and reward are fixed after creation.
- svs.quest.status(key) returns a copy with ru, en, stage, total, item, count and claimed, or nil for an unknown key. Each mod ID has its own keys and up to 64 quests.
- svs.quest.advance(key, expected) increments the current stage only if it matches expected. Stages start at zero. Use the stage from the original event to avoid advancing twice on repeats.
- svs.quest.claim(key) requests a reward at the final stage. Make it the last action in the handler. Early or duplicate claims return false. If the game rejects the action, for instance when the inventory is full, the claim remains available. Use inventory.changed for confirmation. One claim per handler.

Progress is saved with each manual save or autosave. Transfer the .sav and its matching .sav.svsquests.json together. A hash mismatch blocks the quest book. A missing file starts a new book. The local editor preview keeps stages until reset or document change and uses the first panel for ui.click.

## Field scene

Runtime 1.5.0 includes [Lookout](lookout.lua) for Nepgear 5 on map 101001. Subscribe to field.enter, ui.click and scene.end. Use the first panel to start the scene and press again to cancel. Backspace skips a running scene.

- svs.scene.begin(key) opens a sequence. It accepts animation.play, camera.focus, dialogue.say, ui.notify, sound.play and effect.play. Choose an animation available on the current model.
- svs.scene.shot(x,y,z,tx,ty,tz,seconds) moves the camera to the first point and aims at the second. Use world coordinates and a transition time between 0.05 and 10 seconds. Keep the camera path clear of geometry.
- svs.scene.wait(seconds) delays further actions. Each wait must last at least 0.05 seconds, up to 60 seconds total. Allow enough time for a transition before the next action.
- svs.scene.finish() closes the sequence. Use it as the final command in that handler. Nested and concurrent scenes are unsupported.
- svs.scene.cancel(key) stops your mod's scene from a separate handler. The scene.end event supplies e.key, e.map and e.reason. Reasons include complete, cancel, skip, failed and timeout.

Completion, cancellation or unload restores movement, camera and the previous animator state. Map changes and mod unload suppress callbacks from the old scene. Short effects and sounds can finish playing. Local preview shows the sequence. Camera and model playback require the game.

## Command reference

Open the [Lua reference](Reference.en.md) or press F1 on the Scripts tab. Type part of a method name, press Ctrl+Space and select a suggestion. F1 opens its reference entry. Copy example leaves your current script intact. Paste into a separate draft, select the indicated event and press F5.
