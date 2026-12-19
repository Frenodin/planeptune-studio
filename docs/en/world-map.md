# Map objects and scene layers

Find a chest by the lake and check which loot record it uses. This walkthrough explains why several objects can share a number and which edits go into your exported mod.

## Choose a map

Open **Map objects → Find map** in the editor. Enter `103001` or `Geo Lakeside`. Select **Geo Frontier Hill · Lakeside Outskirts** and click **Open map**. You can also use the arrow keys and Enter or double-click the result. Esc closes the search.

Search matches both languages and the map ID, in any word order. It treats Russian е and ё as equivalent. Write down the number when names repeat. For example, `107001` and `109001` both show downtown Planeptune and share the same geometry, but their game records can differ.

| Goal | Where to work |
| --- | --- |
| Check spawns, variants and coordinates | Quick overview shows a guide surface and an object tree. |
| Move a model or edit loot, routes or lighting | Click **Detailed scene**. The button changes to **Quick overview**. Give the geometry and models time to load. |
| Add an enemy clone to a battle | Open an [encounter](world-encounter.md). Its positions are saved with the roster. |
| Create a separate section with its own navigation mesh | Start with a [custom map](world-sections.md). For rooms inside a game map, see [Custom areas](world-areas.md). |

## Find one chest in both views

1. In quick overview, enter `2`. Expand **Locators** and find **Treasure #2**. Use **Find** or Enter to cycle through matches. Check the type and coordinates. A door or an enemy may have the same number.
2. Switch to the detailed scene. Select **Chests and items** in **Layers**. Enter `2502` in the instance search. Check the layer filter and visibility box if you cannot see the result.
3. Select the row and press **F** or double-click it. In **Properties**, look for `DbTreasure #2502` and item `#100001 × 1`. The chest is near `X −257.54 · Y 6 · Z −29.92`.
4. Click the item link and check for ID `100001` on the card. If you follow a link to another card, use **← Back**, **Esc** or **Alt+←** to restore the previous search and scroll position. On the first card the same command returns you to the map. To make your first edit, continue to [Chest contents](world-loot.md).

On the item card, **Show the source table in Explorer** selects the container holding the original table. If the item has a 3D model, look up its path separately in the list of resources.

The chest has three distinct numbers. **Copy ID** on the locator gives you `2`. Record `2502` holds the contents and `100001` identifies the item. Detailed search indexes these related numbers as well as names, types, components and mesh IDs. After editing, search by the original data or locator.

In the instance list, press Enter to focus a row. Right-clicking selects the row first, then shows applicable actions for focus, copying the ID, adding, duplicating and deleting. Check the selection before editing. A chest and an environment mesh may offer different actions.

## Read the layers

Selecting a layer filters the instance list. Its checkbox controls visibility in 3D. **All instances** clears the list filter. **Isolate** shows just the selected layer in 3D. **All** enables the layers. To study a single model, use [**Inspect alone**](world-camera.md).

| Layer | What to look for |
| --- | --- |
| Environment, Scene hierarchy, IL2CPP scripts | Visible geometry, the Unity hierarchy and serialized component values. The scene contains no script source code. |
| Collisions, Triggers | What blocks a path and where an action fires. Shift-click a visible volume when it overlaps a model. |
| Spawn points, Enemies and variants | The field group and the members of each formation. The variant and slot identify the individual instance. |
| Encounters, Project changes | Battles from the game and the open encounter project. Use **Placement** on a clone to adjust its position in that project. |
| NPC, Pedestrians | Residents and movement locators use different [editing tools](world-routes.md). |
| Events, Transitions, Chests and items | Scenes, activation volumes, travel to other maps and loot. Quest and item links appear when a matching record exists. |

Maps can also have layers for doors, switches, rails, ladders, destructible objects, safe areas, blocks, barricades, cameras, orders and photo points. Nodes, scripts, collisions and triggers start hidden. The editor shows static placements along rails. A prefab marked as inferred was chosen from the locator type.

In quick overview, **Formation variant** switches between possible groups at one point. Selecting a search result from another variant displays that formation. **Character card** is available for entries linked to catalog records. In the detailed view, [**Object Lua script**](script-graph.md) shows the key for a supported point. In 0.1 Beta.1 the draft may fail to open when you leave this window. [Use the project files to test the binding](script-graph.md#s2).

## Check the owner

Watch for **Owner** in the transform form when you select a volume or a component. Moving the owner shifts the entire object. Use [the volume editor](world-triggers.md) to resize the activation area independently.

Expand **Unity components** and choose a component. The original fields are read-only. Studio flags partial previews of large records. Click an active reference to focus its object. An editable `Transform` links to position, rotation and scale. A supported `MeshCollider` offers **Edit passage**.

**Scene hierarchy** shows the parent and children of a native scene node. Use **Parent ID → Go to** to check the proposed parent, then select the child again. Enter the ID and click **Set parent**. The parent must exist outside an LOD group. Roots and LOD nodes are read-only in this panel. The editor rejects changes that would create a cycle. **Reset parent** restores the original connection.

In 0.1 Beta, the separate Developer Room is unavailable from the interface. Use the [area editor](world-areas.md) for a room on a stock map or the [map builder](world-sections.md) for a standalone interior.

## Save and package the map

- The map draft lives in `Maps/103001.svsmap.json` under the projects folder. Each map number has its own file. Releasing the mouse often saves a 3D edit immediately. Use the save buttons in individual forms.
- Reopen the map to check your work. If the editor reports a read-only project or a change in another window, keep a copy of the original project file, close the extra window and reopen the map. Check the map number, build and source.
- Finish editing any open form and select **Export .svsmod → Open folder**. Studio checks the map against the game assets and packages all edits on that map. Multiple changes to one key can count as one edit. Groups, bookmarks and brush exclusions alone do not enable export.
- You will find two packages. On map `103001` they contain the map data `local.svs.studio.map.103001` and the shared module `local.svs.studio.transforms`. Import both under **Mods**. To verify the project offline, check the map number, edit count and folder contents.
- To remove an exported change from your profile, disable the map package and apply the profile. Keep the shared module if other maps depend on it. In the project, undo the action or restore the original value in the relevant panel. Rebuild the package if you are keeping other edits.

## Recreate the scene on the home page

1. In a separate project copy, open map #103001, **Geo Frontier Hill · Lakeside Outskirts**. In detailed mode, enable the **Enemies and variants** layer. Search the instance list for `Dogoo`.
2. Find **Dogoo #110 · Slot 1 · Formation variant 3** near `−52.23 · 6 · −42.07`. If several rows match, compare their coordinates. Select the instance and press **F** to frame it. Click **Edit** to open the [transform controls](world-transform.md).
3. Keep the coordinates. Enter `35` for yaw and `0.82` for overall scale. Click **Save**. Dogoo turns and shrinks by 18% along each axis. Other instances of #110 keep their original size.
4. Use **Undo** and then **Redo**. If the cursor is still in a number field, return focus to the scene first. After redoing the edit, check that Dogoo is facing the new direction again.
5. Click **Export .svsmod**. Starting from a clean map, Studio reports one edit and writes two packages. If you see more edits, review the other changes saved for this map. You can compare the values in `Maps/103001.svsmap.json` in a text editor without saving it.

In the test project, the `locator/8/0/set/3/0` entry has `angle` set to `35` and `scale` to `0.82`. Zeroes in `x`, `y` and `z` mean the object has no offset. Its world position is recorded separately in `px`, `py` and `pz`.
