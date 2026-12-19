# Custom maps, terrain and section appearance

Build a separate map with two rooms. One will hold a switch and the other a chest. We will check whether an actor can get through the doorway. You can start with just the editor and the SvS catalog.

## Two ways to start

Open **Import from other games** in the editor. Look for the map controls near the top of the window. An empty map needs no source game. If the object panel is missing in 3D, let the main editor load the catalog and reopen the import window.

- **New map…** creates a `.svsworld` project with its own geometry. We use this route below.
- **Open map…** accepts `.svsworld` and `.glb`. Choose `.svsworld` for section editing. A standalone GLB opens in the model viewer. For projects made with **Whole map**, see [Import maps](import-maps.md).

To put a room directly inside an existing SvS map, use [**Map objects → Areas**](world-areas.md).

## Create two rooms

Click **New map…** and fill out the **New location** window.

| Field | Example | Options |
| --- | --- | --- |
| Map ID | `913207` | Integer 1–999999. Maps with matching IDs get separate files. |
| Width, length | 24 and 16 m | Each takes a whole number from 8 to 256 m. The origin is at the map centre. |
| Surface | Tile | 1 m grid, Grass, Sand, Tile. |
| Layout | Interior · two rooms | Open terrain, hall, two rooms or hall and two rooms. |
| Ceiling height | 4 m | 3–12 m for interiors. |
| Doorway width | 2 m | 1–6 m for layouts with partitions. |

Click **Create map**. Record the path to `studio-map-913207-….svsworld` in `Imports/World` and select section `001`. Keep the section number when sharing your results. Sections can share models but have separate edits.

In the 3D window click **Copy map ID**. In this example you should get `913207` on the clipboard. When you open a file from disk, the viewer reads the ID from the `map-913207` part of its name. If you renamed a GLB and removed the number, the viewer may copy `0`. Check the original filename.

In the layer list choose **Map objects → View section in 3D**. Double-clicking a section also opens the selected layer. The left room has floor around `−6 · 0 · 0` and the right room around `6 · 0 · 0`. The centre of the doorway is near `0.5 · 0 · 0`.

## Controls and layers

In this window, **left-drag** to rotate and use the wheel to zoom. **Auto-rotate** starts a rotating view. **Reset view** returns the camera to the map. Clear **DirectX 11** if rendering fails. **Right-click** open ground to set coordinates or an object to select it. Double-click a list entry to focus it.

| Layer | What to use it for |
| --- | --- |
| Map objects | View geometry, place objects, shape terrain, adjust lighting, edit [events](world-actors.md) and enter [Play Mode](world-play.md). |
| World collision | Inspect physical support. Terrain and environment controls are also available here. |
| Camera collision | Inspect camera obstacles if the project contains this mesh. |
| Walkable surface · NavMesh | Check routes and travel costs after [building a mesh](world-navigation.md). |

Available layers depend on section data. The summary shows section, object and triangle counts, skipped models, missing textures and space saved by sharing textures.

## Try a terrain brush

Before the doorway exercise, raise the floor once and undo the change.

1. Enter `−8 · 0 · 4` in the coordinate fields or right-click the nearby floor. Expand **Terrain and surface**.
2. Select **Raise or lower**. Set radius to `2`, Y to `0.25` and band to `1`. Click **Apply brush**. The centre rises. A negative Y lowers it.
3. **Level to height** takes Y as a target elevation. **Band ± m** limits the affected height relative to the brush centre. A narrow band separates the floor from the ceiling. All original geometry in the brush and band can be affected, including other models.
4. Click **Undo** inside the terrain panel. Check the remaining stroke count. If a NavMesh exists, Studio tries to update it. Rebuild it in the section window if prompted.

The brush accepts a radius of 0.1–256 m, a Y offset or target within ±1,000 m, and a band of 0.01–100 m. A section can store up to 256 strokes. If the brush misses the surface, check centre height and band.

## Nature, water and weather

For a trial planting, select **Type and contents → Pine**. Use `7 · 0 · 4`, yaw `0`, width `4`, count `6` and seed `42`. Click **Add**. You can try this on an **Open terrain** map of the same size. **Tree**, **Pine**, **Grass** and **Rock** use width as the planting diameter. The centre needs ground support. Some samples near an edge may be skipped.

One patch can place 1–256 points, with up to 16,384 points in a section. Width ranges from 0.1 to 256 m. The seed is a whole number from 0 to 2,147,483,647. **Water** creates a single plane with width and length in the same range. Click **Update** to recalculate a selected patch or **Undo** in the object panel to remove the trial.

Under **Lighting and weather**, select **Day**, **Sunset** or **Moonlight**, then **Clear**, **Rain** or **Snow**. After selecting the time preset, adjust azimuth 0–360°, elevation 5–90°, intensity 0–2, and fog and shadow strength 0–1. Use the checkboxes for object shadows and water reflections. **Apply and save** stores these settings. To restore an earlier setup, re-enter and save the old values.

In 0.1 Beta, plantings, water, weather and standalone **SvS model** entries are available for editor previews. The section exporter omits their appearance from the game package. For static scenery that exports, use the [object library](world-actors.md).

## Keep the files together

Section files `.001.svsobjects.json`, `.001.svsterrain.json` and `.001.svsnav` appear beside the `.svsworld` as you save placements, terrain and navigation. Keep them with the map and the `Objects` folder if you used the library. Creating another map with the same numeric ID will not pick up these layers. Continue to the [doorway test](world-navigation.md) before placing an obstacle.
