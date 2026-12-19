# Seven game SDK adapters

Each adapter gives a C# plugin a dedicated interface to one family of game data. For an event reaction or changing an existing value, check the [Lua API](script-api.md) first. Direct adapter calls require a compiled plugin and compatible client.

## Select an assembly

| Directory under `runtime-sdk` | Output | BepInEx plugin ID | Public class |
|---|---|---|---|
| `Heroes/1.2.0` | `SvsHeroes.dll` | `local.svs.heroes` | `Svs.Heroes.HeroApi` |
| `Creatures/1.3.0` | `SvsCreatures.dll` | `local.svs.creatures` | `Svs.Creatures.CreatureApi` |
| `Items/1.3.0` | `SvsItems.dll` | `local.svs.items` | `Svs.Items.ItemApi` |
| `Skills/1.1.0` | `SvsSkills.dll` | `local.svs.skills` | `Svs.Skills.SkillApi` |
| `Quests/1.0.0` | `SvsQuests.dll` | `local.svs.quests` | `Svs.Quests.QuestApi` |
| `Dialogues/1.0.0` | `SvsDialogues.dll` | `local.svs.dialogues` | `Svs.Dialogues.DialogueApi` |
| `Scenario/1.2.0` | `SvsScenario.dll` | `svs.scenario` | `Svs.Scenarios.ScenarioApi` |

- [Heroes and enemies](script-actors-api.md) cover playable records, portraits, party composition and encounters with one or several enemies.
- [Items and skills](script-gear-api.md) cover item grants, equipment, geometry, combo starters and EXE Drive.
- [Quests and dialogues](script-story-api.md) cover collection requests, field choices and inserting ADV lines.

Directory versions describe the adapter source. Having source available does not imply there is a ready-made archive in the [shared packages](script-sdk.md). In particular, `SvsScenario` for ADV and Python `Scenario` for battle mechanics serve different purposes.

## Build the required DLLs

Open PowerShell at the source root and set `$client` and `$out` using the [setup instructions](script-runtime.md). The example builds the complete set for inspection. For ordinary development keep only the directories you need in the list and skip the ADV call if unnecessary.

```powershell
$packages = "$out/Packages"
& '.\runtime-sdk\1.0.0\Build.ps1' -Client $client -Output $packages
$adapters = @(
    'Heroes/1.2.0', 'Creatures/1.3.0', 'Items/1.3.0',
    'Skills/1.1.0', 'Quests/1.0.0', 'Dialogues/1.0.0'
)
foreach ($adapter in $adapters) {
    $name = $adapter.Split('/')[0]
    & "./runtime-sdk/$adapter/Build.ps1" -Client $client `
        -Packages $packages -Output "$packages/Svs$name"
}
& '.\runtime-sdk\Scenario\1.2.0\Build.ps1' -Client $client -Output "$out/Story"
Get-ChildItem -LiteralPath $packages, "$out/Story" -Recurse -Filter '*.dll'
```

The first six scripts take the core location through `-Packages`. The `Scenario` script builds its own core and adapter in two subdirectories. Keep one compatible `SvsExtender` copy when assembling a distribution. The adapters' `-CoreKit` argument names the directory with the core build script, defaulting to `runtime-sdk/1.0.0`.

## Connect an adapter to your code

Start from the [RouteWatch](script-plugin.md) structure and create a separate `Lab/AtlasItems` project with a new ID and class name. Remove the `visits` field and use an empty `public void Stop() { }`. To work with `ItemApi` add another attribute above the class declaration alongside the core dependency.

```csharp
[BepInDependency("local.svs.items", ">=1.3.0 <2.0.0")]
```

Add `using Svs.Items;` to your code and use [item registration](script-gear-api.md). At compile time pass the DLL path. The `-AdditionalReference` parameter can also take an array of paths.

```powershell
& '.\runtime-sdk\1.0.0\Build.ps1' -Client $client `
    -PackageSource '.\Lab\AtlasItems' -Name AtlasItems `
    -Output "$out/AtlasItems" `
    -CoreDll "$packages/SvsExtender/SvsExtender.dll" `
    -AdditionalReference "$packages/SvsItems/SvsItems.dll"
```

The compile reference supplies types to the compiler. The `BepInDependency` attribute declares a loader requirement. Installation through the manager also requires actual packages with [dependencies](dependency.md) in the manifest. The author's distribution determines the DLL path and archive ID.

## Call order

1. In `Load` register your `IModPackage`. In `Start` check `context.Build` and call `Register…` with that `PackageContext`, a short local key and a path relative to `Resources`.
2. If the method returns a string, retain the whole value. It is usually `package_id:key`. Successful registration means the adapter has the resource. Checks against tables and prototypes may run later as those load.
3. Wait for a bound record and the required game state before taking field actions. Check boolean results and `SVS_SDK` messages. Avoid running a partially initialized feature after a registration error.
4. Clean up your own state in `Stop`. The existence of package `Stop` does not imply a public removal method for every added row.
