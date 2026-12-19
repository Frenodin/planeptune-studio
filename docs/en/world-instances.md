# Copies, NPCs and the decoration brush

In the detailed scene, the same buttons use different sources. An NPC needs a template on this map, an enemy needs a free slot, and decoration physics needs your own copy of an environment model.

## Choose a suitable source

Open [Map objects](world-map.md). Finish entering coordinates and leave **Inspect alone**. If the buttons are missing, check what you selected.

| Selection | What **+ New** offers |
| --- | --- |
| An active **Environment** model with geometry | Choose a model from the original active meshes in this scene. Place one copy or paint with the brush. |
| An **NPC** locator | Choose templates backed by `DbNpcLayout` on the current map. |
| A member of **Enemies and variants** or **Encounters** | Choose a catalog enemy for a free slot in that formation. Selecting its parent requires a visible member. |

Enter a name or ID in the prototype search. Select a row and click a surface in 3D, or drag the prototype from the list onto the surface. Click **Cancel** or press Esc to stop waiting for a position. Row commands are also available from the context menu.

**Duplicate** or **Ctrl+D** immediately creates a copy offset along X. The first step is 1.5 m. The offset may increase if another added copy is already there. Check the support underneath and use **End** if necessary. The copy keeps rotation and scale. Duplicating an added decoration also carries over its physics settings.

## Place a second resident

1. Open `107001`, **Planeptune · Downtown**. Select the **NPC** layer and find locator `401` near `−93.58 · 0.10 · 269.87`.
2. Click **+ New**. Search the template list for `2300` and choose locator 401 with `DbNpc #2300`.
3. Click an open spot nearby. Check the new locator number and [model position](world-transform.md). The copy gets a new locator and keeps the reference to the resident.
4. Reopen the map. Check that the original point is still in place. Delete the new copy if this was just a trial.

A copy inherits the resident's appearance conditions and dialogue. This matters when the character is visible only at a particular story stage. For walking routes, see the separate [**Pedestrians** layer](world-routes.md).

## Add a member to just one variant

On `103001` find `MapLocator_ENEMY_1`. Its third formation has two Dogoos `#110`. Check that you picked that variant. The original member keys are `locator/8/0/set/3/0` and `locator/8/0/set/3/1`. The interface numbers slots from one.

Select a member under **Enemies and variants**. Confirm that the hint shows the expected group, variant and free slot 3. Use **+ New**, choose `110` and click the floor. After saving, check the third variant and a neighbouring one separately. To change the enemy's own parameters, open an [encounter project](world-encounter.md).

A formation has six slots. Export rejects a formation left empty by deletions. When replacing a member, make sure at least one enemy remains after all edits.

## Paint decorations along a trail

Select a small mesh in **Environment**. Click **+ New**, choose a prototype and enable **Decoration brush**. Start with a short stretch beside the trail.

| Setting | Example | Range |
| --- | --- | --- |
| Radius, m | 1.5 | 0.1–50 |
| Spacing, m | 1 | 0.05–100 |
| Slope limit, ° | 20 | 0–89 |
| Samples | 6 | 1–64, whole numbers |
| Seed | 42 | 0–2,147,483,647, whole numbers |
| Scale ±% | 12 | 0–95 |

1. Enable **Exclude area** and click the player's path. A red circle remains in the project. Tick the box again to add another exclusion. **Clear excluded areas** removes all brush exclusions on this map.
2. Enable **Avoid triggers and barriers**. Hold the left mouse button and drag along a surface. Gold dots mark accepted positions. The counters show candidates rejected for slope, blocked areas, spacing or missing support.
3. Release the button to save the stroke. Esc or right-click cancels it while drawing. A stroke can cover up to 64 sample circles and place up to 128 accepted copies. Spacing is measured in the XZ plane.
4. Press **Ctrl+Z**, change the seed or spacing and select **Repeat along last path**. Leaving the previous copies in place makes their positions count as occupied on the next pass. The last path remains available until the scene unloads.

## Configure physics and recover deletions

Select an added environment model. **Decoration physics** offers **Visual only**, **Static obstacle** and **Dynamic body**. For a low barrier, try collision multipliers `1 · 0.8 · 1` and click **Save physics**. Each axis accepts 0.01–100. For a dynamic body, set a mass from 0.01 to 10,000 kg and choose whether to enable **Gravity**. The editor displays bounds. The game simulates movement.

**Delete** or **Del** on an original object records an exclusion. Use **Removed → Restore** and check its name and key. If the freed slot is already occupied, delete the replacement first. Deleting an added copy removes its record, so use **Ctrl+Z** straight away to recover it. Undo also helps recover associated areas or group membership. Check the copy count again before [exporting](world-map.md).
