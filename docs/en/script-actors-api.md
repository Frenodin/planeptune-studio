# C# APIs for heroes and enemies

The `HeroApi` creates a playable record and controls party recruitment. The `CreatureApi` binds enemies to encounter slots. Both adapters use the [SDK core](script-plugin.md) with different character definitions. Check new numeric IDs against both character tables.

## A hero using prototype resources

Reference the [Heroes adapter](script-adapters.md), add `using Svs.Heroes;` and save `Resources/runner.json`. Use prototype `6` to check the calculations. Its base models are `600` and `610`. The `RegisterNativeAppearance` path keeps the prototype's models, icons, displayed name and voice.

```json
{
  "id": 78121,
  "prototype": 6,
  "sort": 71,
  "firstUnlock": 870000,
  "prototypeUnlocks": [6001, 6010]
}
```

In your own copy of the plugin skeleton remove the `visits` field, use an empty `public void Stop() { }` and replace `Start` with this method.

```csharp
public void Start(PackageContext context)
{
    if (context.Build != "11797782") return;
    string key = HeroApi.RegisterNativeAppearance(
        context, "runner", "runner.json");
    context.Info("Registered " + key);
}
```

Here `78121` is a separate character ID and `71` is the sort order. Entries in `prototypeUnlocks` are `DbUnlock` IDs. They belong to prototype `6` and reference skills `6001` and `6022`. To calculate each new unlock ID the adapter adds `firstUnlock` to the old unlock ID. This gives `876001` and `876010`. The checked base tables have no entries with these numbers. That does not reserve them across mods.

This example only registers the resource. The `Registered` message precedes checks against all game data. Successful later binding produces `hero.bound` in the log. Explicit recruitment changes the party, so trigger it separately when the game is ready.

## HeroApi methods

The `owner` is a `PackageContext`. Keys, format names and paths are strings. Pass images as PNG byte arrays.

| Method | Result and conditions |
|---|---|
| `RegisterNativeAppearance(owner, name, resource)` | Returns the qualified string key. Requires a playable prototype with different base and transformed models |
| `Register(owner, name, resource, basePng, hddPng, cardPng)` | Returns a key. Takes two portraits and a card image measuring at least 32 × 32 |
| `RegisterPortraitFormat(key, format, normal, hdd)` | Adds a pair of images in another format. No return value. Duplicate formats, unknown keys and native appearance entries are rejected |
| `RecruitReserve(key)` | Returns `bool`. Checks for party membership or adds the character |
| `RecruitLeader(key)` | Returns `bool`. Attempts recruitment, battle slot 0 and leadership, then checks the actual leader |

The `id`, `prototype`, `sort` and `firstUnlock` fields are positive integers. The `prototypeUnlocks` array is required with no duplicate IDs. An empty array requires `externalUnlocks = true` when another part of the project supplies unlocks.

For `Register` also provide distinct unused `nameId` and `descriptionId` and nonempty `name` and `description`. If `decorateModel` is absent or enabled, set `crystal` and `metal` to six hexadecimal RGB digits without a leading hash.

## CreatureApi methods

Reference `Svs.Creatures`. The calls `Register(owner, name, relativeJson)` and `RegisterGroup(owner, name, relativeJson)` return a qualified key. The second accepts an object with a `creatures` array as well. The `Unregister(key)` call removes a resource and clears its members. An absent key has no effect.

| Record fields | What to provide |
|---|---|
| `id`, `prototype`, `nameId`, `descriptionId`, `name`, `description` | New enemy ID, existing prototype, two different unused text IDs and nonempty strings |
| `hp`, `scalePercent`, `rank` | Positive HP and scale. Use a case-sensitive `DefDatabase.CharaRank` value. Optional `level` must be positive |
| `spawn` | `map`, `battle`, `locator`, nonnegative `slot` and finite `x`, `z` coordinates |
| `ai` | `source` refers to an existing enemy's behavior. `compulsoryProbability` ranges from 0 to 100. `waitTime` must be nonnegative and finite |
| `reward` | Nonnegative `exp`, `money`, `discCoins` and `item`. A nonzero ID must refer to an existing item |
| `stats` | Optional object containing all 11 [catalog stat fields](script-filters.md). Values are nonnegative and `stats.hp` equals `hp` |
| `attacks` | Optional nonempty array of unique nonnegative numbers |
| `heroSource`, `crestBone`, `crestColor` | Optional hero appearance and crest attachment. Specifying a bone requires six RGB digits |

Map, battle and locator must match across a group. After sorting, slots must be consecutive. The pair `2, 3` passes the sequence check, while `2, 4` fails. The actual slots must also exist and be free. With `heroSource` the appearance action table must match the prototype and, when explicit attacks or stats are provided, the behavior source. For mismatches see [HeroApi.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Heroes/1.2.0/Adapter/HeroApi.cs) and [CreatureApi.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Creatures/1.3.0/Adapter/CreatureApi.cs).
