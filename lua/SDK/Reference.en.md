# Planeptune Studio · Lua 1.5.0

Paste an example into an empty script, select the indicated event and press F5. The check runs locally. Replace IDs, coordinates and resource names before export.

? marks an optional argument. int+ is positive, int ranges from −999999 to 999999, number from −100000 to 100000. A scalar is a number, string or boolean.

[Tutorial](Tutorial.en.md) · F1 opens the same articles in Studio. Keys contain 1–96 ASCII letters, digits or . _ -. uint ranges from 0 to 4294967295, int+ up to 2147483647. Queue up to 32 commands per handler. Snapshots stay fixed during a call.

## Methods

### svs.animation.get

`svs.animation.get(id?)` · uint?

Usually empty. Use animation.play for playback. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · This is not a catalog search. Test for data before reading fields.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.animation.get()
    print(data ~= nil)
end)
~~~

### svs.animation.play

`svs.animation.play(hero, state)` · int+, string

Play an existing hero animator state.

Result · Queues a command and returns no values.

Common mistake · A file path cannot select a state. Check the state name on this hero’s animator.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.animation.play(5, "10021_DG_StnbyMotion_Start_C0500")
end)
~~~

### svs.battle.damage

`svs.battle.damage(handle, amount)` · int+, int+

Reduce enemy HP during battle only.

Result · Queues a command and returns no values.

Common mistake · Zero damage fails. Use a live target handle and positive damage.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · enemy.spawn

~~~lua
svs.on("enemy.spawn", function(e)
    svs.battle.damage(e.handle, 1)
end)
~~~

### svs.battle.get

`svs.battle.get(id?)` · uint?

Battle state and elapsed seconds. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Omit the argument for the current snapshot. Index 0 selects a separate record.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.battle.get()
    print(data ~= nil)
end)
~~~

### svs.battle.hp

`svs.battle.hp(handle, hp)` · int+, int+

Set a living enemy’s positive HP in battle, capped at its maximum.

Result · Queues a command and returns no values.

Common mistake · Zero fails. Use HP between 1 and the living target's maximum.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · enemy.spawn

~~~lua
svs.on("enemy.spawn", function(e)
    svs.battle.hp(e.handle, 100)
end)
~~~

### svs.camera.focus

`svs.camera.focus(x, y, z, seconds)` · number, number, number, number

Aim the camera at a point for 0.05–60 seconds.

Result · Queues a command and returns no values.

Common mistake · Milliseconds give the wrong duration. Supply 0.05 to 60 seconds.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.camera.focus(0, 1, -40, 2)
end)
~~~

### svs.camera.get

`svs.camera.get(id?)` · uint?

Main camera position and field of view. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Omit the argument for the current snapshot. Index 0 selects a separate record.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.camera.get()
    print(data ~= nil)
end)
~~~

### svs.dialogue.get

`svs.dialogue.get(id?)` · uint?

Line data in the dialogue.line handler. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Outside dialogue.line the line can be absent. Check the result first.

F5 uses test data. Live entries depend on the scene.

F5 · dialogue.line

~~~lua
svs.on("dialogue.line", function(e)
    local data = svs.dialogue.get()
    print(data ~= nil)
end)
~~~

### svs.dialogue.say

`svs.dialogue.say(speaker, text)` · string, string

Display a speaker and line as a notification.

Result · Queues a command and returns no values.

Common mistake · Blank speaker or line fails. Supply both strings.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.dialogue.say("Nepgear", "Hello!")
end)
~~~

### svs.effect.get

`svs.effect.get(id?)` · uint?

No persistent effect snapshot. Use effect.play for playback. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · This is not a catalog search. Test for data before reading fields.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.effect.get()
    print(data ~= nil)
end)
~~~

### svs.effect.play

`svs.effect.play(name, x, y, z)` · string, number, number, number

Play an instance of a loaded effect.

Result · Queues a command and returns no values.

Common mistake · A filename is insufficient. The effect must be loaded in the current scene.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.effect.play("EF_BT_CO_003", 0, 1, -40)
end)
~~~

### svs.enemy.get

`svs.enemy.get(handle?)` · uint?

Enemy, HP and position. For a specific copy use the handle from enemy.spawn. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Copies share a catalog ID. Pass the instance handle to distinguish them.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.enemy.get(110)
    print(data ~= nil)
