# The editor workspace

Select **Game editor** in the manager. The left side contains navigation, categories, search and results. The selected record opens on the right. Check the bottom edge for loading status, hints and the game build.

## Find a record

1. Expand the sidebar using the three-line button. Select **Catalog**. If the record is hidden, switch to **Record**.
2. Select **Weapons** and type `200602` or `#200602`. Open **Smart Rifle**. Verify the ID, buy price of 750 and sell price of 375. Clear the category restriction before looking up a hero.
3. To search by name, enter part of a name. The editor matches known aliases, ignores case and treats Russian е and ё as equivalent. Exact name matches take priority. A digits-only query means an exact ID.
4. Click the cross in the field to remove the query. Changing category or typing in search returns you to the record.

Different tables can reuse the same number. Include both type and ID in technical notes, for example `DbItem #200602`. For a path, bundle name or PathID, use [Resources](assets.md) or [Search games](global-search.md).

## Read a record

The top shows the name, game ID and primary values. Sections below may show the owner, effects, stat modifiers, models, related records and usage. Sections vary by record type. Clicking a related entry changes the current selection. Use **+ Tab** before following a link to keep the original handy.

- **Copy ID** copies the selected record’s number. **Other IDs** shows additional identifiers when available.
- **Copy listed IDs** uses the current results. Restrict the category and query first for a smaller list.
- Expand the game record and resources section to match the source table to its model resource and bundle path. This helps separate data issues from display issues.
- The star, **Collections** and **Compare** work with selected records. [Tabs](collections.md) help you move between them. [Comparison](compare.md) displays two sets of values together.

## What appears in the list

| Category | Checked catalog | Next step |
| --- | ---: | --- |
| Heroes | 10 | [Stats and forms](hero-cards.md) |
| Enemies | 230 | [Copies, AI and rewards](world-enemy.md) |
| Weapons | 278 | [Equipment records](hero-gear.md) |
| Equipment | 333 | [3D fitting](hero-fitting.md) |
| Items | 112 | [Item parameters](hero-items.md) |
| Skills | 736 | [Parameters and learning](hero-skills.md) |
| EXE | 22 | [Copies and EXE](hero-exe.md) |
| Quests | 497 | [Conditions and scenes](story-quests.md) |

Our build `11797782` reference catalog contained 2,218 records. Archive entries, tree instances on a map and scene commands have separate counts in their own windows.

## Where the other controls lead

- Use the top **Encounter**, **Battle test** and **Scripts** tabs to [edit a group](world-encounter.md), [check a battle](world-battle.md) or [write Lua](script-start.md). Opening the test tab alone leaves the client closed.
- The left sidebar includes the mod project for documents, [Map objects](world-map.md) for a scene and [Import](import-start.md) for another game’s files.
- **Mod library** manages packages. **Record editor** opens tables with editable fields. The media section contains music, effects and video. Catalog extensions provide additional authoring tools.
- Choose **Open project…** in the header for an existing file. Save your current document before switching projects. Check folder locations in [Settings](settings.md).

## Panels and first indexing

You may see preliminary results while Studio reads the full database. You can already filter rows and copy numbers. Wait for the record to load before inspecting its model or editing it. After **Cancel indexing**, select **Retry** to load again. If it fails repeatedly, check the [path and file versions](errors.md).

- Click **⇄** to move the catalog to the other side. Double-click its title or use **↗** to detach the panel. Click **↙** or close the floating window to dock it again.
- In narrow windows the catalog can cover part of the record. Select a row and press **Enter**. Use **Esc** to dismiss the overlay.
- With focus in the list, press **Ctrl+C** to copy selected IDs. **Copy listed IDs** copies all matching numbers, one per line. Names and table types are omitted.
- Right-click a row to see its available actions. Compare the enemy and quest matching `5030`. Only the quest has a link to scene `50030`.
