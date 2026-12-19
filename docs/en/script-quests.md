# Quests and one-time rewards

Lua handles two types of quests. Built-in game quests have numeric IDs and their own requirements. Mod progress uses a separate book with string keys, counters and a reward flag.

## Check a built-in quest

The `DbQuestSub` table contains record `91000001`. In a field event handler call `local q = svs.quest.get(91000001)`. If the record is missing check [snapshot limits](script-snapshots.md). When `q.available` is true and both `q.accepted` and `q.complete` are false you can queue `svs.quest.start(91000001)`.

The adapter checks that the quest exists. An already accepted quest succeeds. A new one must be available and the game must accept it. The `quest.changed` event provides its `e.id`. Availability for a specific player depends on game progress.

## Create a two-stage practice quest

In this local exercise the first stage is entering map `108001`. The second is spotting enemy `110` there. This pairing comes from the editor test data. The example does not place an enemy on the map. The reward is one **Life Fragment**, item `100014`.

```lua
local id = "relay.report"

svs.on("field.enter", function(e)
    if e.map ~= 108001 then return end
    svs.quest.create(id, "Проверка поста", "Check the post", 2, 100014, 1)
    svs.quest.advance(id, 0)
    print("stage", svs.quest.status(id).stage)
end)

svs.on("enemy.spawn", function(e)
    if e.map ~= 108001 or e.id ~= 110 then return end
    local q = svs.quest.status(id)
    if not q or q.claimed then return end
    svs.quest.advance(id, 1)
    print("stage", svs.quest.status(id).stage)
    local queued = svs.quest.claim(id)
    print("reward queued", queued)
end)
```

1. In a new script click **Reset**, then run `field.enter` twice with `F5`. Both runs print `stage 1`.
2. Run `enemy.spawn`. Expect `stage 2` and `reward queued true`. The editor displays the reward command as `svs.quest.claim`. The protocol calls it `quest.reward` and supplies `[100014,1,"relay.report"]`.
3. Repeat `enemy.spawn`. No new reward appears. The saved test record already has `claimed` set. **Reset** clears local progress without touching a game save.

## Function contracts

| Call | Result |
|---|---|
| `create(key, ru, en, stages, item, count)` | Creates a stage 0 entry and returns `true`. With an unchanged target and reward it updates the titles, preserves progress and returns `false` |
| `status(key)` | Returns a table with `ru`, `en`, `stage`, `total`, `item`, `count` and `claimed`, or `nil` for an unknown key |
| `advance(key, expectedStage)` | If the current stage matches the expected stage, advances by one and returns `true`. A mismatch or completed quest returns `false` |
| `claim(key)` | Queues a reward when `stage == total` and `claimed == false`. Returns `true` on success and `false` otherwise |

Prefix each call with `svs.quest.`. An unknown key in `advance` or `claim` raises an error. For a different stage count or reward use a new key. Follow the [key rules](script-state.md), provide two nonblank titles of up to 64 characters without control characters, 1–999,999 stages and 1–9,999 units of an item. Each mod book holds up to 64 records.

## When the reward is confirmed

The `claim` call must be the final command. One reward per invocation is allowed and `mod.disable` is incompatible with it. A `print` afterwards is fine. Never add a separate `inventory.give` for the same reward.

In the game the adapter checks item ID, capacity, the result of adding stock and the actual change in quantity. If the command fails, changes to the quest book in that invocation are discarded. In this example the player must encounter another matching enemy after making room. Look for `lua.reward` and `lua.error` in the log.

Saving creates `<name>.sav.svsquests.json` alongside the slot file. The limit is 8 MiB with up to 128 mod books. On load the adapter checks the book against that specific save. A mismatch blocks overwriting the damaged book. Restore a matching pair from one backup. Ordinary [mod state](script-state.md) uses a separate path.
