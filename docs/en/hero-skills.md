# Skill parameters and hero assignments

A skill card opens a dedicated project for editing existing moves. Change Uni’s Venom Shot #6043 and grant it to Ram at level 18. For a new ID, a custom name or a different EXE sequence, use [a copy in Record editor](hero-exe.md).

## Check the source

Look up #6043 under **Skills and EXE** or follow the link from [Uni’s card](hero-cards.md). It is a rank A special skill for one enemy. Its original power is 150, break power 120 and hit count 1. The first slot holds Poison #11. Uni learns it at level 31 through `DbUnlock` #6021.

Keep three identifiers separate. `DbSkill` #6043 stores the move’s parameters, `DbUnlock` #6021 links it to a hero and level, and `30601_ATK_SpSkill03` identifies the action. The skill table also has a #6021, which is Rush Bullet. Record the table name along with the number.

## Adjust the attack

1. Click **Edit parameters**. On **Skill parameters**, change power from `150` to `165`. Keep break power at 120 and hit count at 1.
2. Check that **Effect** is Attack, **Target** is Enemy and **Target range** is One target. Each control’s tooltip shows the field name and original game value.
3. Open **Status effects**. There are ten slots. Keep Poison in the first and **No status** in the others. The card displays the assigned status name, power, duration and interval where applicable.
4. On **Learning**, leave Uni #6 at level 31. Check Ram #8 and enter `18`. You can also reach this tab from the card with **Assign to hero**.
5. Click **Save changes**. Close the window and check both unlock rows and power 165 on the card. In this example Ram gets `DbUnlock` #1060438.

The parameter change affects everyone using #6043. If Ram should have different power, make a separate copy. The learning list contains built-in heroes #1–10. Vega #46 from the wizard uses a copy of [her prototype’s](hero-wizard.md) rules.

## Choose the right fields

| Fields | What to check |
| --- | --- |
| Skill power, break power, hit count and AP cost | Hit count starts at 1. The other three accept whole numbers starting at zero |
| Effect, target and target range | Attack, heal, revive, apply status or special effect. Separately choose the recipient and whether the effect covers one target, an area or all targets |
| Power calculation | Calculated, fixed amount or percentage. Review the numeric value after changing the mode |
| Attack type, element and element power | Physical or magical damage and an element or None. Element power can be negative |
| Rank, distance, radius and combo bonus | Choose rank F–S and distance from lists. Radius accepts a nonnegative decimal with either a point or comma. Combo bonus power can be negative |

**Learning** is available for all three combo types, special skills and EXE with an action set. Item effects and Chain records cannot be assigned on this tab. The level must exist in the chosen hero’s progression. Unchecking a built-in owner stops future grants. A skill already learned in a save may remain.

## Save, export and restore

**Revert edits** restores the last saved values and assignments. **Restore original values** fills the tabs with the game’s defaults. To remove the saved edit, click **Save changes** afterwards. Reopen the skill if another window modified it.

After saving, you can [test the assignment](hero-skill-test.md). For release, click **Export .bundle** → **Export folder**. The project needs at least one saved change and no pending input. The export covers the entire `Skills.svsskills.json` project, including assignments. An older workspace may retain the name `Навыки.svsskills.json`.

Ram’s #8043 has the same action and type. For this transfer the exporter adds `StudioSkillAssignments`. Keep the whole output tree together. If the recipient lacks a matching action, an unlock rule alone cannot guarantee successful execution in battle. Before applying the export, check for conflicts with full `Records.svsdata.json` and quest exports that may write the same database container.
