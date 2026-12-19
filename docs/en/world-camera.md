# Camera controls, bookmarks and frame comparison

Set up two views of a map and capture both before and after an edit. A second angle can reveal that a crate now blocks a path or hides a nearby object label.

## Explore in 3D

Open **Map objects → Detailed scene**. Click the viewport to give it keyboard focus. After editing a model, switch back to the **Camera** tool. Quick overview supports orbit, pan and zoom with the mouse. Use the detailed scene for keyboard navigation.

| Control | Effect |
| --- | --- |
| **F**, double-click a row or press Enter on a row | Focus the selected object. Enter in the search box cycles through matches. |
| **Tab** in the viewport | Switch between **Orbit** and **Free flight**. You can also use the mode list. |
| Right-drag | Orbit the focal point or look around from the current position in free flight. |
| Wheel and middle button | The wheel adjusts orbit distance or moves forward and back in flight. Middle-drag to pan. |
| **W A S D**, **Q** and **E** | Move along the view direction and sideways, descend and ascend. The **Speed** slider reads in metres per second. |
| Hold **Ctrl** or **Shift** | Movement and wheel speed use multipliers of 0.15 and 4 respectively. Ctrl also slows rotation and panning. |
| **Top**, **Reset view** | Look almost straight down or return to the starting view of the map. |

Turn off **Labels** if they obscure the target. **Editor models** display substitutes for points that have no geometry. **Inspect alone** puts the camera in orbit around the selected object. Return with **Show scene** or Esc before placing anything on the ground. Another Esc can close the window.

**SvS field of view** changes the viewing angle while keeping the camera in place. **DirectX 11** batches repeated models for rendering. If the scene disappears, clear the checkbox to try WPF. **Shadows and reflections** in DirectX 11 affect the preview. To change the map itself, use [Environment](world-areas.md).

## Make more room for the viewport

Double-click a panel heading or click **↗** to float **Layers and objects** or **Properties** in a separate window. Click **↙** or close the floating window to dock it. **⇄** switches sides for docked panels. Drag the divider to adjust the height of the layer list.

In a narrow window, switch between **Layers and objects**, **Map only** and **Properties**. Select an object first to enable properties. Expand **Tools** if the editing toolbar is hidden.

## Capture two runs

1. Find [chest #2502](world-map.md) on map `103001`. Press **F** and pull back until you can see the approach. Finish any open form or placement operation.
2. Open **Camera bookmarks**. Enter `Lakeside` in the route field and `Approach` as the point name. Click **+ Bookmark**. Route names allow up to 64 characters. A blank point name gets an automatic number.
3. Click **Top** and add a second point called `Clearing`. Use **Move earlier** and **Move later** to reorder points. **Go to** visits one bookmark and **Replay** travels the whole route. **Remove** deletes a point. Removing the last point also removes the route.
4. Click **Capture route**. Wait for the frame count and folder path. Change [lighting](world-areas.md) or [object placement](world-transform.md), finish editing and capture the same route again.
5. Click **Compare**. Choose each point in the list. The left pane shows the previous complete run and the right pane shows the latest. If you only edited chest contents, the image may be identical. Check item quantities in the chest properties.

A bookmark remembers the view, distance, speed, camera mode, visible layers, selection, formation variants, labels, editor models and isolated inspection state. Deleting an object may cause missing targets in the report.

## If comparison is unavailable

Studio needs two complete runs with the same bookmarks, route name, DirectX 11 setting and GPU effects setting. After reordering the points, capture both runs again. Keep the viewport size consistent when practical. Esc or **Stop** interrupts a run.

Edits to bookmarks save immediately in `Maps/Camera/103001/bookmarks.json`. Captures appear in the adjacent `Shots` folder. Each point produces one PNG with a maximum long edge of 1600 pixels. A `completed.json` file marks a finished series. These files stay in the workspace.
