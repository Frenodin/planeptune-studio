# Limits of 0.1 Beta.1

This guide covers [v0.1-beta.1](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.1), **Neptunia: Sisters VS Sisters on Windows** and Steam build **11797782**. After a version change, check compatibility before writing files.

## What support means

| What you see | What it establishes | What to check next |
|---|---|---|
| A file in the list | Studio read the index and location | [Resource type](import-browser.md) and available actions. Contents may only be partially readable. |
| A textured model | Geometry opened with the available materials | [Skeleton](import-bones.md), form, clip and attachments in several poses |
| A playable preview clip | The frames can be read | [Motion transfer](import-motion.md), duration and bone correspondence |
| A change in the map editor | The working scene changed | [Save and export](world-export.md), then enter the relevant area in the game |
| A project that passed preflight | Studio prepared the outputs it could check | Each output format, dependencies and overlap with other mods |
| A verified archive in the profile | The library can access the package | [Deployment plan](deployment.md) for a specific client and any existing files at the destination |
| Lua code ran locally | A handler ran on test data | [Event support](script-events.md), object existence and operation availability in the game |

## Games, characters and equipment

- The [compatibility matrix](import-support.md) covers individual editions. The Switch profile for SvS is a data source. The target client remains the PC version. [Super Neptunia RPG](import-super-rpg.md) characters keep their flat geometry. Console profiles expect accessible files in the documented directory layout.
- **Can I use clothes from another game?** Open the source catalog and its [loadouts](import-sets.md). Where the relationship is supported, choose an outfit in the set. For a separate model, check [fit, weights and bones](hero-rig.md). An arbitrary outfit does not automatically acquire an SvS item ID. Add an item and shop offer through [records](hero-gear.md).
- **Can I use IF or Compa?** For example, [PS3 BLUS30701](import-ps3.md) lists IF `#6` and Compa `#5`. Those IDs belong to the source. In the [wizard](hero-wizard.md), choose an available ID and suitable prototype, then inspect the model composition and every form separately.
- **Will every hero get NEXT?** Check the available [VII](import-vii.md) forms and [transformation conditions](hero-transformation.md). Missing models and motions require separate preparation.

## Existing maps and new worlds

In **Map objects** the Lua button shows the key, but leaving 3D can return you to the previous document. Check the ID before replacing any code. [The chest example](script-graph.md#s2) opens through **In project** and supplies both files needed for the test.

A stock map contains locators, triggers and components with no geometry of their own. Proxy models help select them. Use [layers and links](world-map.md) to identify their purpose. Multiple encounter variants may share a spawn point.

On a [custom map](world-sections.md) you can test walkability and events in [Play Mode](world-play.md). To enter it from the game, also verify the entrance link, section ID and exported package contents. The built-in test does not simulate the entire Unity game.

## Distribution and recovery

**Build project** can produce several packages, game containers and other resources. Inspect the [build contents](project-build.md) before sharing them. Compatible edits to independent [fields](conflicts.md) can be combined. Given two whole-container replacements, Studio cannot infer which internal records to keep.

A backup of deployed files, a profile snapshot, a project version and a game save archive each cover a different need. Check the [recovery plan](recovery.md) before installing anything. The examples in this Wiki show specific data and the results of individual checks. Repeat the check on your own files for a different edition or mod set.
