# Two prices for one rifle

Make two mods for the Smart Rifle `#200602`. Both change its buy price. The second also lowers its sell price. Keep the first mod’s buy price and the second mod’s sell price. You can check the result with the game closed.

## 1. Export two variants

Open **Record editor → Items** in a clean project and search for `200602`. Check the name and original numbers. If you have other saved table changes, [separate them first](project-records.md).

1. Set the buy price to **640**, leaving the sell price at 375. Save the record and choose **Fields .svsmod**. Keep the path to this export as A.
2. Change the same record to **690** for buying and **360** for selling. Save again and export to a new folder B.
3. Each folder contains a `local.svs.records.…` change package and the shared `local.svs.studio.fields` adapter. Compare the change package IDs. This exercise needs two distinct IDs and one copy of adapter version 1.1.0.
4. Create an `Armory` profile in the [library](library.md) and import all three packages together. Check the enabled count. Expect **one** unresolved field.

## 2. Pick the value

In **Mods → Conflicts**, find `DbItem/200602/money_buy_`. The original value above the choices is 750. Click **640**. A check mark identifies the choice for this profile. The conflict count should drop to zero.

Open **Effective fields** and select the rifle. The first column can say “Character stat” even for an item. Check the table and ID above the rows.

| Field | Original | A | B | Result |
| --- | ---: | ---: | ---: | ---: |
| Buy price | 750 | 640 | 690 | **640** |
| Sell price | 375 | — | 360 | **360** |
| Stock limit | 99 | — | — | **99** |

A dash means that the mod supplies no value for that field. In the verified profile two out of three fields changed. The plan picked up the sell price automatically. The column on the right identifies the package and version responsible for each change.

## 3. Check persistence and undo a choice

Close the library and reopen the profile. Run **Verify profile** and check both prices. To reconsider a decision, click **Reset selection** in the conflict. The buy price will need a choice again. Selecting **690** changes just the first row.

An update retains a field choice when the same providers still offer the same values. Check the counter after every version switch. To carry decisions over, [export the profile with its choices](transfer.md).

## What the manager can resolve

| Situation | Action |
| --- | --- |
| Separate fields or identical offers for a field | Check the automatic result in **Effective fields** |
| Two different values for a field | Pick a value in **Conflicts**. Moving packages up or down leaves the decision open |
| Different ordinary resources targeting one path | Choose one **whole file**. Equal hashes and sizes need no extra choice |
| Colliding code, protected paths or incompatible file types | Adjust the profile or get a compatible package. DLLs cannot be merged line by line |
| Unexpected original value or unsupported record | Confirm the game build and recreate the edit from the original record. Use table export for more complex changes |

## Which fields are supported

The field reference for build `11797782` covers 10 heroes, 230 enemies, 723 items and 240 skill records. This is a subset of the catalog. Each record has its own set of supported fields. Item and skill patches require `local.svs.studio.fields` version 1.1.0 or later within the 1.x series.

A `.svsfield.json` edit describes a table, ID, field, original and replacement value. Format 1 accepts nonnegative values. HP and hit count must be positive, stock must be between 1 and 999 and prices must be at most 99,999,999. The original value check helps catch mismatched game tables. Finish by opening the [deployment plan](deployment.md).
