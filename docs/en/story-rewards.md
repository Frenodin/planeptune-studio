# Change a quest reward and keep the objective

Request `#2030001` now requires fewer enemies. Reduce the reward from five units of Healing Grass to three. Conditions and rewards live in different documents. The final build needs both edits in the same table.

## Identify the reward source

| What the card shows | Where to edit |
| --- | --- |
| Request item and quantity | [**Record editor → Quest rewards → Orders**](project-records.md) |
| Shares for a story quest, side quest or skit | **Quest rewards** in the corresponding category |
| Item or music labelled **Scene row** | [Linked scene commands](story-commands.md) |
| Enemy reward | [Clone profile](world-enemy.md) and encounter percentages |
| Chest reward | [Chest contents](world-loot.md) on the specific map |

For example, quest `#20` uses scene `#20`, whose original row 438 grants `N-Gear #1000001 × 1`. Quest `#10` uses scene `#40190`, where row 46 unlocks gallery music `#5`. The card looks for positive `DATABASE_ITEM_ADD` commands and `DATABASE_UNLOCK_GALLERY_BGM` commands. It lists matches regardless of the branch taken during play. Matching IDs in different tables can refer to different rewards.

## Edit items

1. To keep both edits together, use one active **Mod project**. Make the [enemy count change](story-conditions.md) in it and open **Record editor**.
2. Select **Quest rewards → Orders**. Enter `2030001`, press Enter or **Find** and open **E.V.P.**. The source is `DbTweetOrder`.
3. Under **Item 1 → Quantity**, keep `#100001` and enter `3`. Pairs 2 and 3 should be **None** with `0`. For a new reward, select an existing item and a quantity of 1–999. When removing an item, clear its quantity too.
4. Click **Save**, then check **Modified**. Find the same entry and verify the quantity of 3. Hover over the field to compare the original value. The change is stored in `Records.svsdata.json`.

Other categories offer **Shares** from 0 to 100 in place of item fields. For example, `#1020` starts at 0. To check the form, enter 1 and click **Cancel editing** to leave that change out of your project.

## Build conditions and rewards together

For reward edits alone, use **Export tables**. Wait for verification and open the folder at the displayed path. **Fields .svsmod** covers a subset of item and skill fields. Use table export for quest rewards.

If you also edited conditions, exporting separately will produce two versions of `database_object_assets_all.bundle`. Copying one over the other would lose part of the work. In the shared project, open [**Mod project → Project review → Test export**](project-review.md). Then click [**Build project → Open build**](project-build.md). Check for **Tables merged** and inspect `project-output.json`. In this example the final record for `#2030001` should have `target_.target_count_ = 6` and `reward_.reward_item_[0].count_ = 3`.

The conditions panel and card may show the original item reward because the separate reward edit comes from the record editor at build time. Check each value in its own editor and verify the merge. If two edits set different values for the same field, choose one value, save it and build again.

Confirming **Reset record** in the record editor removes saved reward changes for the selected quest. To undo the enemy count change separately, restore the original condition group and save it. Rebuild any remaining edits.
