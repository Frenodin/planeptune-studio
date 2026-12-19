# Locators, sensors and routes

A map locator key, an actor handle and a catalog ID serve different purposes. Start with what you want to move. A locator marks where an interaction happens. Its actor may have moved elsewhere.

## Select the right key

| Goal | Key source | Call |
|---|---|---|
| Find a conversation point | `e.handle` in `npc.interact` | `svs.object.get(e.handle)` |
| Move a map object | `e.id` in `object.interact` | `svs.object.move(e.id, x, y, z)` |
| Turn off an active sensor | `e.id` in `trigger.enter` | `svs.trigger.enable(e.id, false)` |
| Move an enemy | `e.handle` in `enemy.spawn` | `svs.enemy.move(e.handle, x, y, z)` |
| Move an NPC | `actor.handle` from a `svs.npc.get(slot)` record | `svs.npc.move(actor.handle, x, y, z)` |

On Planeptower's Entrance Floor `108001` the locator `MapLocator_NPC_1210` has type `20` and number `1210`. Its key is `21001210` by the [binding formula](script-graph.md). In the NPC snapshot `1` means the first slot. Find the actor by `position` and check proximity to the locator before keeping `actor.handle` for this map. Nearby actors can be ambiguous. A second locator, `MapLocator_NPC_1211`, is about a meter from the first.

The `object.move` command requires both the locator and a linked map representation. The adapter moves the root and updates the locator position, including the linked sensor. The `trigger.enable` call changes only sensor activity. Turn it back on with `true` from another event. An inactive sensor can no longer generate a new entry event.

## A round trip

```lua
svs.on("enemy.spawn", function(e)
    local battle = svs.battle.get()
    if not battle or battle.active or e.id ~= 110 then return end
    local actor = svs.enemy.get(e.handle)
    local p = actor and actor.position
    if not p then return end
    svs.enemy.route(e.handle, 1.5,
        p.x + 1.5, p.y, p.z,
        p.x, p.y, p.z)
end)
```

Send the [worker](script-worker.md) the script above and the following request fields. The coordinates are synthetic and let you check the arithmetic.

```json
{
  "event": "enemy.spawn",
  "data": {"id": 110, "handle": 10000004, "map": 108001},
  "world": {
    "battle": {"current": {"active": false}},
    "enemy": {
      "10000004": {"id": 110, "handle": 10000004,
                   "position": {"x": 2, "y": 8, "z": 6}}
    }
  }
}
```

Expect `enemy.route` with arguments `[10000004,1.5,3.5,8,6,2,8,6]`. Starting from `(2, 8, 6)`, the enemy should walk 1.5 meters along X and return the same distance. At speed 1.5 the estimated duration is two seconds. With `active = true` the queue stays empty, including in the standard `F5` test.

Before using this on a real map, inspect both points and the straight segments between them in 3D. The example has no terrain checks. Restrict it to a suitable map and starting area. Height `y` is explicit. The command does not find paths around obstacles.

## Movement rules

- `move` sets absolute coordinates immediately. Both `npc.route` and `enemy.route` take a handle, speed and two absolute coordinate triples. The first segment starts at the current position.
- A ready field outside battle and an active non-player unit are required. Speed ranges from 0.1 to 8. Total travel distance ranges from 0.01 to 40. Distance divided by speed must be at most 30 seconds.
- Up to 32 routes can run simultaneously. An owner can replace its own route. Release it early with `svs.npc.resume(handle)` or `svs.enemy.resume(handle)`. A mod cannot take over an actor from another mod.
- After the second point the game resumes control. Battle, field changes, a missing or replaced unit, displacement of more than two meters from the expected position and exceeding the estimated time by three seconds can interrupt the route. Disabling, reloading or an error in the owning mod also releases the route.

In the log look for `lua.route` with `begin`, `point`, `release` and a release reason. Local tests verify the command contents. [Routes.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/Bridge/Routes.cs) handles movement on the map.
