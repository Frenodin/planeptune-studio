# Files, locations and formats

Open **Settings → General** to find your actual paths. Use **Mod project → Open folder** to check which project directory is active. This is more reliable than searching by name, especially with several Studio versions installed.

## Installation and data roots

| Location | Purpose |
|---|---|
| `Planeptune Studio.exe` beside `active-version.txt` | Installed launcher and active version selection. Point Setup at this root when updating. |
| `v-…` | Files belonging to one build. Edits here may disappear during updates. |
| `UserData`, `manager-settings.json` | User data and preferences. Locations depend on the launch root for installed and portable copies. |
| `Workspace/Projects` | Shared documents and `Studio/<ID>/` subfolders containing [named projects](project-start.md). |
| `Workspace/Library`, `Workspace/Export` | Managed library and package output. Changing a path and [moving the data](storage.md) are separate operations. |
| `Workspace/Shared/client` | Typical [shared stand](stand.md) path. Its journal and rollback data sit beside it. |
| `Cache`, `Performance` | Auxiliary indexes and [graphics reports](monitor.md). Preserve source files and linked assets first when moving a project. |

This layout is typical of a new workspace. Studio can also open previously configured directories. Other games can be on separate drives. Connect them in [source settings](import-start.md).

## Authoring documents

| Name or suffix | How to open it and what to keep |
|---|---|
| `Project.svsstudio.json` | [Mod project](project-start.md). Keep the entire project folder, including history and assets. |
| `Records.svsdata.json` | [Record editor](project-records.md). Several tables share one file. Use [CSV or TSV](project-tables.md) to exchange selected fields. |
| `.svsproject.json` | [Encounter project](world-encounter.md). This is what **Open project…** in the game editor selects. |
| `.svslogic.json` | [Battle rules](world-rules.md). Keep these with the project using them. |
| `.svshero.json`, `.svsforms.json` | [Hero](hero-wizard.md) and [transformation settings](hero-transformation.md). Keep imported models, skeletons and portraits. |
| `.svslook.json`, `.svsmaterials.json` | [Appearance](hero-looks.md) and [materials](hero-materials.md). Check linked images. |
| `Unity.svsclips.json`, `.svsanim` | [Unity clip edits](hero-motion.md) and internal data for [imported motions](import-motion.md). |
| `.svsskills.json` | [Skill learning and parameters](hero-skills.md). Distinguish this file from skill rows in the shared record table. |
| `.svsquests.json`, `.svsdialogue.json` | [Quest conditions](story-conditions.md) and [dialogue edits](story-dialogue.md). Files beside a save may serve another purpose. |
| `.svstemplate.json` | [Template](project-templates.md). Imported assets used by a template may be stored separately. |

## Two kinds of map

Edits to an existing SvS location go into [`.svsmap.json`](world-export.md). Reopen the map with the same game ID. The installed game supplies its geometry and original objects.

A [`.svsworld`](world-sections.md) file describes a new or imported location. Section 001 can have adjacent `.001.svsobjects.json`, `.001.svsterrain.json` and `.001.svsnav` files. Keep them together with the `Objects` folder. A standalone `.glb` lets you inspect a model but cannot restore all these layers by itself.

## Packages and settings

| File | How to use it |
|---|---|
| `.svsmod` | [Import a package](library.md). Read version and dependencies from the manifest. |
| `.svsdelta` | [Delta](updates.md). Requires an exact base version. |
| `.svslist.json` | [Comparison list](transfer.md) for a second library. Obtain the actual archives separately. |
| `profile.svscollection.json`, `profile.svschoices.json` | Collection composition and decisions exported with a profile. Keep the corresponding packages. |
| `library.json`, `profiles.json` | Library index and separate [file-based profile](cli-legacy.md) catalog. Select their parent folders in the respective settings fields. |
| `.svsfield.json`, `.svssettings.json` | Field edits and [mod settings values](profile-schema.md). Managed through builds and profiles. |
| `main.lua`, `script.json` | [Lua project](script-start.md). Build a package and specify its dependencies for distribution. |
| `.svsext.json` | [Catalog extension](script-filters.md). API 2 additionally requires a program to verify. |

## Why the full path matters

`Radio.sav`, `Radio.sav.svsquests.json` and `Radio.sav.svsworldstate` belong to the same game slot. The second file stores the state of mod quests. It cannot replace an authoring document containing quest conditions. Use a [save archive](profiles-data.md) to transfer progress and the quest editor to modify conditions.
