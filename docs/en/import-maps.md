# Importing a map

A section is a part of a map with its own coordinate system. Select one section file in the browser and click **Whole map** to collect the other available sections into a project. This import path covers 21 editions. It is unavailable for PS Vita. Opening a single 3D model may show just one piece of scenery.

## Collect two sections from Game Maker

1. Select [Game Maker R:Evolution](import-game-maker.md) and the regular file list. If the media browser is active, click **All files**. Search for `/Map/1110/010/Division/FinalizeScene.unity`. Choose the scene with `HIGH` in its path.
2. Select the row and click **Whole map**. Studio looks for other sections of `1110` and collects geometry, available collision data and shared textures. Wait for the window titled with a `.svsworld` filename.
3. Check for sections `010` and `020`. The sample build produced 94 objects and 639,066 triangles, with no skipped models or missing textures. A different starting resource may also change the selected section.
4. Select **Map objects** and click **View section in 3D**. Compare the result with **World collision** and **Camera collision**. Inspect one section at a time. The same coordinates in two sections may refer to different rooms.
5. Keep the path displayed in the import window. The project lives in `Imports/World` under the projects folder. Click **Open map…** to reopen a saved `.svsworld`. Continue to [working with sections](world-sections.md) to place objects and test routes.

Riders has three sections for the same code, `1110`. If you start from `020`, the window selects that section and also lists `010` and `030`. Keep the game name with the map number.

## Find a starting file

The path shown in the browser determines whether the button appears. Leave the media view, clear the category filter and search for a distinctive fragment. Map and section numbers vary by edition.

| Source | Sample path or fragment |
|---|---|
| Re;Birth1–3, Sega Hard Girls, mk2, Victory, ReVerse | `model/dungeon/map/0300/001/col_ground.ism2` |
| VII | `model/map/0100/001/model01.ism2` |
| Game Maker, Riders | `/HIGH/Model/Map/1110/020/Division/FinalizeScene.unity` |
| Action Unleashed, MegaTagmension | `bg/bg00_00.cat/data#0` |
| Ninja Wars | `mdl/tmd/bg00_03.tmd2` |
| Hyperdevotion Noire | `Model/Map/Battle/btmap03.pck/btmap03_mod.mdl#0` |
| Virtual Stars | `055/MODEL/MAP/1000/040/collision.cms#136` |
| 4 Goddesses Online | `bg/Maps/map00_00.umap` |
| Neptunia (PS3) | `3D/Dungeon/0100/0001/Model01.PSSG` |
| SvS (Switch) | `low_map_1500_010_finalizescene_scenes_all.bundle` |
| Unlimited | `map_1600_010__qual_low_scenes_all.bundle` |

For ISM2, choose `model` with a numeric suffix, `col_ground` or `col_camera`. In mk2, for example, try `0200` in place of `0300`. For PSSG, numbered models and `Collision.PSSG` qualify. In Virtual Stars, select the CMS used to locate surrounding models. In 4GO, select the UMAP level itself.

## Choose a format

Re;Birth1–3, VII and Sega Hard Girls offer extra actions on ISM2 map entries.

- **Preview cell** quickly assembles one base game section for inspection. A separate sky dome may be hidden.
- **Cell GLB** creates and opens a static `.glb` with geometry and textures. Use **Open map…** to view it again. Choose base game resources for this workflow.
- **Whole map** saves a `.svsworld`. You can select a section, build a NavMesh and later export a section or a [set for the game](world-sections.md). The mod includes the prepared sections. Clicking **Whole map** alone installs nothing.

## Read the build report

**Texture savings** counts the bytes saved by storing identical images once. **Skipped models** and **Missing textures** distinguish absent geometry from missing materials. A project can contain up to 128 sections, each with up to 128 MiB of geometry and images at build time.

A source collision layer comes from the game. If data is missing, Studio can generate a layer from visible geometry and reuse it for the camera. Check platform edges and obstacles before building navigation. Static 4GO meshes omit portions of Unreal terrain and foliage. Separate `mobj` placements may be absent in Virtual Stars.

Studio also looks for layouts in Game Maker, Riders and both Switch games. Several sets of objects may use the same section. Check IDs and assignments before export. Some mechanisms support a direct switch-to-door link. The door may appear as a simple obstacle. Original scripts, vehicles and complex conditions require separate setup.

If a file with the same generated name has been edited, keep a working copy under a different name before importing again. The converter source documents the [project format and read checks](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/editor/world_project.py).

## Why a route may fail after import

Return to `1110` and select sections `010` and `020` in turn. Expand **Walkability · NavMesh** on each. Keep the 45° slope, 0.3 m step, 0.25 m radius, 1.8 m height and upward normals. Click **Build and save NavMesh**. Check the counts separately for each section.

| Section | Triangles | Portals | Connected regions | What to look for in 3D |
| --- | --- | --- | --- | --- |
| 010 | 193 | 28 | 165 | Many disconnected patches without a continuous floor |
| 020 | 56 | 56 | 1 | A ring with an open center |

Open **Walkable surface · NavMesh**. On `020` place the start and end on opposite sides of the track. The center has no floor. On `010` choose two points of the same color first, then points on separate islands. If the route fails, compare [build parameters and collision surfaces](world-navigation.md). Two islands may remain disconnected even after a successful [file check](project-review.md).

In **Source layouts** two bindings are missing in the first section and one in the second. In `020` select the enemy row and assign an SvS enemy. [Review the mechanisms and their targets](world-actors.md) before export.
