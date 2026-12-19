# Reading a world snapshot with get

The adapter captures the world before it calls a handler. Readers such as `svs.enemy.get` use this snapshot. Every read in one invocation sees the state before queued commands take effect. Wait for a later event to check the outcome.

## Measure remaining HP

```lua
svs.on("enemy.spawn", function(e)
    local enemy = svs.enemy.get(e.handle)
    local map = svs.map.get()
    if not enemy or not enemy.maxHp or enemy.maxHp < 1 then return end
    local percent = math.floor(100 * enemy.hp / enemy.maxHp)
    print("map", map and map.id, "unit", e.handle, "hp%", percent)
end)
```

In a new script select `enemy.spawn` and press `F5`. Expect `map 108001 unit 110 hp% 100`. In the game the instance key `e.handle` differs from the enemy ID `e.id`. Two enemies of the same type can have different HP. Check the key again each battle.

## Fields in live records

With no argument a reader looks up `current`. A numeric argument selects a record by key. Every `position` contains `x`, `y` and `z`. Missing entries usually return `nil`. The [local test](script-local.md) has fewer fields.

| Query | Fields |
|---|---|
| `svs.map.get()` | `id`, `objects`, `triggers` |
| `svs.battle.get()` | `active`, `playing`, `seconds` |
| `svs.ui.get()` | `width`, `height`, `language` (`ru` / `en`) |
| `svs.hero.get(id)` | `id`, `hp`, `maxHp`, `level`, `str`, `vit`, `int`, `men`, `agi`, `tec`, `luc`, `form`, `position` |
| `svs.form.get(id)` | `id`, `name` (`normal` / `hdd` / `next`) |
| `svs.enemy.get(handle)` | `id`, `handle`, `hp`, `maxHp`, `level`, `position` |
| `svs.npc.get(handle)` | `id`, `handle`, `position` |
| `svs.object.get(id)` | `id`, `number`, `name`, `type`, `position` |
| `svs.trigger.get(id)` | `id`, `active`, `inside` |
| `svs.inventory.get(id)` | `id`, `count` |
| `svs.skill.get(id)` | `id`, `exe` |
| `svs.quest.get(id)` | `id`, `available`, `accepted`, `complete` |
| `svs.camera.get()` | `position`, `fov` |

- The map is also available by its current ID. `objects` and `triggers` are counts. When no field is active only the first three rows through `ui` are available. The map then has `id = 0`.
- In the battle record `active` indicates that combat has started. `playing` indicates its main phase. `seconds` measures scaled game time since battle start. The `timer` event has a separate unscaled clock.
- The current hero is the controlled hero or the first available one. For NPCs and enemies `current` selects the first entry. Reading a repeated enemy ID also returns the first match, while a command with that ID can fail. Use `e.handle`.
- The NPC field `id` is the slot number plus one. In `npc.interact` the field `e.handle` refers to a **locator**. Moving the actor requires a [unit handle](script-routes.md). Handles can change between maps.

## Why some fields are missing

If an event name contains a dot and its section has no current entry, the adapter may use the event data for `current` in that section. In `dialogue.line`, `svs.dialogue.get()` provides `text` and `second`. During `inventory.changed` a read with no ID may return `delta` instead of `count`. For event fields use [the e argument](script-events.md) directly.

This adapter normally supplies no entries for `svs.message.get()`, `svs.mod.get()`, `svs.animation.get()`, `svs.sound.get()` or `svs.effect.get()`. The `message` event has no dot in its name. Read `e.value`. There is no sound or effect catalog in `get`.

## Selection limits

The adapter selects sections by looking for references to `svs` in enabled code. It scans up to 32 hero slots, 256 enemies and 128 NPCs, checks the controlled hero separately and includes up to 512 locators and 256 sensors.

Items, built-in quests and skills each have a limit of 128 known IDs. The adapter learns IDs from events and from the first argument of calls in mod source. To request a specific entry, write a literal of 1–9 digits such as `svs.inventory.get(100014)`. A variable holding the same number does not tell the adapter which entry to prepare. Check for `nil` before reading the count. The `exe` flag alone does not establish that a hero knows the skill.

See [World.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/Bridge/World.cs) for the exact tables. To test custom HP or several enemies, [send a snapshot to the worker](script-worker.md).
