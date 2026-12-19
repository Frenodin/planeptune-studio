# Triggers, barriers and travel links

On map `103001`, extend an event volume, inspect a barrier and explore three ways to move the player. Save a [top-down view](world-camera.md) first so you can compare the new bounds with the originals.

## Expand an activation volume

1. In the [detailed scene](world-map.md), enable **Events** and **Triggers**. Find `MapLocator_EVENT_1` near `−22.53 · 4 · −9.89`. This locator links to quest `20103`. Keep the link handy when checking conditions.
2. Select the locator or its `collider_start_` volume. Hold Shift while clicking if a model overlaps the volume. Expand **Trigger bounds**.
3. Leave the local centre at `0 · 2 · 0`. Change **Size · X, Y, Z** from `20 · 4 · 3` to `20 · 4 · 5`. Click **Save**, then **Focus** in the bounds panel.
4. The volume now extends one metre farther on either side along local Z. Check whether it reaches a neighbouring path. The quest conditions and linked scene stay the same.

The centre is relative to the owner. Its rotation and scale affect the volume's shape and location in the world. A box takes three full dimensions and a sphere takes a radius. Size and radius accept 0.001–200,000. Centre coordinates must stay within ±200,000.

## What an extra area does

**+ Area** saves another volume for the same action. A new box starts one width plus 1 m along local X. A sphere starts one diameter plus 1 m away. Select the new area, set its centre, save and inspect the bounds. This can cover a second approach to the event while keeping a single set of conditions.

A field supports up to 64 areas including the original. **Delete area** works on additional areas. **Reset** restores the whole original field. For a separate action with its own commands, use an [object event](world-actors.md) on a custom map.

## Open a passage

| Situation | Edit and restore |
| --- | --- |
| Rectangular locator barrier | On **Collisions**, select `collider_wall_` at `MapLocator_BARRICADE_1`. The original centre is `1 · 5 · 0` and size is `12 · 8 · 4`. Expand **Barrier and passage**, tick **Allow passage** and save. Use **Reset** to restore it. |
| Blockade at an entrance | Select `collider_blockade_` at a supported transition. The passage checkbox applies to the blockade. Edit the volume that moves the player separately. |
| Separate collision mesh | Select an original mesh outside an LOD group on the **Collisions** layer. **Disable collision** keeps the model visible. **Restore collision** reinstates the obstacle. |
| New decoration | Set up [physics for the copy](world-instances.md). |

Inspect all parts of a mesh before disabling collision. A shared mesh can contain both floors and walls. For a single passage, look for a local barrier and inspect it alone first.

## Doors, warps and changes of map

Select the locator row itself. Selecting its bounds hides the destination panel. For each example below, click **Save**, reselect the locator and verify the resulting action. **Restore** removes the link edit.

### Door

Select `MapLocator_DOOR_1` on `103001`. The original **Door action** is **Linked mechanism**. This mode requires an existing mechanism link on the map. **Interact** lets the player open the door manually and **Automatic** uses automatic opening. Before replacing the action, check which gameplay or story restriction the mechanism enforced.

### Warp

The original target of `MapLocator_WARP_1` is `#2`. Under **Warp → Target warp**, select `#4` and save. Other positive warp numbers on the same map are available. Confirm that the direction now reads `#1 → #4`. A return trip needs a separate link. For this exercise, restore the original target `#2`.

### Travel to another map

For `MapLocator_IN_2`, the **Exit** action is **Change map**. The **Destination map** is `103002` and the **Arrival point** is `#1`. When changing the map, wait for the arrivals to load and choose from the new list. Record both numbers. Export checks that exactly one matching point exists on the destination map.

- **Arrival only** keeps the point available for arrivals.
- **Leave dungeon** uses the dungeon exit action.
- **Select from menu** needs an existing menu group on the current map. An empty list means no group is available here.
- **Open linked imported map…** on an available entrance opens its linked [separate section](world-sections.md) in the editor.

Check the way back whenever you redirect travel between maps. [Map export](world-map.md) includes only the edits on that map. If both endpoints changed, package each map's data.
