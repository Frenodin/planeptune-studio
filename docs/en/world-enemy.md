# Make a combat clone of a hero or enemy

The card supplies the source model and starting values. Each clone in an encounter has its own name, game ID, combat profile, rewards and position. Edits to the clone stay in its project.

## Compare two records

Open the [two-encounter project](world-encounter.md). Switch between the **Encounter** tab and the source cards. On a card, the **In this project** list shows where the source is used, the clone name and its offset from the encounter centre. Click an entry to see that position in 3D.

| Field | Lookout | Sentry |
| --- | --- | --- |
| Source | Dogoo, enemy `#110` | Uni, hero `#6` |
| Clone game ID if available | `7301` | `7302` |
| Health, HP | 288 | 307 |
| Level | 1 | 1 |
| Compatible AI | `110` | `3006` |
| Keep selected | `27`, `28` | `25`, `27` |
| Experience, credits, Disc Coins | 30, 24, 4 | 40, 60, 12 |
| Item ID | `100001` | `100001` |

Keep Uni's original stats. The distinction between her game ID, the new clone ID and the AI ID is easy to see in the package. In this example, Sentry's record has `heroSource = 6`, `id = 7302` and `ai.source = 3006`. Uni's party record stays in place.

## Fill in properties and avoid conflicts

1. Enter a **Battle name** of up to 64 characters. Remove vertical bars, angle brackets and control characters. Leading and trailing spaces are trimmed during validation.
2. Use the suggested **Game ID**. Studio starts automatic allocation at `7301`. You can manually enter a free number from 1 to 65535. Studio checks heroes, enemies, detected installed records and other clones in every encounter in the document. Each copy of the same hero needs a separate number.
3. Enter **Health, HP**. The lower bound for health and level is 1. Other numeric stats start at 0. Fields go up to 2,147,483,647. Any percentage adjustments at build time must fit that range too.
4. Expand **Level and stats**. For Sentry, keep **Base AP** at 8 and **Max AP** at 14. Base AP cannot exceed the maximum.

| Stats | What to check |
| --- | --- |
| STR, INT | Physical and magical attack. Uni starts with 13 and 16. The encounter attack multiplier affects both values. |
| VIT, MEN | Physical and magical defence. Uni's values are 13 and 14. Both use the defence multiplier. |
| AGI, TEC, SPD, LUK | Uni starts with 95, 105, 100, 100. Encounter attack and defence percentages leave all four unchanged. |

Changing the level field alone does not recalculate manually entered stats. For a group adjustment, open [difficulty settings](world-balance.md).

## Choose AI and actions

**Combat profile** offers profiles available for this record. If the card has no clone action, check that you selected a hero or enemy with compatible AI. The build also needs an accessible model prefab.

Uni supports profiles `3006`, `3016` and `3026`. Switch to another profile, then return to `3006`. Each profile selection checks all its attacks again. Keep only `#25` and `#27` enabled. Hover over the labels for their internal names, `30031_ATK_FirstPower` and `30051_ATK_Comb01`. For Dogoo with AI `110`, keep both attacks.

At least one attack must remain checked. If a [phase](world-balance.md) uses a particular attack, verify that reference after changing AI. The number here identifies an action in a profile. Two characters with action `#27` can perform different moves.

## Victory rewards

The original Dogoo grants 30 experience, 30 credits and 50 Disc Coins. For Lookout, change the last two values as shown in the table. Uni's original rewards are all zero, so enter them manually.

**Item ID** accepts one game ID for a guaranteed reward. Type `100001` as digits. Use `0` to remove the item. Before building, check the overall reward percentages under **Encounter roster**. They change the three numeric amounts and preserve the item ID.

## Check and restore

Use **Encounter IDs** near the bottom to copy the source, clone, AI, map, battle, locator, attack or item ID individually. The menu also lists unchecked attacks. Refer to the form to see which actions are enabled. With several clones in the roster, **Copy all clone IDs** puts their numbers on separate lines.

Save the project and reopen it. For Sentry, check the two remaining attacks, AP and rewards. Before saving, **Revert edits** restores the whole document. After saving, correct the fields manually or open an earlier copy and [rebuild the package](world-encounter.md).
