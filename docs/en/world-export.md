# Package one section or a set of maps

Save your working map, then build one `.svsmod` from the sections you want to ship. Both single maps and sets use the mod ID `local.svs.studio.world`. To have two maps available at once, include them in the same build.

## Check both entry points

A [portal](world-play.md) brings the player to the spot you chose. Direct entry with **F7** uses its own spawn point. The build looks for an upward-facing collision triangle whose centre is closest to the origin. The Play Mode start and placed obstacles do not affect that calculation.

On [tutorial map](world-sections.md) `913207`, direct entry lands near `0.33 · 0 · 0.33` in the doorway. For the [blocked passage](world-actors.md) exercise, enter from the lakeside using **F6**. Before release, back up the original layout and clear the centre. For example, turn off **Blocks movement**, move the breakable object to a wall and keep the switch reward. Check the route from both the centre and the portal again.

## Export a single section

1. Leave the 3D view and select `001` in the section list. Layers control the preview. Export reads the saved data for the entire selected section.
2. Click **Export section as .svsmod**. Wait for the report. It lists visible triangles, F6 links, NPCs, enemies, events, skipped objects and the package path.
3. With the full tutorial setup of Nepgear, a portal, a trigger, a switch, a barrier and a chest, expect **1 link, 1 NPC, 0 enemies and 4 events**. If the NPC is skipped, choose an SvS record in its properties, click **Update** and export again.
4. Find the `.svsmod` at the reported path under `Worlds`. Studio creates a subfolder based on build contents and verifies the package. To install, import it on the **Mods** tab, enable it and apply the profile.

### What the build includes

| Data | Result |
| --- | --- |
| Geometry, terrain, textures, collision and static models placed from the library | `section.svw`. Keep the `Objects` folder available when building with library models. |
| Working two-way links | `routes.svr`. If an SvS point has moved, bind it again. |
| NPCs and enemies with valid IDs | `actors.json`. Moving actors also require `nav.bin` with navigation, weights and blockers. If there is no saved mesh, the exporter tries to build one. |
| Switches, triggers, chests, dependencies, commands and blockers | `events.json`. One object with several commands counts as one event. Some objects appear in game as simple shapes. |
| Nature, water, sky, a standalone SvS model or a safe zone in the preview | Their appearance and special behaviour do not carry over automatically. An event attached to the same entry may still compile. Zero skipped objects does not guarantee a visual match. |

The archive includes `StudioWorld.dll`. For later edits, keep the `.svsworld`, adjacent terrain, object and navigation files, and your library separately.

## Assemble a set

1. Under **Multiple maps in one mod**, click **+ Section**. Close only the section picker. The list persists as long as the import window stays open.
2. Open a second map, such as an open field with a different ID. Click **+ Section** again. For an [imported map](import-maps.md), you can select different sections in the same file. Adding the same file and section again selects its existing row.
3. Use **↑** and **↓** to set the order. **Remove** takes an entry out of the set. Each SvS entrance, such as `103001 / 2`, can belong to just one portal across the set.
4. Click **Save…**. A `.svsworldset.json` stores full paths and section numbers. Recreate the list if you move the sources. Use **Open…** to resume where you left off. The file accepts 1–32 references and up to 1 MiB.
5. Click **Export set as .svsmod**. The button becomes available with two sections. In the archive, `worlds.txt` holds the section count. Folders `w00`, `w01` and onwards follow the list order.

## Limits and errors

- Allow up to 16,384 geometry batches, 4 million triangles including collision and 512 distinct textures per section. The finished geometry with textures can occupy up to 224 MiB, navigation up to 64 MiB and events up to 8 MiB. All section files combined must fit within 480 MiB before compression. If over budget, simplify the mesh, reduce copies and reuse identical textures.
- For `no walkable surface`, check that you have visible textured geometry, collision and an upward-facing surface to spawn on. Inspect the ground layer. Changing normals in [NavMesh](world-navigation.md) does not flip the underlying collision geometry.
- For `world changed`, finish edits in other windows, check the files and rebuild. If navigation fails after terrain edits, build and save a fresh mesh.

## Controls after installation

Commands are available during free movement in a dungeon. Close menus and wait for any cutscene or battle to finish.

| Keys | Action |
| --- | --- |
| F6 | Travel at the nearest active marker less than 2 m away. Cyan marks the SvS side, purple the section side. |
| F7 | Enter directly or return to the position you left. |
| Shift + F7, Ctrl + Shift + F7 | Cycle forwards or backwards through a set. |
| E | Use an available object or talk to an NPC. In game, an enemy can initiate combat as you approach. |

Section state lives beside the game save in a file ending in `.svsworldstate`. Keep both files together. A changed build can invalidate that state and leave the party on the base map. Before replacing a mod, leave the section, save to a separate slot and keep the previous package. To remove the mod, disable it and reapply the profile.
