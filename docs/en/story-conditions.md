# Change a quest condition or objective

Reduce request `#2030001` from ten enemies to six. Then inspect a map trigger and a dependency on an earlier quest. These edits are stored in the `.svsquests.json` conditions project.

## Shorten a request

1. On the [quest card](story-quests.md) for **E.V.P. #2030001**, expand **Edit conditions**. Wait for the fields to load. Select **Completion · request objective**.
2. Check **Defeat enemy**, ID `170` and the label **Pixelvader**. Change **Quantity** from `10` to `6`. Keep the start and end of availability unchanged.
3. Click **Save changes**. **Ctrl + S** also works while focus is inside the expanded conditions panel. The card should now show `#170 × 6`. **Reward** will still show `#100001 × 5`. Change the reward amount [separately](story-rewards.md).
4. Close and reopen the card and check the number. For comparison, choose **Availability ends**. The rule checks completion of this same request `2030001`. It stops being offered after you finish it.

Numeric fields accept a leading `#`. The label below the form helps you verify a target ID. Hover over an input for the underlying field path. For example, quantity is `target_.target_count_`.

### Objective types

| Type | Fields to fill | Reference example |
| --- | --- | --- |
| Find item | Item ID, positive quantity and the intended locator | `#2010002`, item `100005`, map `102001`, locator `7` |
| Defeat enemy | Enemy game ID and quantity | `#2030001`, enemy `170` |
| Collect item | Item ID and quantity | `#3020001`, item `101026 × 5` |
| Rescue the NPC | Map, locator number, NPC and two dialogue references | `#3040001`, map `103001`, locator `6`, NPC `1004`, `DbNpcTalk 900001 / 901001` |

Choose the appropriate **Objective point** entry. The requests above have ten rows each. A map ID of zero leaves a row out of the summary. For rescues, **Encounter dialogue** and **Completion dialogue** reference `DbNpcTalk`. Avoid entering a story scene file ID there. Saving checks a changed map ID, but you should also verify the specific locator, NPC and dialogue against the game data.

## Start requirement

For story records, inspect **Start requirement 1**, **Start requirement 2** and any other available rows. Requests have separate **Start requirement** and **Availability ends** sections. A rule contains a type, comparison, target and value.

| Family | Available types |
| --- | --- |
| Progress | Quest available, accepted or completed. Request accepted or completed. Clear count, battle count, requests completed |
| World events | Global variable, global flag, gimmick state, current map, favorite post, block |
| Party and resources | Party member, party level, credits, item in stock, share rate |

**No requirement** clears a row. Comparisons are **Always**, `=`, `≠`, `<`, `≤`, `>` or `≥`. For a quest completion check use `= 1` for complete and `= 0` for incomplete. Check the reference type. Requests and ordinary quests belong to separate groups.

In skit `#20103`, the first row requires `1140 = 1` and the second `1170 = 0`. In a project copy, temporarily change the second target to `1140`. The same event would now have to be both complete and incomplete. Save, run [quest chain checks](story-chains.md) and restore the second row. Local ID validation at save time cannot catch all such contradictions.

## Start trigger

For a quest with a scene, choose **Start trigger**. Field labels change with the selected event. Preserve unused arguments on existing quests unless you know what they control.

| Event | First argument | Second argument |
| --- | --- | --- |
| Immediately, World map | Trigger on meeting the conditions or on the world map | Check against the original fields |
| Map locator, Enter map, Leave map | Map ID | Locator, entrance or exit number |
| Select a location on the world map, Walk on map | Map ID | As in the original record |
| Battle starts | Enemy ID | As in the original record |
| Enemy damaged | Enemy ID | Damage threshold 0–100% |
| Battle result | Enemy ID | Mask 0–7. Win 1, loss 2, escape 4 |
| Quest completed | Preceding quest ID | As in the original record |
| Arena result | Arena points | Original record argument |

For victory or escape, the bit values add up to `5`. **Enter map** on `#1020` should use `401001` and `1`. The following quest `#1030` triggers the moment `#1020` completes. This differs from checking for a completed quest the next time a map loads.

Under **Completion · scene**, enter the scene file ID. Quest `#1020` uses `10020`. Saving checks for a scene or a corresponding custom record in the project. Zero removes the binding. The card displays the next action from `next_`. The conditions panel leaves it read-only.

## Export and restore

Edited cards can remain in memory when you switch to another quest. Check the pending IDs at the bottom of the panel. Save each one or use **Reload from project** to discard unsaved changes for the current record. **Restore original values** fills the selected group only with its original game values. Click **Save changes** to remove that edit from the project.

With no drafts pending and at least one saved change, click **Export .bundle → Export folder**. Studio builds all saved conditions in a separate folder, reads the exported tables again and checks them against the project. Hover over the status line for the project path. It is usually `Quests/Quests.svsquests.json`. Older projects may use `Квесты/Квесты.svsquests.json`.

For a conflict between windows, note your intended values separately, reload the project, repeat the change and save. If you also changed an item reward, use a [combined build](story-rewards.md) to preserve both edits in the same table.
