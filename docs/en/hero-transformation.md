# Battle forms and HDD transitions

Built-in heroes #1–8 have two independent editors. **Battle forms…** changes HDD requirements, stats and available moves in combat. **HDD transition** inside a [look](hero-looks.md) adds a visual entrance after the standard scene. For a new hero’s NEXT form, use the [form wizard](hero-forms.md).

## Set Uni’s battle rules

1. Open Uni #6 → **View in 3D** → [Try on](hero-fitting.md) → **Battle forms…**. The two columns represent normal and HDD forms.
2. Enable **Custom HDD requirements**. Set **Minimum level** to `9`, **Required EXE, %** to `70` and **Entry cost, %** to `15`. With a 10,000-point gauge, the threshold is 7,000 and the one-time fee is 1,500. After entry, EXE drains according to the game’s rules.
3. Leave the normal form unchanged. Set STR in the HDD column to `115`%. STR, VIT, INT, MEN, AGI, TEC, SPD and LUK each accept 1–300%. A value of 100% preserves the current stat.
4. Find `6043` in **Move or ID** and assign it to SP 1 in HDD. Then find `6051` and assign it to EXE in the same form. Assigned moves are available in battle in that form without learning them. Use **Game default** to retain the standard selection.
5. Click **Save to project**. Reopen the window and check the threshold, fee, STR and both slots. The rules are stored in `Combat.svsforms.json`. [Compare Uni’s entry with the sample](exercises.md#s8). Test and build the release in the project window. The rules require `local.svs.studio.combatforms` and `local.svs.battleforms`.

Minimum level accepts 1–99 and the threshold accepts 1–100%. The fee is a percentage of the full gauge. It must be lower than the threshold and can be zero. Meeting the threshold does not override other game restrictions on transforming.

### Combos and restoring stock rules

Each column has two lines with an opener and three follow-ups, three SP slots and one EXE slot. The lists account for slot type and actions available to the hero. Searching retains the current selections. **Normal → HDD** copies the stats and all 12 slots to the right column. Use it before fine-tuning HDD.

To remove the hero’s rules, click **Reset both** and **Save to project**. The hero’s row is removed when there are no custom requirements, move overrides or changed multipliers. If there are no other rules left, disable the previous battle forms mod in your profile.

## Set up the model entrance

Open **HDD transition…** in the [Polaris look](hero-looks.md). Select **Stars**, colour `#60CED4`, 10 sparks and 1,200 ms. Other options include **Halo**, **Petals** and **None**. The duration range is 400–3,000 ms and the spark count is 4–24.

Use **+ Add keyframe** and the delete buttons to leave two rows, then fill them in.

| Time, % | Lift, cm | Yaw, ° | Radius, cm | Height, cm | Spin, ° |
| --- | --- | --- | --- | --- | --- |
| 30 | 22 | −18 | 70 | 95 | 90 |
| 70 | 10 | 12 | 120 | 155 | 240 |

Lift and yaw control the hero. The last three values control the effect. Use 1–12 keyframes in increasing order from 1 to 99%. At 0 and 100% the model is in its original pose and the effect has faded. The remaining fields accept 0–65 cm, ±180°, 40–180 cm, 0–230 cm and ±720°, in order.

Click **Play**. Pause and scrub through 30 and 70% to check the effect against the wings. Click **Apply to look**, then **Save** in the look panel. To undo the change, choose **Use stock** and save the look again. See [HDD looks](hero-looks.md) for building and selecting the look in a profile.

## Battle controls

For a hero with available rules or extra forms, open the menu during active combat. Use `F4`, the up and down arrows, `Enter` and `Backspace` on a keyboard. On a controller, press the left stick and D-pad up, navigate with the D-pad, confirm by pressing the right stick or cancel with the left.

Read the reason beside an unavailable form. It can depend on level, available EXE or the hero’s current state. Exit the extra form first if the menu requests it. For an appearance check, enter one fight with Uni and Dogoo #110. Check entry requirements and EXE costs only when testing those specific rules.
