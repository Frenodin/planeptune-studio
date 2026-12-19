# Levels, gauges, combos and ally tactics

Give [Vega, based on Uni](hero-wizard.md), two short combo lines that can both be applied at level 9. All four sections are on the wizard’s **Character** tab. Choose a prototype first. Switching prototypes repopulates growth, gauge and combo fields.

## Starting level and XP

1. Expand **Levels and experience** and enable **Custom starting level and XP**.
2. Enter level `9`. In the **XP %** fields for levels 1–29, 30–59 and 60–99, enter `125`, `100` and `100`.
3. Check the hint. Uni’s table has a gap of 2,550 XP from level 9 to 10. While Vega is level 9, a 100 XP award becomes 125 XP.

The starting level, from 1 to 99, applies when a hero is created. It leaves an existing hero’s level intact. Rates from 1 to 1,000% affect incoming XP even in existing saves. The current level selects the rate. Level 99 has no next-level estimate.

## AP, tactical skills and EXE

Enable **Custom gauges** to override the prototype’s values. Save a baseline using the numbers below, then change one value at a time.

| Field | Example | Range |
| --- | --- | --- |
| Base AP and Max AP | 8 and 14 | 1–999, maximum at least equal to base |
| Tactical gauge | 1,000 | 1–100,000 |
| Recovery | 100% | 1–10,000% |
| EXE capacity | 10,000 | 100–1,000,000 |
| EXE gain and drain | 100% each | 1–1,000% each |

Clear the checkbox and save to inherit the prototype’s values again. These fields control the hero’s resources. Change the power of an individual attack in the [skill editor](hero-skills.md).

## Two combo lines at 3 AP each

Expand **Fighting style and combos** and check **Apply on map entry**. Set Rush, Power and Break to `120`, `100` and `100` percent. Each takes a whole number from 1 to 500.

| Line | Opener | Follow-up | Expected summary |
| --- | --- | --- | --- |
| 1 | #6001 Knock Bullet | #6021 Rush Bullet | 3 AP, Lv. 1 |
| 2 | #6002 Assault Raid | #6011 Beam Assault | 3 AP, Lv. 9 |

Leave positions three and four empty on both lines. Each line starts with an opener and takes up to three consecutive follow-ups. A move can appear only once across both lines. The summary above each line adds the AP costs and shows the latest unlock level.

Both lines and the multipliers apply on map entry once **all** selected moves are learned. If Vega is already level 8 in a save, changing the starting level will not unlock #6002. Learn the move and enter a map again. With assignment enabled, entering a map can overwrite combos you set manually in the game.

## Ally tactics

Under **Ally tactics · AI**, choose **Balanced**, **Offensive**, **Defensive** or **Support**. Changing the preset repopulates all three fields. For example, **Support** sets Search to 180 game ticks, Heal to 35% and Skills to 80%. Search accepts 1–3,600 ticks. The two percentages each accept 0–100% and do not need to sum to 100.

Save and reopen the project. Verify both lines, their costs and the tactic, then rebuild the hero set with **Export .svsmod**. Tactics apply to this hero on map entry. To stop enforcing the settings, choose **Use game settings**, clear the combo checkbox and rebuild the mod. You can change previously written combos in the game or return to an earlier save.