end)
~~~

### svs.enemy.move

`svs.enemy.move(handle, x, y, z)` · int+, number, number, number

Move an enemy instance.

Result · Queues a command and returns no values.

Common mistake · A catalog ID cannot select a copy. Use its current handle and world coordinates.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · enemy.spawn

~~~lua
svs.on("enemy.spawn", function(e)
    svs.enemy.move(e.handle, 0, 1, -40)
end)
~~~

### svs.enemy.resume

`svs.enemy.resume(handle)` · int+

Restore normal enemy control.

Result · Queues a command and returns no values.

Common mistake · A handle can go stale after a map change. Obtain a fresh one.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · enemy.spawn

~~~lua
svs.on("enemy.spawn", function(e)
    svs.enemy.resume(e.handle)
end)
~~~

### svs.enemy.route

`svs.enemy.route(handle, speed, x1, y1, z1, x2, y2, z2)` · int+, number, number, number, number, number, number, number

Set an enemy route via two points. Speed ranges from 0.1 to 8.

Result · Queues a command and returns no values.

Common mistake · Zero speed fails. Use 0.1 to 8 and supply both coordinate triples.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · enemy.spawn

~~~lua
svs.on("enemy.spawn", function(e)
    svs.enemy.route(e.handle, 1.5, 0, 1, -40, 2, 1, -40)
end)
~~~

### svs.form.get

`svs.form.get(id?)` · uint?

Current hero form in the name field. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Use the hero ID. Check that the entry exists after party changes.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.form.get(5)
    print(data ~= nil)
end)
~~~

### svs.form.set

`svs.form.set(hero, form)` · int+, string

Request normal, hdd or next. The next form must be installed.

Result · Queues a command and returns no values.

Common mistake · Uppercase HDD fails. Use normal, hdd or next with an available form.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.form.set(5, "hdd")
end)
~~~

### svs.hero.get

`svs.hero.get(id?)` · uint?

Hero, level, HP, stats, form and position. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Use the hero ID. Check that the entry exists after party changes.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.hero.get(5)
    print(data ~= nil)
end)
~~~

### svs.hero.heal

`svs.hero.heal(hero, amount)` · int+, int+

Restore hero HP.

Result · Queues a command and returns no values.

Common mistake · Zero healing is rejected. Supply a positive integer HP amount.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.hero.heal(5, 10)
end)
~~~

### svs.hero.stat

`svs.hero.stat(hero, stat, delta)` · int+, string, int

Apply a delta until the game recalculates stats.

Result · Queues a command and returns no values.

Common mistake · Use str instead of STR. Valid names are hp, str, vit, int, men, agi, luc and tec.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.hero.stat(5, "str", 1)
end)
~~~

### svs.inventory.get

`svs.inventory.get(id?)` · uint?

Item count. Use a literal numeric ID. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · A computed ID can be absent from the snapshot. Write the number literally in the call.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.inventory.get(200502)
    print(data ~= nil)
end)
~~~

### svs.inventory.give

`svs.inventory.give(item, count)` · int+, int+

Grant items on every call. Account for repeated entry.

Result · Queues a command and returns no values.

Common mistake · Counts outside 1–9999 fail. Check available inventory space in game.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.inventory.give(200502, 1)
end)
~~~

### svs.log

`svs.log(...)` · scalar...

Write values to the mod log.

Result · Appends one log line and returns no values.

Common mistake · Log table fields individually. Use up to 16 values per call, 2048 bytes per line and 64 lines per handler.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.log("hello")
end)
~~~

### svs.map.get

`svs.map.get(id?)` · uint?

Current map, object and trigger counts. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Omit the argument for the current snapshot. Index 0 selects a separate record.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.map.get()
    print(data ~= nil)
end)
~~~

### svs.message.get

`svs.message.get(id?)` · uint?

Read a message via the message handler argument. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Do not expect message history. Read e.value in the message handler.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.message.get()
    print(data ~= nil)
end)
~~~

### svs.message.send

`svs.message.send(recipient, name, value)` · string, string, string

Send a named message to another mod.

Result · Queues a command and returns no values.

Common mistake · Use keys for recipient and name. Pass value as a nonblank string even for a number.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.message.send("local.receiver", "map", "hello")
end)
~~~

