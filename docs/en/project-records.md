# Game record editor

Use **Record editor** to change values in game tables and create separate entries from built-in records. All eight sections save edits in one document, `Records.svsdata.json`. The category on screen may cover only part of an export.

> New to this window? [Change one item price and check it in a profile](make-mod.md#s3). The lesson shows both parts of the export.

## Open the right table

Click **Record editor** in the game editor. From an item, skill, enemy or quest card, Studio tries to open the corresponding entry. Otherwise select a table from the top list.

| Section | What it controls |
| --- | --- |
| [Items](hero-items.md) | Consumables, weapons, armor, costumes, accessories, discs, materials and key items |
| [Shops](hero-shops.md) | Goods, shop type, availability and sale status. **Item price** opens the item record |
| [Status effects](hero-exe.md) | Effect parameters, duration and interval |
| [Skills and EXE](hero-exe.md) | Skill stats, statuses, copies and unlock conditions |
| [Enemy AI](hero-ai.md) | Behaviour branches and action weights |
| [Quest rewards](story-rewards.md) | Shares or item and quantity pairs for existing quests |
| [Custom quests and scenes](story-custom.md) | **Create quest** from #41010, title, conditions and [Open storyboard…](story-board.md). Another way in is through [templates](project-templates.md) |
| [Battle cameras](project-camera.md) | Camera mode settings and transitions |

Choose a group or **All categories**. Search accepts part of a name or digits from an ID. A leading hash sign is optional. Press `Enter` or click **Find** to select an exact ID match when available. Otherwise the first matching row is selected. Check the number on the right, the group, the source path and the prototype ID for a copy.

## Example with an order reward

1. Open **Quest rewards** → **Orders**. Type `2020002` and press `Enter`. Look for “Borg in!” from `DbTweetOrder`.
2. Check the first slot for Healing Drink #100003 and quantity 3. Change only the quantity to `4`. Hover over the field to see its original value and limits.
3. Click **Save**. Enable **Modified** and select #2020002 again. The first slot should show 4 drinks. An empty slot needs **None** and 0 together. A filled slot needs an item and a quantity of 1–999.
4. Return to **Mod project** → [Project review](project-review.md) and compare with the game. Look for `reward/2020002` and `count0` changing from 3 to 4.

Story, side quest and skit records may show **Shares** from 0 to 100 in place of item rewards. The source table determines which fields appear. If a record lacks **Create copy**, you can only edit the existing row. Before making a copy, check [available IDs](project-ids.md).

## Choose an output

- **CSV / TSV…** opens [table exchange](project-tables.md) for bulk editing. This uses the currently displayed selection.
- **Fields .svsmod** creates two packages for built-in buy and sell prices, stock limits, skill AP cost, power, break and hit count. All saved changes in this document must fall within that list. Import both packages under **Mods**.
- **Export tables** is required for the example reward, new records, cameras, AI and other fields. It creates a separate folder containing modified game bundles and any additional modules required. Check the path in the window. Export leaves the original game bundles in place.

If export buttons are disabled, finish editing or creating the copy and check the saved change count. If another editor touches the same data, run a [combined build](project-build.md) and review the report before transferring files.

## Undo an edit

**Cancel editing** returns the current fields to their saved values. Confirming **Reset record** removes the saved changes for this entry and deletes a created copy from the project. Remove dependent references first. After resetting reward #2020002, the quantity should return to 3 drinks. Items already awarded in the game remain in the player save. For several linked changes, use [History](project-history.md).
