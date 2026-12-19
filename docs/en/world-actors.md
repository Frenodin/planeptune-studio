# Section objects and events

Build a simple mechanism on the [two-room map](world-sections.md). A switch will remove the doorway obstacle and unlock a chest. First verify [walkability](world-navigation.md) without the obstacle and clear any trial closures on the NavMesh.

## Place four objects

Open section `001` on the **Map objects** layer. For each row below, select **Type and contents**, fill in the coordinates and click **Add**. Keep yaw at zero. Check scale and the obstacle checkbox before adding each new object. The form can retain values from the previous one.

| Type | X · Y · Z | Scale | Settings |
| --- | --- | --- | --- |
| Switch | `−4 · 0 · 0` | 1 | Leave movement clear. |
| Breakable | `0.5 · 0 · 0` | 2 | Enable **Blocks movement**. This object will close the doorway. |
| Chest | `6 · 0 · 0` | 1 | Select SvS item `100001` and count `2`. Clear the obstacle checkbox. |
| Event area | `−7 · 0 · 0` | 1 | Scale gives a 1 m radius and a height of 2 m above the base. |

Hover over a row in **Section objects** for the full instance ID. Use the first six characters to distinguish similar targets in event menus. A `▣` before the name marks an obstacle and `◆` marks an event. Obstacle diameter and height both equal scale. For an event area, scale determines the radius. Right-click an object to select it. Use **Focus** or double-click its row for a closer look. Right-click open ground to set coordinates. **Update** overwrites the selected instance and **Add** creates another one.

**Copy** creates a new ID with a 1 m offset along X. Check its conditions and target references. A copied portal loses its map link. **Delete** removes an entry if other events no longer reference it. Changes save immediately. **Undo** in the object panel restores the previous layout in the current session. Right-click a row to access focus, copy, event, delete and undo.

## Connect the switch to the barrier

Select a row and click **Event**. Finish each dialog with **Save event**.

1. On the breakable, set **Required prior activation → Switch**. This keeps direct interaction with the obstacle from opening the path before the switch is used.
2. On the chest, enable **Initially disabled** and select the same switch as the prerequisite. **Once** is already enabled for chests.
3. On the switch, select **Interact** and **Once**. Add the three commands in the table in order, clicking **Add** for each.
4. On the event area, select **Enter area** and **Once**. Add **Show text** with the message “Approach the switch.”

| Order | Switch command | Target |
| --- | --- | --- |
| 1 | Disable object | Breakable in the doorway |
| 2 | Enable object | Chest in the right room |
| 3 | Show text | “The passage is open.” |

Use ↑ and ↓ to reorder commands. **Delete** inside the event dialog removes the selected command. A prerequisite requires another object to have fired. Enabling a target only makes it available. Making this switch depend on the chest would create a prohibited cycle.

An event accepts up to 32 commands. Messages take 1–500 characters. **Call SvS scene** offers available scene IDs from linked quests. Choose the scene number from the list. Ordinary objects support **Interact**. An area also supports **Enter area** and **Leave area**.

## Test without walking

- Click **Reset test**. Select the chest and click **Activate**. Expect no activation.
- Select the switch, click **Activate** and look in the log for the message, the disabled barrier and the enabled chest.
- Activating the chest should now add `+2 × #100001`. It cannot grant the same reward twice in this simulation.
- To test the area, enter `−9 · 0 · 0` and click **Move to XYZ**. Repeat at `−7 · 0 · 0`. The hint appears in the log. Reverse the step to test a leave event.
- Editing the layout resets the simulation state. To test range and movement, continue to [Play Mode](world-play.md).

### Play a scene on entry

As a separate test, open the event area, choose **Call SvS scene** and enter `10020`. Use an available catalog scene ID here. The quest ID `1020` will fail the check. Click **Add → Save event → Reset test**. Cross the boundary again with **Move to XYZ**. Expect [scene playback](story-player.md) to start. Close it and check the log. The quick test shows the last eight entries. Delete the scene command from the area and save the event if the finished mod should omit that scene.

## Other types and placement methods

**NPC** draws from heroes, **Enemy** from enemies and **Chest** from items. Enter an exact ID or part of a name and confirm the selected row. Object scale accepts 0.01–100. The section form accepts item counts from 1 to 9,999. Export checks the reward against the base item table. Check the item card for the inventory limit.

**Safe area** creates an editor marker. Give it an event for an action and review the [package limits](world-export.md). **SvS portal** needs a separate link. For plants, rocks and water, see [Section appearance](world-sections.md).

Use **Drag onto map** for the selected record or open **3D resources…**. Dropping a hero creates an NPC, an enemy creates an enemy, an item creates a chest and other supported prefabs become SvS models. Dragging an existing object row creates a copy. Plantings and water cannot be dragged this way. To move the original, edit its coordinates and click **Update**.

A section supports up to 4,096 entries. The reader accepts `.svsobjects.json` files up to 4 MiB. The preview loads up to 64 distinct models. If you see a symbol in place of a model, check for a limit warning or missing file.

## Static decorations and Blender

Choose **Library object → Import from map…**. Open a `.svsworld`, filter objects by name, check the section and click **Add to library** or double-click a row. Check the chosen model and click **Add** to place it. Search the local library by name or checksum prefix.

**From Blender…** adds a static model from a trusted `.blend`, `.glb`, `.gltf` or `.fbx` file. **To Blender…** writes the selected library model to a new file. The separate **Convert model file…** command in the Blender menu converts a file without placing it. Keep the `Objects` folder with your working map.

## If the section came from another game

[Imported maps](import-maps.md) with source logic provide **Source layouts**. The first layout is used on initial opening. **Apply** replaces the current object list after confirmation. Use **Undo** before closing the window to return to the previous layout.

A chest in a source layout may list additional items and `C` and `DC` amounts. Check them with **Activate**. The form edits the primary item and count. Updating a chest without changing its type preserves additional rewards. Switching to another type drops those data.

In **Mechanisms · source and SvS**, filter by type, name, ID or command. Compare **Source command**, **Mapping in the SvS project** and **Locator and conditions**. If several targets are available, choose one and click **Locate**. Source-only entries have no active target. Check the first roster for groups. Assign SvS hero, enemy or item records wherever IDs are missing. If the behaviour has no SvS commands, recreate the required sequence manually in **Event**.