### svs.mod.disable

`svs.mod.disable()`

Disable the current script.

Result · Queues a command and returns no values.

Common mistake · Do not pass another mod ID. This takes no arguments and targets the current script.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.mod.disable()
end)
~~~

### svs.mod.get

`svs.mod.get(id?)` · uint?

Usually empty. Use state.get for mod data. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · For stored variables use state.get instead of a snapshot lookup.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.mod.get()
    print(data ~= nil)
end)
~~~

### svs.npc.get

`svs.npc.get(handle?)` · uint?

NPC and position. Use a handle to select an instance. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Copies share a catalog ID. Pass the instance handle to distinguish them.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.npc.get()
    print(data ~= nil)
end)
~~~

### svs.npc.move

`svs.npc.move(handle, x, y, z)` · int+, number, number, number

Move an NPC to world coordinates.

Result · Queues a command and returns no values.

Common mistake · A catalog ID cannot select a copy. Use its current handle and world coordinates.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.npc.move(20000000, 0, 1, -40)
end)
~~~

### svs.npc.resume

`svs.npc.resume(handle)` · int+

Restore normal NPC control.

Result · Queues a command and returns no values.

Common mistake · A handle can go stale after a map change. Obtain a fresh one.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.npc.resume(20000000)
end)
~~~

### svs.npc.route

`svs.npc.route(handle, speed, x1, y1, z1, x2, y2, z2)` · int+, number, number, number, number, number, number, number

Set an NPC route via two points. Speed ranges from 0.1 to 8.

Result · Queues a command and returns no values.

Common mistake · Zero speed fails. Use 0.1 to 8 and supply both coordinate triples.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.npc.route(20000000, 1.5, 0, 1, -40, 2, 1, -40)
end)
~~~

### svs.object.get

`svs.object.get(id?)` · uint?

Locator by key, including type, name and position. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Use the full locator ID on this map. A number alone can repeat.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.object.get(1000001)
    print(data ~= nil)
end)
~~~

### svs.object.move

`svs.object.move(id, x, y, z)` · int+, number, number, number

Move a loaded object using its locator key.

Result · Queues a command and returns no values.

Common mistake · A locator number alone is incomplete. Use e.id from object.interact.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.object.move(1000001, 0, 1, -40)
end)
~~~

### svs.on

`svs.on(event, handler)` · string, function

Register a handler. Select the same event for a local run.

Result · Registers a function and returns no values.

Common mistake · A second handler for the same event fails. Combine both checks in one function.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    print(e.map)
end)
~~~

### svs.quest.advance

`svs.quest.advance(key, expectedStage)` · string, int

Advance if the current stage matches the expected stage.

Result · true on progress, false on a stage mismatch or after completion.

Common mistake · Supply the current stage starting at 0. An unknown key raises an error.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.quest.create("post", "Пост", "Post", 1, 200502, 1)
    print(svs.quest.advance("post", 0))
end)
~~~

### svs.quest.claim

`svs.quest.claim(key)` · string

Request a one-time completion reward. Check game confirmation.

Result · true if a reward is queued, false before completion or after a claim.

Common mistake · Claim one reward as the final action. Do not disable the mod in this handler.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.quest.create("post", "Пост", "Post", 1, 200502, 1)
    svs.quest.advance("post", 0)
    print(svs.quest.claim("post"))
end)
~~~

### svs.quest.create

`svs.quest.create(key, ru, en, stages, item, count)` · string, string, string, int+, int+, int+

Register a mod quest with a completion reward.

Result · true for a new quest, false for an existing matching goal and reward.

Common mistake · Do not change the goal or reward of an existing key. Up to 64 quests, 1–999999 stages and 1–9999 items.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    print(svs.quest.create("post", "Пост", "Post", 1, 200502, 1))
end)
~~~

### svs.quest.get

`svs.quest.get(id?)` · uint?

Availability, acceptance and completion of a built-in quest. Use a numeric ID. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · A computed ID can be absent from the snapshot. Write the number literally in the call.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.quest.get(1230)
    print(data ~= nil)
end)
~~~

### svs.quest.start

`svs.quest.start(id)` · int+

Accept an available built-in quest.

Result · Queues a command and returns no values.

