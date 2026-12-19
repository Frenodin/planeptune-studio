# Shops, prices and availability

Each `DbShop` row links a shop, an item and its availability conditions. The price comes from `DbItem`. To sell [Polaris](hero-gear.md), use two different numbers, item ID #603106 and new listing ID #95606.

## Add a listing alongside the original

1. Save Polaris in the same **Record editor** project. Substitute the item ID you chose if it differs.
2. Choose **Shops**, then **Weapons**. Find row `91034` and press `Enter`. It sells Smart Rifle #200602 for 750.
3. Click **Create copy**. Enter `95606` if available, or keep the suggested ID from 95000–99999. The shop row ID and the item ID refer to different tables.
4. For **Shop**, choose **Weapons**. Find `#603106`, Polaris, 880 in **Item · price**. Set **Availability from** to **Immediately**. Keep **For sale** on **Yes**.
5. Click **Save**. Enable **Modified** and verify the item and price on listing #95606. Clear the filter and check the original #91034.
6. Click **Export tables** and keep the entire output folder. The new listing depends on the item, its text and the shop record. Saving and checking the export require no game launch.

## Delay a listing

To unlock the listing alongside another item, choose a built-in shop row under **Availability from**, for example #91035. It has a requirement with target `12010`. The editor copies that row’s requirement array. The target number does not indicate the price or a chapter number.

**Immediately** clears the listing’s own requirements. The shop itself must still be accessible in the game. Change the shop to control where the item appears. The choices are **Items**, **Weapons**, **Accessories** and **Arena**.

## Change a price or withdraw an item

- **Price** — Save the current listing and click **Item price** to open its item record. Change **Buy price**, save and return to the shop. Every listing using that item ID will use the new price. For a separate price, make another item copy.
- **Withdrawal** — Set **For sale** to **No** and save. The project marks the listing **Removed**. The exporter omits it from `DbShop`. The item and any other listings stay intact.
- **Restore** — Choose **Yes** and save, or reset the edit on a built-in listing. To delete a new listing, click **Reset record**. Remove the shop row before resetting the item itself.

If Polaris is missing from the list, confirm you saved the item in the same `Records.svsdata.json`. Clear **Modified** to reveal the source rows. New listings and availability changes require [table export](hero-items.md). **Fields .svsmod** only covers supported numeric fields on existing items and skills.
