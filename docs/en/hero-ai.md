# Enemy behavior

Use **Record editor** to change attack selection and distances for an existing enemy. This changes that enemy’s built-in behavior resource. To move one enemy on a map, use the encounter editor.

## Bring the Dogoo’s two near attacks closer in weight

1. Find Dogoo #110 in the catalog, level 1 with 288 HP. Click **Record editor**. Opening it from an enemy card selects **Enemy AI**. Check the ID in the list.
2. #110 belongs to **Actions 90002**. Find **Near 1 %** and **Near 2 %** in branch 1. Next to the action lists for #27 and #59, the original weights are `60` and `40`.
3. Enter `45` and `55`. Keep the actions and the medium and far weights unchanged.
4. Click **Save**, enable **Modified**, reopen #110 and check both weights. Hover over the fields to see the original values.
5. Click **Export tables** and check for **Verified export** and the output path. The export includes other saved changes in `Records.svsdata.json`. You can verify saving and reading the exported data back without launching the game.

## Understand a branch

The number preceding each field identifies its branch. The editor preserves the existing structure. If a branch depends on HP, the minimum and maximum HP percentages appear. The minimum cannot exceed the maximum.

| Settings | How to edit |
| --- | --- |
| Attack delay, variance, tracking and search delays | Fields marked “s” use seconds. Decimal values accept a point or comma |
| Range and movement | Set near and medium thresholds, forced range, chase speed, approach limit, escape range and orbit distance. The near threshold cannot exceed the medium threshold |
| Priorities | Near, medium and far have separate target selection weights. Negative values are allowed |
| Actions | Choose an action for each existing slot. The list comes from enemies that share this action set |
| Weights | Each Near, Medium, Far, Forced or Support group is checked separately in each branch. Each field accepts 0–100. Preserve the original total for that group |

The overall forced action percentage is a separate setting. Changing the near weights in this example does not guarantee action #59 in the first battle. A single encounter is enough to confirm the model spawned. It cannot establish the probability of an attack.

## Errors and rollback

For an **expected total** error, check the exact group and branch named in the message. **Cancel editing** restores saved values. To remove the saved change, select #110, click **Reset record** and confirm. Existing exports remain unchanged. If you already applied one, roll back that build in the test profile.
