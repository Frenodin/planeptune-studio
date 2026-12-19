# Create a side quest with its own scene

“Signal Check” triggers on entering the lakeside area after quest `#1140`. One route gives the player two units of Healing Grass. The other lets them choose how to make contact. Start with the record and entry condition, then [stage the scene and its choices](story-board.md).

## Prepare the record

1. In the [record editor](project-records.md), select **Custom quests and scenes**. Clear **Modified** if you only see changes. Find `41010` and press Enter. Look for **New story · template** in the header.
2. Click **Create quest**. In **New ID**, enter `84327` if available. If the registry is enabled, use [ID suggestions and reservations](project-ids.md). The valid range is `80001–89999`. Saving directly to the template is disabled.
3. Use the values below. The lists show available records. Check both the full map ID and the area name.
4. Click **Open storyboard…**. Check the title in the header and the condition on the left. If you change the backdrop in the record, reopen the storyboard to see it.

| Field | Signal Check | Purpose |
| --- | --- | --- |
| Title | `Signal Check` | One nonempty line of up to 100 characters. |
| Enter map | `#103001 · Geo Frontier Hill · Lakeside Outskirts` | Entry to this specific area. A neighbouring section with a similar name has a different ID. |
| Completed quest | `#1140 · Chapter01: The Trendfluencers` | The quest must be complete by the time the player enters. You can also choose **No prerequisite** or a previous custom quest. Orders are excluded from this list. |
| Backdrop | `#0301` | Picture for the scene. The map and backdrop are chosen independently. |
| Music | `BGM #008` | Plays from the beginning until the scene closes. Choose **No music** for a quiet scene. |
| Shares | `0` | Value from 0 to 100 for the entire quest. In this example a separate action gives an item on just one path. |
| Answer A | `Reply` | First option after the opening. |
| Answer B | `Change frequency` | Second option. Supply two distinct answers of up to 80 characters each. |

For a quick linear test, leave **both** answers blank. Fill the opening line with the Dispatcher saying “The signal is fading. Can you hear me?” and leave branches A and B empty. You can add “Signing off.” to the shared ending. For the full version with choices, [stage all ten actions](story-board.md) before saving.

## Apply and save

Click **Apply to quest** in the storyboard. Back in the record editor, click **Save** or press **Ctrl + S**. Until you save the record, the storyboard is part of the pending edits. **Recover draft** restores a compatible copy of the form if Studio had time to create one after you applied the changes. Edits still inside the open storyboard have yet to reach that draft.

Check **Modified** and find `84327`. Verify the title, condition, answers and action order. Your project gets a `story/84327` entry in `Records.svsdata.json`. Use the [quest chain check](story-chains.md) to review dependencies. A second custom quest can require the first to be complete. Requiring the second quest in the first would produce a cycle and block saving.

## Verify the export

Save the record and click **Export tables**. A new quest needs new table entries and scene files. **Fields .svsmod** supports a limited set of item and skill fields. If other project edits touch these tables, [build the project together](project-build.md) and check for conflicts.

For `84327`, look for the following in the new export folder.

| Path or file | What to check |
| --- | --- |
| `database_object_assets_all.bundle` | New `DbQuestSub` row `84327` requiring `1140` and entry to `103001`. The template allows one playthrough. |
| `database_string__platform_pc_assets_all.bundle` and `database_string_en_assets_all.bundle` | `StrQuest` row `6084327`. This is `6000000` plus the quest ID. |
| `BepInEx/plugins/StudioStory/StudioStory.dll` | Custom scene loader. It finds scripts by looking for `*.jp.csv` in the adjacent `Resources` folder. |
| `BepInEx/plugins/StudioStory/Resources/80084327.jp.csv` and `80084327.multi.csv` in the same folder | Two layouts of one scene. Its ID is `80000000` plus the quest ID. If you chose a different ID, recalculate both names. |

The loader uses `.jp.csv` for the JP game language and `.multi.csv` for the others. This version of the storyboard repeats one set of text across all language fields. Switching Studio's language leaves the text of the same record unchanged. For independent editions, create separate project versions before translating and check both file pairs. Keep the tables, loader and both scene files together.

## Restore the previous state

**Cancel editing** returns the record to its last saved values. The ID reservation remains. To remove an existing custom quest, check references from other quests, redirect them and click **Reset record** on your copy. Confirm removal and repeat the chain check. If you installed an earlier build, disable it separately. Resetting the project leaves previous exports on disk.
