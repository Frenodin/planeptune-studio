# Items and individual field edits

Use an item card to trace where an item appears. **Record editor** stores changes in a project. With Healing Grass #100001, you can follow its references, raise the stock limit and choose an export format.

## Read the card

1. Find #100001 in the catalog. The original buy price is 250, the sell price is 125 and the stock limit is 50.
2. Check the item’s uses. When there are several links, type `110` in the search box inside the list. The Dogoo rows include slot numbers and coefficients. Try `DbShop` to find shop entries. Clear the query to see all references again.
3. Open `DbShop` #90001. When a reference has no dedicated card, the editor shows the raw data, table, row number and path. You can copy the ID and locate the file. A `DbSkill` reference can take you to a skill card.
4. Expand the raw item data. The first element of the grass’s `custom_` array is `70001`, a reference to its consumable action. The same array represents other links for [equipment](hero-gear.md).

Uses come from direct references in game tables. They include character equipment, guaranteed and random drops, shops, chests, lotteries, orders and arena rewards. Items with a model offer [3D viewing](hero-viewer.md). For other items, check the icon, text and game fields. Zero-value modifiers are hidden.

## Raise the stock limit to 60

For a standalone package, start with a project that has no other record changes.

1. Select the grass and click **Record editor**. Check **Items** and ID `100001`. You can narrow the list to **Consumables**, enter the number and press `Enter`. A search for `100001` can also find Healing Grass Z #5100001. Check the ID on the right before editing.
2. Set **Stock limit** to `60`. Keep **Item effect**, the description and prices unchanged. Hover over the field to see its original value and allowed range.
3. Click **Save**. Enable **Modified** and check for the dot before the ID. Reopen the record and verify `60`. Check the result in Record editor because the main item card reads game assets.
4. Click **Fields .svsmod**. Two packages appear in the output folder. Import both under **Mods**, the shared `local.svs.studio.fields` adapter and the package containing your changes.

## Choose a format for other changes

| Task | Export method |
| --- | --- |
| Only buy price, sell price or stock limit on existing items | **Fields .svsmod**. Prices accept 0–99,999,999 and stock accepts 1–999 |
| Only power, break, hit count or AP on built-in skills changed through Record editor | The same button. These can be combined with supported item fields |
| A new item, a different name, description, effect, modifiers, shop availability or another record type | **Export tables** |

Both commands process all saved changes in `Records.svsdata.json`. Filtering the list does not narrow the export. If one edit requires full tables, the field export reports its type and ID. Table export creates a folder with the game’s path structure and checks the containers by reading them back. Avoid combining two complete versions of `database_object_assets_all.bundle` from different projects.

## Make a separate consumable

For practice, select the grass, click **Create copy** and choose a free number from 600001–699999. Name the copy “Trail Kit”. In **Item effect**, choose Healing Pod #100002 to borrow its action settings and icon. Update the description, price and stock limit manually. Save the copy and add it to a [shop](hero-shops.md) if you want to sell it.

## Undo and recovery

**Cancel editing** discards current input and clears its draft. When **Recover draft** appears, review the restored fields and save them. If the source revision has changed, the draft stays under `.drafts`. **Reset record** removes saved edits on the selected row or deletes a created copy from the project. Remove dependent shop listings and rewards first. To reverse an installed change, roll back the corresponding mod in the profile.