Common mistake · Custom quest keys fail here. Supply a built-in quest ID.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.quest.start(1230)
end)
~~~

### svs.quest.status

`svs.quest.status(key)` · string

Read stage, goal and reward claim flag.

Result · Table with ru, en, stage, total, item, count, claimed or nil.

Common mistake · A built-in quest ID does not identify a custom quest. Use its quest.create key.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.quest.create("post", "Пост", "Post", 1, 200502, 1)
    local q = svs.quest.status("post")
    if q then print(q.stage, q.total) end
end)
~~~

### svs.scene.begin

`svs.scene.begin(key)` · string

Begin a scene. End it with scene.finish in the same handler.

Result · Queues a command and returns no values.

Common mistake · Nesting fails. Use one scene per handler with a wait and a finish.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.scene.begin("vista")
    svs.ui.notify("Hello!")
    svs.scene.wait(1)
    svs.scene.finish()
end)
~~~

### svs.scene.cancel

`svs.scene.cancel(key)` · string

Cancel an owned running scene by key.

Result · Queues a command and returns no values.

Common mistake · Keep cancellation outside a scene. Use the key of a running scene.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.scene.cancel("vista")
end)
~~~

### svs.scene.finish

`svs.scene.finish()`

End a scene as the last command in a handler.

Result · Queues a command and returns no values.

Common mistake · Do not queue commands after finish. Include a wait before finishing.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.scene.begin("vista")
    svs.ui.notify("Hello!")
    svs.scene.wait(1)
    svs.scene.finish()
end)
~~~

### svs.scene.shot

`svs.scene.shot(x, y, z, targetX, targetY, targetZ, seconds)` · number, number, number, number, number, number, number

Move the camera to a position with a distinct target over 0.05–10 seconds.

Result · Queues a command and returns no values.

Common mistake · Coincident points fail. Keep distance at least 0.1 and transition time 0.05–10 s inside a scene.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.scene.begin("vista")
    svs.scene.shot(2, 3, 4, 0, 1, 0, 0.4)
    svs.ui.notify("Hello!")
    svs.scene.wait(1)
    svs.scene.finish()
end)
~~~

### svs.scene.wait

`svs.scene.wait(seconds)` · number

Wait at least 0.05 seconds. Total waits may not exceed 60 seconds.

Result · Queues a command and returns no values.

Common mistake · Waiting outside a scene fails. Each delay must be at least 0.05 s and the total at most 60 s.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.scene.begin("vista")
    svs.ui.notify("Hello!")
    svs.scene.wait(1)
    svs.scene.finish()
end)
~~~

### svs.skill.get

`svs.skill.get(id?)` · uint?

Skill and EXE flag. Use a literal numeric ID. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · A computed ID can be absent from the snapshot. Write the number literally in the call.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.skill.get(2051)
    print(data ~= nil)
end)
~~~

### svs.skill.learn

`svs.skill.learn(hero, skill, level)` · int+, int+, int+

Requires a DbUnlock assignment for this hero and the specified level.

Result · Queues a command and returns no values.

Common mistake · Keep hero ID before skill ID. Level must be 1 to 99.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.skill.learn(1, 2011, 31)
end)
~~~

### svs.sound.get

`svs.sound.get(id?)` · uint?

No persistent audio snapshot. Use sound.play for playback. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · This is not a catalog search. Test for data before reading fields.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.sound.get()
    print(data ~= nil)
end)
~~~

### svs.sound.play

`svs.sound.play(cue)` · string

Play a system sound by name.

Result · Queues a command and returns no values.

Common mistake · A WAV path will not work. Use an existing game cue name.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.sound.play("DUNGEON_SWITCH")
end)
~~~

### svs.state.get

`svs.state.get(key)` · string

Read a mod value. A missing key returns nil.

Result · Stored scalar or nil.

Common mistake · An unset key has no counter. Supply a default with or 0 before doing arithmetic.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    print(svs.state.get("count"))
end)
~~~

### svs.state.set

`svs.state.set(key, value)` · string, scalar?

Store a number, string or boolean in mod state.

Result · Changes mod state and returns no values.

Common mistake · Tables are unsupported. Store up to 256 keys and 32 KiB of JSON. Pass nil to delete a key.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.state.set("count", 1)
end)
~~~

