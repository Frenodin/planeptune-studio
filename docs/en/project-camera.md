# Adjust the battle camera

**Battle cameras** edits settings in `BattleCameraSettings.asset` for game camera modes. Each mode has shared settings. Changing distance here affects battles that use that mode. To zoom a model in Studio, adjust the view in the [3D viewer](hero-viewer.md).

## Move mode 0 slightly farther away

1. Create a [separate project](project-start.md) called “Patrol camera”. Open [Record editor](project-records.md) → **Battle cameras**.
2. Select row #1, **Mode 0**. Build 11797782 has eight rows, #1–#8 for modes 0–7. The record number is one higher than the mode number.
3. Check the original **Distance** `3`, **Vertical offset** `0.4` and **Horizontal offset** `0.85`. Set distance to `3.25` and the vertical offset to `0.45`. Keep the horizontal offset and speeds unchanged. Decimal points and commas are both accepted.
4. Click **Save**. Enable **Modified** and reopen #1. In [Compare with game](project-review.md), check `camera/1` and confirm only two fields changed, `camera_offset_distance_` and `camera_offset_vertical_`.
5. Click **Export tables** or test a [combined build](project-build.md). **Fields .svsmod** does not support camera records.

## Available settings

| Group | Accepted values |
| --- | --- |
| Main distance | 0.1–50 |
| Main vertical and horizontal offsets | −20 to 20 |
| Movement, rotation and tilt speeds | 0–200 |
| **Switch actor, s**, **Skill transition, s**, **Elimination, s** | 0–30 for each transition |
| **Focus**, **Target**, **Death**, **Game over** | −50 to 50 for distance, Y and X offsets in each group |

The main distance must be positive. Separate focus offsets can have either sign. Start with one mode and small changes. Other modes have their own original values, including zero speeds. Use the field tooltip or reset the record to restore them.

## Check and restore

To check saving and export, reopen the project and verify the report. To assess the in-game framing, use a separate test installation with the edit prepared and one encounter with a weak Dogoo #110, level 1, 288 HP. Confirm the situation actually uses the intended camera mode. End the check as soon as the framing is visible. This edit requires no victory or rewards.

To restore the mode, select #1 and click **Reset record**. Repeat the comparison with the game. If files were already applied on a test stand, restore the previous build separately. Resetting in the editor changes only the project document.
