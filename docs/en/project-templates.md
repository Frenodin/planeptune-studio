# Templates for heroes, encounters and quests

A template stores settings that Studio uses to create a new document or record with its own IDs. Save Vega as a starting point for a second fighter while keeping the original hero. To recover the entire project, use a [named version](project-versions.md).

## Save Vega and create Altair

1. In a [named project](project-start.md), save Vega #46 and close the wizard. Choose **Mod project** → **Templates** → **Refresh**.
2. Under **Save a template**, find Vega by number. Replace the suggested title with `Scout marksman`. Template titles accept 1–64 characters on one line.
3. Click **Save template**. Under **Create from template**, find the starred entry with the new title.
4. Enter `Altair` as the new name and click **Create copy**. Record the assigned number and path. Studio searches for an available hero ID from 15 through 99. The number depends on existing records.
5. Return to the [hero wizard](hero-wizard.md). Open Altair, change the description or trim colour, save and confirm that Vega retains her previous values.

The template stays in this project. The settings snapshot lives in `Templates/*.svstemplate.json`, limited to 8 MiB per file. Imported models are reused. Moving a hero template also requires its assets. Later changes to the original Vega leave the saved template unchanged.

## Built-in templates

| Name in the list | What **Create copy** produces |
| --- | --- |
| Hero based on Neptune | A separate hero with prototype #1. Continue in the wizard. The new name is limited to 48 characters. |
| Dogoo by the river | A custom encounter on map #102001 with one copy of the weak Dogoo #110. Enter up to 64 characters for the first enemy’s name or leave it blank. |
| Tracks in the sand | A custom quest with a linear scene. The new title is limited to 100 characters. |
| A choice by the bridge | A custom quest with two answers. Check both branches and the wording of the options. |

For a quest, the report shows the quest ID and separate scene ID. Open **Record editor** → [Custom quests and scenes](story-custom.md) and locate the created entry. For an encounter, note the map, battle number, locator, coordinates and enemy IDs. Open it in 3D and check group placement before exporting.

## If Studio cannot create a copy

- **No sources.** Save a custom hero, a custom encounter with its own area or a custom quest. Editing an ordinary built-in record does not make it an eligible source. Refresh the list.
- **Multiple encounter files.** Adding from a template expects a single combined encounter document. Save the encounters together first. Keep backups outside the active project.
- **No free ground at this height.** Studio looks for a free spot nearby while retaining enemy offsets. Move the original group to a more open area, save and create a fresh template.
- **Invalid templates.** Hover over the message to see the skipped file names. Check your backup and linked assets. Renaming a file whose name contains a checksum breaks verification.

A successfully created copy appears in [project history](project-history.md). If you do not need it, undo that step before other saves. You can reuse the template. To synchronise the placement of several saved groups of objects, open the separate [Map groups](world-transform.md) tab.
