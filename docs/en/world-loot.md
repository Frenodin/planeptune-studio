# Edit a treasure chest

Chest `#2502` on map `103001` holds one unit of item `100001`. Give it two, plus 75 credits and 5 disc coins. The chest stays in place and other sources of the item keep their original rewards.

## Locate the record

1. Open **Map objects → Find map** and enter `103001`. Choose **Geo Frontier Hill · Lakeside Outskirts**.
2. Switch to **Detailed scene → Chests and items**. Search for `2502`. Select the chest itself near `−257.54 · 6 · −29.92`. Check for `DbTreasure #2502` in properties. Its locator number is `2`.
3. Expand **Chest contents**. Compare your values with the original column below. If they differ, the map may already have saved changes. Keep a project copy before replacing them.

| Field | Original | This example |
| --- | --- | --- |
| Item 1 | `100001` | `100001` |
| Quantity 1 | 1 | 2 |
| Items 2 and 3 | empty | empty |
| Credits | 0 | 75 |
| Disc coins | 0 | 5 |

Click **Save loot**. A dot appears in the heading when the contents differ from the original record. Reopen the map, find `2502` and check the `#100001 × 2` link and both amounts. For comparison, inspect chest `2501` at locator `1`. Its original contents are `100029 × 2` and 150 disc coins.

## Add and remove items

Choose an item from the list or enter its ID with or without a number sign. Try `100002` with quantity `1` in the second row. When you revisit a saved item, the tooltip shows its stock limit. Both `100001` and `100002` have a limit of 50. A chest accepts up to three **distinct** IDs. To supply more of the same item, change the existing row's quantity.

Quantities must be positive whole numbers. To remove an item, clear its name. A zero in a filled row causes an error. Both currencies accept whole numbers starting at zero. Use the item link to check its price and purpose before changing the reward balance.

## If the panel is missing

Select the chest row and check the properties for a `DbTreasure` number. Its trigger opens the [interaction bounds](world-triggers.md). A map may have a model or locator without any associated loot record. For example, treasure point `1` on `107001` has no such record. A visible chest alone does not provide editable reward fields.

## Undo or release

**Restore** in the contents panel returns the original loot, including both currencies. Restore any position changes separately in the [transform form](world-transform.md). To undo only the last save and keep earlier edits, press **Ctrl+Z** in the viewport.

To package the change, use [**Export .svsmod → Open folder**](world-map.md). If this chest is your only change, the three adjustments to its contents count as one map edit. Reopening the project is enough to check the numbers without launching the game.

This change affects a fixed reward and keeps the open flag. Editing a chest you have already opened in a save will not refill it. Random rewards stay unchanged.
