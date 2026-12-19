# Change IDs and update references

A copied item may claim a number another mod already uses. Editing the ID alone in a file leaves the shop pointing to the old number. In **Change IDs**, preview the references Studio can update, then apply the operation in one step.

## Which numbers can move

| Custom records from the record editor | ID range |
| --- | --- |
| Items, including equipment | 600001–699999 |
| Shop listings | 95000–99999 |
| Status effects | 31–999 |
| Skills and EXE | 15000–19999 |
| Custom quests with scenes | 80001–89999 |

Set a mod library in settings and open a [named project](project-start.md). Checks use the current profile. The list includes new records from `Records.svsdata.json`. This tool cannot change a built-in item ID, a map ID or a hero number from the wizard.

When creating a copy in the [record editor](project-records.md), **Suggest** proposes an available ID. Use **Reserve ID** to claim a number in advance. The summary distinguishes game IDs, numbers used in this project and reservations by owner. A `●` marks the current project. **Cancel editing** keeps the reservation. Use **Release** only for your own unused reservations.

## Move Polaris and its shop reference

1. Make sure [Polaris #603106](hero-gear.md) and [listing #95606](hero-shops.md) are saved. Capture a [version](project-versions.md) called “Before renumbering”.
2. Open **Mod project** → **Change IDs** → **Load records**. Check the item category and title.
3. To the right of the arrow for #603106, enter `603116` without a hash sign if available. Leave the shop listing’s own field blank to keep its ID.
4. Click **Preview changes**. Verify the profile and both plan entries, the item `#603106 → #603116` and the same change in `shop/95606 · item`.
5. If the plan matches, click **Apply changes**. Back in the editor, search for `603116`, check its stats and open shop listing #95606. The item field should contain the new number.

The same method works for a [custom status and skill](hero-exe.md). When moving #188 to an available #189, look for `skill/16561 · status0` in the plan. You can enter both changes before previewing. Editing the proposed numbers requires a new preview.

## What the plan checks

Along with the record key, Studio recognises a number of reference types. These include items in shops, rewards, chests and supported `DATABASE_ITEM_ADD` commands, effects in skills, battle form skill slots and some quest conditions. Changing a custom quest also updates the related scene and title numbers. Review each entry by file and field.

Text mentions, external packages, other projects and existing player saves receive no global replacement. After applying, search for the old number using [Find references](project-review.md). Matches from another category may be harmless.

## If Apply changes is disabled

- For a duplicate or an out-of-range number, pick another ID. Check whether another project in this profile reserved it.
- For **Cannot identify reference type**, locate the indicated document and field. Clarify the reference in its own editor and preview again. Matching digits alone are insufficient to infer the target.
- If the profile, project contents or record changed, load the list again. The earlier plan is no longer valid.

To undo the move, use one step in [History](project-history.md). Check reservations for both numbers after rollback. Previously built packages keep the earlier IDs. Test export and build again before distribution.
