# All 58 Lua methods

The Lua 5.4 worker for Studio API 1.5.0 provides 19 snapshot readers, 26 commands, nine quest and scene functions and four basic calls. Signatures and type codes are shown in argument order from left to right. See the [event reference](script-events.md) for event names and payload fields.

## Type notation

| Symbol | What to pass |
|---|---|
| `i` | Integer from 1 through 2,147,483,647. Some arguments have narrower ranges |
| `k` | Integer from −999,999 through 999,999. Stages and panel values are nonnegative |
| `n` | Finite number with absolute value up to 100,000 |
| `s` | String. Commands require nonblank text, no null character and at most 2,048 UTF-8 bytes |
| `b` | `true` or `false` |
| `f` | Lua function |
| `u` | Optional snapshot entry number, an integer from 0 through 4,294,967,295. Omitting it requests `current` |
| `v` | Number, string or boolean. `state.set` also accepts `nil` |
| `*` | Zero to 16 log values |
| — | No arguments |

A `?` in a signature marks an optional parameter. Omit the symbol in Lua code. For example, `svs.hero.get()` requests the current hero and `svs.hero.get(5)` reads entry 5.

Ordinary commands are queued without returning a value. Being queued does not confirm that the target exists in the game. Special quest functions return the result of checking the local quest book.

## Basics

Details in [Basics](script-state.md).

| Signature | Types | Result |
|---|---|---|
| `svs.on(event, handler)` | `sf` | Registers one function for an event name |
| `svs.log(...)` | `*` | Writes scalar values to the log, like print |
| `svs.state.get(key)` | `s` | This mod's value for the key or nil |
| `svs.state.set(key, value)` | `sv` | Store a scalar. Passing nil removes the entry |
| `svs.message.send(recipient, name, value)` | `sss` | Send a named string to an active mod |
| `svs.mod.disable()` | — | Unsubscribe the current mod for this session |

## Heroes, combat and game tables

Details in [Heroes, combat and game tables](script-combat.md).

| Signature | Types | Result |
|---|---|---|
| `svs.hero.stat(hero, stat, delta)` | `isk` | Add delta to a stat or current HP |
| `svs.hero.heal(hero, amount)` | `ii` | Recover the given amount of HP |
| `svs.form.set(hero, form)` | `is` | Request normal, hdd or next |
| `svs.inventory.give(item, count)` | `ii` | Add 1–9,999 copies of an item |
| `svs.skill.learn(hero, skill, level)` | `iii` | Check a minimum level of 1–99 and unlock a compatible skill |
| `svs.battle.damage(handle, amount)` | `ii` | Remove HP from an enemy in battle |
| `svs.battle.hp(handle, hp)` | `ii` | Set positive HP up to a living enemy’s maximum |
| `svs.quest.start(id)` | `i` | Accept an available game quest by numeric ID |

## Locators and movement

Details in [Locators and movement](script-routes.md).

| Signature | Types | Result |
|---|---|---|
| `svs.object.move(id, x, y, z)` | `innn` | Move a locator and its representation to absolute coordinates |
| `svs.trigger.enable(id, enabled)` | `ib` | Enable or disable a sensor by its key |
| `svs.npc.move(handle, x, y, z)` | `innn` | Move an NPC immediately |
| `svs.enemy.move(handle, x, y, z)` | `innn` | Move an enemy immediately |
| `svs.npc.route(handle, speed, x1, y1, z1, x2, y2, z2)` | `innnnnnn` | Guide an NPC through two points |
| `svs.enemy.route(handle, speed, x1, y1, z1, x2, y2, z2)` | `innnnnnn` | Guide an enemy through two points |
| `svs.npc.resume(handle)` | `i` | Release an NPC from this mod’s route |
| `svs.enemy.resume(handle)` | `i` | Release an enemy from this mod’s route |

## Notices and interface

Details in [Notices and interface](script-panels.md).

| Signature | Types | Result |
|---|---|---|
| `svs.ui.notify(text)` | `s` | Show a notice for four seconds |
| `svs.dialogue.say(speaker, text)` | `ss` | Show a speaker and text for six seconds |
| `svs.ui.panel(key, ru, en, value, maximum, buttonRu, buttonEn)` | `ssskiss` | Create or update a bilingual counter and button |
| `svs.ui.close(key)` | `s` | Remove this mod’s panel with the specified key |

## Mod quests

Details in [Mod quests](script-quests.md).

| Signature | Types | Result |
|---|---|---|
| `svs.quest.create(key, ru, en, stages, item, count)` | `sssiii` | true for a new key, false on a title update |
| `svs.quest.status(key)` | `s` | Current quest entry or nil |
| `svs.quest.advance(key, expectedStage)` | `sk` | true when advancing exactly one stage |
| `svs.quest.claim(key)` | `s` | true when a reward is queued |

## Camera, media and scenes

Details in [Camera, media and scenes](script-scenes.md).

| Signature | Types | Result |
|---|---|---|
| `svs.camera.focus(x, y, z, seconds)` | `nnnn` | Aim the camera at a point for 0.05–60 seconds |
| `svs.animation.play(hero, state)` | `is` | Request a layer 0 state on a hero animator |
| `svs.sound.play(cue)` | `s` | Play a system sound by cue name |
| `svs.effect.play(name, x, y, z)` | `snnn` | Play an already prepared effect at a point |
| `svs.scene.begin(key)` | `s` | Begin a sequence with a mod key |
| `svs.scene.wait(seconds)` | `n` | Insert a delay of at least 0.05 s in the sequence |
| `svs.scene.shot(x, y, z, targetX, targetY, targetZ, seconds)` | `nnnnnnn` | Move the camera for 0.05–10 s with a look target |
| `svs.scene.finish()` | — | End a scene definition as the last command |
| `svs.scene.cancel(key)` | `s` | Stop your own scene with this key |

## Reading a snapshot

All 19 calls accept one optional argument of type `u`. See the [return fields and examples](script-snapshots.md).

| Characters | World | Other |
|---|---|---|
| `svs.hero.get(id?)` | `svs.map.get(id?)` | `svs.inventory.get(id?)` |
| `svs.form.get(id?)` | `svs.object.get(id?)` | `svs.quest.get(id?)` |
| `svs.npc.get(handle?)` | `svs.trigger.get(id?)` | `svs.ui.get(id?)` |
| `svs.enemy.get(handle?)` | `svs.camera.get(id?)` | `svs.mod.get(id?)` |
| `svs.battle.get(id?)` | `svs.effect.get(id?)` | `svs.message.get(id?)` |
| `svs.skill.get(id?)` | `svs.sound.get(id?)` | `svs.dialogue.get(id?)` |
| `svs.animation.get(id?)` | — | — |

## Version check

The `F1` reference compares its article set against the worker response and checks command signatures. If they differ, use files from one build. The exact machine-readable list is in [API.json](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/SDK/API.json). It does not need to be loaded in the game.
