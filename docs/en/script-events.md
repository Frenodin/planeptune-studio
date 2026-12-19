# All 21 Lua events

Call `svs.on(event, handler)` to associate an event name with a function. The fields below come from live game events. Use `print` on individual fields to inspect them in the log. [Local F5 tests](script-local.md) use a shared sample payload.

## Check a battle outcome

```lua
svs.on("battle.end", function(e)
    local outcome = e.result or "TEST"
    print("map", e.map, "outcome", outcome)
    if outcome == "VICTORY" then
        svs.log("victory confirmed")
    end
end)
```

A local `battle.end` run in a new document prints `map 108001 outcome TEST`. With a `VICTORY` outcome, a second line appears. One enemy reaching zero HP does not establish a battle victory. Base the decision on `e.result`.

## Startup and field

| Event | Handler fields | Meaning |
|---|---|---|
| `game.start` | `e.build` | The adapter starts. The build is a string. A map and save may be unavailable |
| `field.leave` | `e.map`, `e.next` | Leaving a map. map identifies the previous field and next can be 0. Use the event for the old map |
| `field.enter` | `e.map`, `e.previous` | Entry after object setup. On initial entry previous can be 0 |
| `hero.changed` | `e.id` | The controlled hero changes or is detected for the first time. id identifies the character |
| `form.changed` | `e.id`, `e.form` | The controlled character's form, including initial detection after a hero change. Values are normal, hdd, next |
| `timer` | `e.seconds`, `e.map` | About once per second. seconds is unscaled Unity time. Use the battle snapshot for battle duration. map can be 0 |

## Objects and dialogue

| Event | Handler fields | Meaning |
|---|---|---|
| `npc.interact` | `e.id`, `e.handle`, `e.map` | Conversation starts. id identifies the NPC and handle identifies the map locator |
| `object.interact` | `e.id`, `e.number`, `e.name`, `e.kind`, `e.map` | An interaction begins with a door, treasure, switch or warp. id is the composite key, number is the locator number and name is its name |
| `trigger.enter` | `e.id`, `e.map` | The controlled hero is detected inside an active zone outside battle. id identifies the sensor |
| `trigger.leave` | `e.id`, `e.map` | The hero is no longer detected in a previously entered zone. A map change clears tracking |
| `dialogue.line` | `e.text`, `e.second` | ADV or NPC text. second can contain the speaker's name or an empty string. Each field is limited to 1,024 UTF-16 code units |

## Combat and progress

| Event | Handler fields | Meaning |
|---|---|---|
| `enemy.spawn` | `e.id`, `e.handle`, `e.map` | First detection of the current instance on the field or in battle. id is the game number and handle selects the instance for reads and actions |
| `battle.start` | `e.map` | Battle begins on the map. The set of previously detected enemies is cleared |
| `battle.hit` | `e.source`, `e.target`, `e.hp`, `e.before`, `e.damage`, `e.skill` | Successful HP decrease. source and target are character IDs, before and hp are the prior and resulting HP. damage = before − hp. skill or source can be 0 |
| `skill.used` | `e.id`, `e.hero`, `e.exe` | The player starts using a skill. id is the skill number, hero the character ID and exe a boolean EXE flag |
| `battle.end` | `e.map`, `e.result` | Battle ends. result is an outcome string such as VICTORY, LOSS, ESCAPE or UNKNOWN. The battle is already inactive |
| `inventory.changed` | `e.id`, `e.delta` | An item stock operation succeeded. delta holds the change amount |
| `quest.changed` | `e.id` | A game quest was accepted or achieved. Use its numeric id to check status |

## Messages, panels and scenes

| Event | Handler fields | Meaning |
|---|---|---|
| `message` | `e.sender`, `e.name`, `e.value` | A string delivered to the recipient mod. sender is the sender ID, name is the message key and value is text |
| `ui.click` | `e.key`, `e.value`, `e.maximum`, `e.slot`, `e.map`, `e.language` | A button on this mod's panel. key identifies it, value and maximum are the displayed values, slot is 1–4 and language is ru or en |
| `scene.end` | `e.key`, `e.map`, `e.reason` | A scene owned by this mod ends. reason can be complete, cancel, skip, timeout or failed |

## Account for timing and order

The adapter usually checks the controlled hero, enemies and zones at about 0.2-second intervals. Entering battle clears the seen-enemy set, so field and battle detection can both produce events. An event does not guarantee that its object will remain available. Check the [snapshot record](script-snapshots.md) and fields before each action.

`battle.hit` carries no instance handle. The key in `npc.interact` works with `svs.object.get`. Moving the NPC itself requires a unit key from [snapshot entries](script-routes.md). Only the recipient receives `message`. Only the owner receives `ui.click` and `scene.end`. Changing maps or disabling the mod may end a scene without `scene.end`.

See the [game adapter](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/Bridge/Events.cs) and [signature list](script-api.md) for names and parameters.
