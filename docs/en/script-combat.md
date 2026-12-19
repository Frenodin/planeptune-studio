# Hero, combat and inventory

Lua commands use existing game records. Find the ID in the catalog first and decide whether the action needs a hero ID, an enemy instance or an item ID. Read level, stock and form from a fresh [snapshot](script-snapshots.md).

## Cap the starting HP of enemy 110

```lua
svs.on("enemy.spawn", function(e)
    local battle = svs.battle.get()
    if not battle or not battle.active or e.id ~= 110 then return end
    local foe = svs.enemy.get(e.handle)
    if not foe or not foe.hp or not foe.maxHp then return end
    local limit = math.max(1, math.floor(foe.maxHp * 0.875))
    if foe.hp > limit then
        svs.battle.hp(e.handle, limit)
        print("before", foe.hp, "requested", limit)
    end
end)
```

In a separate new script run `enemy.spawn`. The standard test prints `before 288 requested 252` and queues `battle.hp` with arguments `110` and `252`. This is 87.5% of the level 1 enemy's maximum. Repeating `F5` shows 288 HP again. In combat the condition protects an enemy already below the cap from accidental healing. Outside combat the handler exits immediately.

- `svs.battle.hp(handle, hp)` sets a positive HP value on a living enemy and caps it at maximum HP. It cannot revive a defeated enemy.
- `svs.battle.damage(handle, amount)` subtracts a positive number directly, up to 999,999 per command. This bypasses the normal attack calculation. Do not rely on this write producing a `battle.hit` event.
- Both commands require active combat. When multiple enemies share an ID, take `e.handle` from `enemy.spawn`. The `target` in `battle.hit` is a character ID and may be ambiguous.

## A skill for Uni

In `DbUnlock`, Uni `#6` has **Wide Bullet** under skill `6022` at level 7. The name text ID is `6010`. Pass the skill number to Lua. The third argument sets the minimum level for this command.

```lua
svs.on("hero.changed", function(e)
    if e.id ~= 6 then return end
    local hero = svs.hero.get(6)
    local skill = svs.skill.get(6022)
    if not hero or not skill then return end
    print("hero", hero.id, "level", hero.level, "EXE", skill.exe)
    if hero.level >= 7 then
        svs.skill.learn(6, 6022, 7)
    end
end)
```

The standard test supplies ID 110 instead of 6, so silence is expected here. For a [custom test](script-worker.md) send `hero.changed` with `data = {"id":6}` and `world = {"hero":{"6":{"id":6,"level":7}},"skill":{"6022":{"id":6022,"exe":false}}}`. Lower the level to 6 and compare the queues. This test supplies the `exe` value manually.

During execution the adapter checks for a hero, save data, level, a skill record and the matching unlock row for the owner. An already unlocked skill succeeds. This call cannot teach another hero an arbitrary skill belonging to someone else.

## Stats, forms and items

| Goal | Usage |
|---|---|
| Heal | `svs.hero.heal(6, 23)` adds 23 current HP. The adapter applies up to 999,999 in one call |
| Change a stat | `svs.hero.stat(6, "tec", 3)` adds 3. The delta ranges from −999,999 to 999,999. `hp` changes current health. `str`, `vit`, `int`, `men`, `agi`, `tec` and `luc` adjust the current total within 0–999,999 |
| Change form | `svs.form.set(6, "hdd")` requests transformation. `normal` returns to normal form. `next` requires an available hero plugin with NEXT support |
| Check stock | `svs.inventory.get(100014)` reads **Life Fragment**. Its base item table stock limit is 50 |
| Give an item | `svs.inventory.give(100014, 2)` requests two units. The count argument accepts 1–9,999. Check the item exists and there is room |

Combat stat changes affect current calculated totals. The game may replace them on recalculation. Avoid granting items and bonuses on `timer` or every hero change without limiting repeats. For a one-time reward that checks capacity use a [mod quest](script-quests.md).
