# C# APIs for items, equipment and skills

The `Svs.Items` and `Svs.Skills` adapters use game prototypes. An item needs an item ID, while a skill needs its unlock ID. The calls below belong in a [game plugin](script-plugin.md). Paths start inside `Resources`.

## A new item based on a consumable

Save `Resources/ration.json`. Prototype `100016` is **Energy Lump**. The new record inherits its effect and stock limit. The strings below belong to the practice item.

```json
{
  "format": 1,
  "id": 8210004,
  "prototype": 100016,
  "nameId": 9210004,
  "descriptionId": 9210005,
  "name": "Atlas ration",
  "description": "A spare ration for the return trip."
}
```

In the `AtlasItems` project from the [integration example](script-adapters.md) add `using Svs.Items;` and replace `Start`.

```csharp
public void Start(PackageContext context)
{
    if (context.Build != "11797782") return;
    string ration = ItemApi.RegisterConsumable(context, "ration", "ration.json");
    context.Info("Registered " + ration);
}
```

Check that the build copied the text to `Resources/ration.json` beside the DLL. If your registered package ID is `studio.atlasitems`, the resulting key should be `studio.atlasitems:ration`. The sample does not grant an item automatically. To grant one later, keep the key in a class field and pass it to `ItemApi.Give`.

## ItemApi methods

All registration calls return a string key. The first parameter is a `PackageContext` and the rest are strings.

| Method | Requirements |
|---|---|
| `RegisterConsumable(owner, key, resource)` | A consumable prototype and item JSON |
| `RegisterCostume(owner, key, resource, meshResource)` | A costume with matching owner and body model, plus a separate geometry JSON |
| `RegisterArmor(owner, key, resource, meshResource)` | Matching armor prototype and owner, `armor.vit` and `armor.men` fields |
| `RegisterWeapon(owner, key, resource, meshResource)` | Matching weapon for the owner, `weapon.str` and `weapon.int` and a compatible `WEAPON_RIGHT_01` right-hand attachment |
| `Give(string key, int quantity)` | Returns `bool`. Requires positive quantity, active package, player save and a bound record. Checks capacity and exact stock change |

Required common fields are `format = 1`, positive `id`, `prototype`, `nameId`, `descriptionId` and nonblank `name` and `description`. Text IDs must be different and unused. For armor and weapons the supplied bonuses replace the corresponding values in a copy of the prototype stats.

### The meshResource format

This is JSON text. A second key with the `.mesh` suffix is reserved. The header needs `format = 1`, positive `character` and `bodyModel`, nonempty `prefab` and `bone`. Weapons can also provide `transPrefab`. Check the names against the actual hero assets.

- `vertices` contains 3–65,535 vertices in the form `[x, y, z, "RRGGBB"]`. Coordinates must be finite and color uses six hexadecimal digits.
- `triangles` contains 3–393,210 integer indices, a multiple of three. Numbering starts at zero. For four vertices, two faces could use `[0,1,2,0,2,3]`. Index `4` is already out of range.
- Valid numbers do not guarantee that the model has the requested bone or matching attachment. Log entries `items.rejected` and `items.give` help distinguish preparation and grant failures.

## A new combo starter

In the base `DbUnlock` table row `6010` belongs to Uni `#6` and skill `6022`. In `DbSkill` the entry for `6022` has type `0`, power 50 and a cost of 2 AP. For this variant keep the cost and set power to 46. Save `Resources/marker.json`.

```json
{
  "skill": 81700,
  "unlock": 81701,
  "nameId": 9210006,
  "descriptionId": 9210007,
  "prototypeUnlock": 6010,
  "name": "Range marker",
  "description": "A short burst with a teal hit ring.",
  "ringRgb": "20B2AA",
  "power": 46,
  "cost": 2
}
```

Reference the [Skills adapter](script-adapters.md) and namespace `Svs.Skills`. In `Start` call `SkillApi.RegisterComboStart(context, "marker", "marker.json")`. This resource needs a reference to `SvsSkills.dll`. In `skills.bound` check `skill=81700`, `unlock=81701` and owner `6`. Binding precedes learning the skill.

| SkillApi method | Result |
|---|---|
| `RegisterComboStart(owner, key, resource)` | String key. Requires a combo starter prototype, positive `power` and `cost` |
| `RegisterExeDrive(owner, key, resource)` | String key. Requires an EXE Drive prototype, `cost = 0` and positive power |
| `Learn(string key)` | `bool`. Checks the owner's save for the unlock and adds it if missing |
| `SelectExeDrive(string key, bool useCustom)` | `bool`. Selects the available custom EXE when `true` or the prototype when `false`. The corresponding unlock must already exist |

Use free numeric skill and unlock IDs, distinct text IDs and a six-digit `ringRgb` color. The example IDs were unused in the checked base tables. Compare them with your project's active mods. See the full checks in [ItemAdapter.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Items/1.3.0/Adapter/ItemAdapter.cs) and [SkillAdapter.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Skills/1.1.0/Adapter/SkillAdapter.cs).
