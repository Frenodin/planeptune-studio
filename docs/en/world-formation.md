# Place clones on the arena plan and in 3D

A spawn uses two distances from the centre of the arena. The floor supplies the height. Lookout illustrates why `X = 3` on the plan becomes `X = −79.29` in the world.

## Check the centre against the map

In the [encounter project](world-encounter.md), choose battle `#1031` on map `103002`. Check locator `15` and `R 13` below the lists. **Encounter IDs** lets you copy each number separately. If you opened placements from [Map objects](world-map.md), also check the selected clone's name and game ID.

| Point | X | Y | Z |
| --- | --- | --- | --- |
| World centre | −82.29 | 12 | 53.35 |
| Lookout's local offset | +3 | from floor | +4 |
| Lookout in world space | −79.29 | 12 | 57.35 |

The offset is 5 m long and fits inside a 13 m radius. To check another pair, compare `X² + Z²` to `R²`. For example, `10 · 10` falls outside the circle even though each number is below 13.

## Top view

- Click inside the circle. X increases to the right, Z upwards. With focus on the plan, the arrow keys move the selected clone by 0.5 m. Clicks and arrow keys round to tenths. Points outside the circle are ignored.
- For precise input, use **X, m** and **Z, m**. The fields accept either a decimal point or a comma. If both values are individually valid and an error remains, check the diagonal distance.
- Purple marks the active clone. Click a teal circle to edit another member. Dark squares mark the stock roster. In this battle Guardian Angel `#5050` stands at `0 · 6`.
- Return Lookout to `3 · 4`. Click **Place in 3D**. You can check all clones on the arena in one window.

## Position and facing in 3D

1. Wait for the surface and models. Right-drag to orbit, middle-drag to pan and scroll to zoom. Clear **Walls** if a wall gets in the way. This changes visibility in the view only.
2. Select an entry under **Enemy**. The active clone has a gold ring and others have turquoise rings. Left-click the floor inside the arena. Coordinates round to hundredths. On overlapping floors, the surface nearest the locator level takes priority.
3. Compare **Relative to encounter center** and **World coordinates**. If you moved Lookout by mistake, enter `3 · 4` again after leaving the view.
4. Check **Set facing**, set `45°` and look at the gold arrow. On the plan, `0°` points along +Z, `90°` along +X, `180°` along −Z and `270°` along −X. Choose an integer from 0 to 359. Clear the checkbox for **Auto** so the game chooses the spawn direction.
5. Click **Apply positions**. If disabled, check each member for ground support and distance from the centre. Use **Back**, **Esc** or **Alt + ←** to leave without applying changes. If search is open, the first command closes it.
6. In the main window, click **Save project**. Reopen and verify facing in 3D. This window stores placements in the encounter project, separate from the map edits file.

If a point opened from a source card is read-only, close the view and correct the highlighted fields on the current enemy. If a model fails to load, check resource availability. A ring shows where you placed an actor but cannot tell you whether models or weapons overlap.

## Custom arena

Open **Custom encounter in 3D**. For an existing custom encounter, this button on the placement tab reads **Move center in 3D**. To start another battle in the same document, choose **Add encounter in 3D**.

In **Custom encounter center**, find map `103001`. Set the **Arena radius** slider to 6 m. The range is 3–30 m in 1 m steps. Click the floor and check the world coordinates. Aim near `−47 · 6 · −56` for Sentry. You do not need to match it to the last decimal. Pick an accessible level area away from doors and other battles.

Click **Use this center**. When starting your first encounter from the catalog, create the enemy after choosing the centre. When moving a roster, check it on the new surface immediately. The offsets carry over, so shrinking the radius can put part of the group outside the circle.

Set Sentry to `2 · 0` and `270°`. With that exact centre her world position is `−45 · 6 · −56`. She faces the centre. On save, Studio checks ground under the centre with a 0.55 m tolerance and under each member with an allowance for distance from the centre.

### What happens on approach

Studio allocates a custom battle ID from 1,000,000 to 1,999,999 and a locator from 100,000 to 1,099,999. Moving an existing centre preserves the numbers and spawn condition. Record them from **Encounter IDs**.

In game the arena radius limits placement. To start a custom battle, approach within 1.6 m horizontally of the centre with a height difference of at most 1.8 m. After entry, the trigger resets once you move over 3 m away horizontally or vertically. If the marker is missing, check the map, [story condition](world-encounter.md) and active profile.
