# Re;Birth items and DLC

**Re;Birth1, Re;Birth2 and Re;Birth3 on PC** have a dedicated **Items** button. It opens named rows from the `stitem` tables. Use it to read descriptions, identify compatible characters and inspect item geometry. Selecting a card leaves the SvS inventory unchanged.

## Compare a base weapon with a DLC variant

1. Choose **Re;Birth2 → Items**. Set **Base game → Weapons**. Enter `#1123`. Rifle lists character `#8`, Uni.
2. Note the model address and texture set. Click **View in 3D** or double-click the row. Return to the list.
3. If you have `NRB2DLC000000003`, choose **DLC** and look up `#1141`, Gate Keeper. Compare it with the first card.
4. Without that add-on, choose **Base game** and search for `#1124`, Heavy Revolver. This one uses different geometry.

| Item | Table entry | Row on card | Model in `data/GAME200001.pac` | Texture set |
|---|---|---:|---|---:|
| Rifle `#1123` | `stitem.gbin #45` | 638 | `model/weapon/101/r_weapon.ism2 #3844` | 1 |
| Gate Keeper `#1141` | `stitem03.gbin #4` | 14 | `model/weapon/101/r_weapon.ism2 #3844` | 5 |
| Heavy Revolver `#1124` | `stitem.gbin #45` | 639 | `model/weapon/103/r_weapon.ism2 #3868` | 1 |

The first two items share a mesh. Their table entries and texture sets distinguish them. Studio first looks for a DLC asset in that add-on’s archive, then in the base game. It does not substitute files from a different add-on.

## Read the fields

- **Copy ID** on a card copies the game’s item ID, such as `1123`. In the [file browser](import-browser.md), the same command returns the full file address, such as `351710/data/GAME200001.pac#3844`.
- **Character IDs** come from the source compatibility mask. They apply within the selected game and do not assign SvS characters.
- **Buy**, **Sell** and **Limit** refer to the original item. In the tested table, Heavy Revolver lists 25,000, 2,500 and 99.
- The number after the table name identifies a file inside the archive. **Row** starts at one within that table. The model has its own filename, entry and archive.
- Hover over the icon to see its cell in `window/icon01.tid`. Both Rifle and Gate Keeper use `#7`. One icon can represent many different items.

## Why the 3D button may be disabled

Try `#3`, Healing Drink, in the Re;Birth2 base game. Its card shows icon `#43`, a buy price of 2,000, a sell price of 400 and a limit of 99. It has no standalone mesh. Studio looks for individual models for weapons, outfits and accessories. Inspect HDD parts [on the assembled form](import-models.md).

Search accepts an exact ID with or without `#` or part of the original name. Categories include weapons, bangles, ornaments, outfits, accessories, HDD outfits, HDD parts and other items. Descriptions keep the source table language. Empty service rows and `<BLANK>` placeholders are skipped.

## Check catalogue coverage

These figures come from the tested installations with their particular DLC sets. Your results may differ. The model count indicates a matching entry was found, before individual 3D inspection.

| Edition | Named rows | Of which DLC | With a standalone model |
|---|---:|---:|---:|
| [Re;Birth1](import-rebirth1.md) | 2,534 | 670 | 1,201 |
| [Re;Birth2](import-rebirth2.md) | 2,250 | 125 | 900 |
| [Re;Birth3](import-rebirth3.md) | 2,823 | 674 | 1,071 |

To transfer the appearance to a character, use [equipment options and fitting](import-sets.md). In other games, look under **Items**, **Equipment** and **Weapons** in the file browser.