### svs.trigger.enable

`svs.trigger.enable(id, enabled)` · int+, boolean

Enable or disable a trigger.

Result · Queues a command and returns no values.

Common mistake · Pass true or false instead of 1 or 0.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.trigger.enable(1000001, true)
end)
~~~

### svs.trigger.get

`svs.trigger.get(id?)` · uint?

Trigger state and player presence in its area. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Use the full locator ID on this map. A number alone can repeat.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.trigger.get(1000001)
    print(data ~= nil)
end)
~~~

### svs.ui.close

`svs.ui.close(key)` · string

Close an owned panel by key.

Result · Queues a command and returns no values.

Common mistake · A panel label is not its key. Supply your own panel key.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.ui.close("post")
end)
~~~

### svs.ui.get

`svs.ui.get(id?)` · uint?

Screen size and UI language. Returns nil if unavailable.

Result · Snapshot entry or nil. Omitting the argument reads current.

Common mistake · Omit the argument for the current snapshot. Index 0 selects a separate record.

F5 uses test data. Live entries depend on the scene.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    local data = svs.ui.get()
    print(data ~= nil)
end)
~~~

### svs.ui.notify

`svs.ui.notify(text)` · string

Display a brief notification.

Result · Queues a command and returns no values.

Common mistake · Whitespace alone fails. Supply a short nonblank message.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.ui.notify("Hello!")
end)
~~~

### svs.ui.panel

`svs.ui.panel(key, ru, en, value, maximum, buttonRu, buttonEn)` · string, string, string, int, int+, string, string

Create or update a panel with a button. Pressing it raises ui.click.

Result · Queues a command and returns no values.

Common mistake · Keep value between 0 and maximum, with maximum from 1 to 999999. Each label allows up to 64 characters without control codes.

F5 checks the call locally. Verify game effects and persistence on the test client.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    svs.ui.panel("post", "Пост", "Post", 0, 2, "Далее", "Next")
end)
~~~

## Events

### battle.end

`battle.end  ·  e.map, e.result`

Battle ended.

Result · The handler receives table e. Its return value is ignored.

Common mistake · A battle can end without a win. Check e.result first.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · battle.end

~~~lua
svs.on("battle.end", function(e)
    print(e.map, e.result)
end)
~~~

### battle.hit

`battle.hit  ·  e.source, e.target, e.hp, e.before, e.damage, e.skill`

HP changed on hit.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Distinguish e.before from e.hp. Check e.target when filtering targets.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · battle.hit

~~~lua
svs.on("battle.hit", function(e)
    print(e.source, e.target, e.hp, e.before, e.damage, e.skill)
end)
~~~

### battle.start

`battle.start  ·  e.map`

Battle started.

Result · The handler receives table e. Its return value is ignored.

Common mistake · This fires at battle start. Subscribe to enemy.spawn for each target.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · battle.start

~~~lua
svs.on("battle.start", function(e)
    print(e.map)
end)
~~~

### dialogue.line

`dialogue.line  ·  e.text, e.second`

A dialogue line appeared.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Text changes with localization. Avoid using e.text as a permanent ID.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · dialogue.line

~~~lua
svs.on("dialogue.line", function(e)
    print(e.text, e.second)
end)
~~~

### enemy.spawn

`enemy.spawn  ·  e.id, e.handle, e.map`

An enemy instance appeared.

Result · The handler receives table e. Its return value is ignored.

Common mistake · e.id identifies the type. Use e.handle for this instance.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · enemy.spawn

~~~lua
svs.on("enemy.spawn", function(e)
    print(e.id, e.handle, e.map)
end)
~~~

### field.enter

`field.enter  ·  e.map, e.previous`

Entered a map.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Re-entry calls the handler again. Guard one-time grants with state.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · field.enter

~~~lua
svs.on("field.enter", function(e)
    print(e.map, e.previous)
end)
~~~

### field.leave

`field.leave  ·  e.map, e.next`

Left a map.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Distinguish departing e.map from destination e.next. Discard old handles.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · field.leave

~~~lua
svs.on("field.leave", function(e)
    print(e.map, e.next)
end)
~~~

### form.changed

`form.changed  ·  e.id, e.form`

