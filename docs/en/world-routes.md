# Pedestrian and enemy routes

Adjust a pedestrian's speed in Planeptune's residential area, then create a patrol at an enemy spawn. Both tasks use **Map objects → Detailed scene**. On a [custom section](world-sections.md), use the object controls and navigation mesh instead.

## Adjust speed on an existing path

On map `107002`, select **Pedestrians**. Find `MapLocator_NPC_WALKER_1` near `43.09 · 3.92 · −54.25`. Check the original values under **Route and movement**. This path has 21 waypoints. Both speeds are 1.1 m/s, direction is **Forward**, and **Curve** is enabled.

1. Set **Min and max speed · m/s** to `1` and `1.4`. Leave the points and direction unchanged. Click **Save**.
2. Select the first waypoint and click **Focus** inside the route panel. Repeat for the last waypoint. This button focuses the specific waypoint, while F focuses the object.
3. Reopen the map. Confirm a speed range of 1–1.4 m/s and 21 points. Click **Reset** to recover the original speed and path.

An **NPC** and a **Pedestrian** may stand close together. Movement needs a `npc_walker` row. A [resident copy](world-instances.md) carries over appearance conditions and dialogue.

## Draw a short patrol

1. On `103001`, open **Spawn points** and select `MapLocator_ENEMY_1` near `−54.23 · 6 · −45.57`. Choose the locator itself. The route belongs to the group spawn.
2. Keep **Back and forth** and clear **Loop**. Leave patrol and chase speeds at `0` and `0` to use the game's speeds.
3. This locator starts with no waypoints. **+ Point** creates two local points, `0 · 0 · 0` and `2 · 0 · 0`. Inspect the segment from above. If it crosses an obstacle, select the second point and click **Pick on map**.
4. Click the desired floor position. Studio converts it to coordinates relative to the locator and saves immediately. Esc cancels the pending click. For manual entry, click **Save** before switching waypoints.
5. For a circular patrol, add a third point, move it off the line and then enable **Loop**. Check the final segment from point three back to point one.

## Limits and behaviour

| Setting | How it works |
| --- | --- |
| Direction | **Back and forth**, **Forward** and **Reverse** determine traversal order. |
| Loop and curve | Loop joins the end to the start. Curve requests smooth movement. The editor draws straight segments between control points. |
| Insert and remove | **+ Point** inserts the midpoint of a segment or adds 2 to local X after the final point. **Remove point** immediately attempts to save the shorter route. |
| Count and distance | Open paths take 2–256 points and loops take 3–256. Neighbouring points must be at least 0.01 m apart, including the closing segment of a loop. |
| Coordinates | X, Y and Z are relative to the locator, within ±200,000. Zero coordinates specify its origin. |
| Speeds | A pedestrian needs at least 0.01 m/s. For enemies, a zero in either field retains the corresponding game speed. The second value must be at least the first. The upper limit is 100 m/s. |

The editor supports locators with one set of options and at most one original path. If the panel is missing, check the layer and select the locator itself instead of a member, trigger or model. [Export](world-map.md) validates the locator reference, values and segment dimensions. It cannot guarantee that a character will walk the whole path unobstructed.