Hero form changed.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Check e.id first to avoid acting on a different hero.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · form.changed

~~~lua
svs.on("form.changed", function(e)
    print(e.id, e.form)
end)
~~~

### game.start

`game.start  ·  e.build`

Game adapter started.

Result · The handler receives table e. Its return value is ignored.

Common mistake · A map may not be loaded yet. Wait for field.enter before using map data.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · game.start

~~~lua
svs.on("game.start", function(e)
    print(e.build)
end)
~~~

### hero.changed

`hero.changed  ·  e.id`

Controlled hero changed.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Check e.id first to avoid acting on a different hero.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · hero.changed

~~~lua
svs.on("hero.changed", function(e)
    print(e.id)
end)
~~~

### inventory.changed

`inventory.changed  ·  e.id, e.delta`

Item stock changed.

Result · The handler receives table e. Its return value is ignored.

Common mistake · e.delta is the change in quantity, not the remaining stock.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · inventory.changed

~~~lua
svs.on("inventory.changed", function(e)
    print(e.id, e.delta)
end)
~~~

### message

`message  ·  e.sender, e.name, e.value`

Received a message from another mod.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Check e.sender and e.name before using e.value. Avoid unconditional replies.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · message

~~~lua
svs.on("message", function(e)
    print(e.sender, e.name, e.value)
end)
~~~

### npc.interact

`npc.interact  ·  e.id, e.handle, e.map`

Interacted with an NPC.

Result · The handler receives table e. Its return value is ignored.

Common mistake · e.id identifies the type. Use e.handle for this instance.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · npc.interact

~~~lua
svs.on("npc.interact", function(e)
    print(e.id, e.handle, e.map)
end)
~~~

### object.interact

`object.interact  ·  e.id, e.number, e.name, e.kind, e.map`

Interacted with an object.

Result · The handler receives table e. Its return value is ignored.

Common mistake · e.number alone is ambiguous. Match e.map and the full e.id.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · object.interact

~~~lua
svs.on("object.interact", function(e)
    print(e.id, e.number, e.name, e.kind, e.map)
end)
~~~

### quest.changed

`quest.changed  ·  e.id`

A built-in quest changed.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Use quest.status for custom quests. Here e.id identifies a built-in quest.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · quest.changed

~~~lua
svs.on("quest.changed", function(e)
    print(e.id)
end)
~~~

### scene.end

`scene.end  ·  e.key, e.map, e.reason`

Scene ended with a reason.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Cancellation can also end a scene. Check e.key and e.reason before continuing.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · scene.end

~~~lua
svs.on("scene.end", function(e)
    print(e.key, e.map, e.reason)
end)
~~~

### skill.used

`skill.used  ·  e.id, e.hero, e.exe`

A skill or EXE was used.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Distinguish e.hero from skill e.id. Check e.exe for EXE.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · skill.used

~~~lua
svs.on("skill.used", function(e)
    print(e.id, e.hero, e.exe)
end)
~~~

### timer

`timer  ·  e.seconds, e.map`

Periodic tick, about once per second.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Ticks are not an exact stopwatch. Check e.seconds for intervals.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · timer

~~~lua
svs.on("timer", function(e)
    print(e.seconds, e.map)
end)
~~~

### trigger.enter

`trigger.enter  ·  e.id, e.map`

Entered a trigger.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Match the map and crossing direction. Entry and exit are separate subscriptions.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · trigger.enter

~~~lua
svs.on("trigger.enter", function(e)
    print(e.id, e.map)
end)
~~~

### trigger.leave

`trigger.leave  ·  e.id, e.map`

Left a trigger.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Match the map and crossing direction. Entry and exit are separate subscriptions.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · trigger.leave

~~~lua
svs.on("trigger.leave", function(e)
    print(e.id, e.map)
end)
~~~

### ui.click

`ui.click  ·  e.key, e.value, e.maximum, e.slot, e.map, e.language`

An owned panel button was pressed.

Result · The handler receives table e. Its return value is ignored.

Common mistake · Match e.key. For a local test create the panel in the same document first.

F5 simulates the event. Some fields may be nil. Check live data in game.

F5 · ui.click

~~~lua
svs.on("ui.click", function(e)
    print(e.key, e.value, e.maximum, e.slot, e.map, e.language)
end)
~~~
