# Walkability and NavMesh

Check whether a doorway connects two rooms and what happens when you block it. A NavMesh represents floor surfaces an actor can move between. You can inspect models, collision geometry and a calculated route separately.

## Build a section mesh

Open the [two-room map `913207`](world-sections.md) and select section `001`. Undo trial terrain strokes and remove any blocking objects first. Expand **Walkability · NavMesh** in the section picker. This panel appears when world collision data is available.

| Setting | Example | Effect |
| --- | --- | --- |
| Slope | 45° | Maximum walkable incline, 0 to 85°. |
| Step | 0.3 m | Height difference allowed when connecting adjacent surfaces, 0 to 5 m. |
| Radius | 0.25 m | Actor radius used to assess passages, 0 to 5 m. |
| Height | 1.8 m | Required headroom, 0.1 to 20 m. |
| Normals | Up | **Down** and **Both sides** can help with reversed surfaces. Check that you have not included the ceiling in the route. |

Click **Build and save NavMesh**. On the original 24 × 16 m layout with a 2 m doorway and 4 m ceiling, this calculation yields 740 triangles, 1,056 portals and one connected region. A portal in these statistics connects parts of the mesh. For travel between maps, see [SvS portals](world-play.md).

If you get zero walkable faces, inspect collision geometry, normals, slope and height. Rebuild a stale or damaged mesh. The headroom calculation accepts up to two million source triangles and up to 500,000 triangles after slope filtering.

## Check the doorway before adding a door

1. Select **Walkable surface · NavMesh → View section in 3D**. The **Walkability and route** panel has its own XYZ fields. Right-clicking the mesh fills them.
2. Enter `−6 · 0 · 0` and click **Start**. Enter `6 · 0 · 0` and click **Goal**. Click **Check**. A yellow chain of faces should connect the green start to the blue goal.
3. Set the doorway centre to `0.5 · 0 · 0`, radius `2`, band `1` and cost `0`. Click **Paint area**. This closes 22 faces in the original example. The goal turns red and the route disappears.
4. Click **Undo area**. With the same coordinates, choose cost `4` and paint the area again. Orange faces cost more to traverse. The route still uses the doorway because it is the only opening.
5. Click **Undo area** and **Check** again. Clear all trial closures before the [switch exercise](world-actors.md). Otherwise the mesh can stay blocked even after the physical obstacle is disabled.

## Understand area edits

A radius of 0.01–500 m selects triangle centres in the XZ plane. The band of 0.01–100 m specifies the tolerance above and below Y. A tiny spot can miss every centre. Enlarge the radius or aim near the centre of a face.

Cost `0` closes faces. Cost `1` restores ordinary travel cost. Values above 1 and up to 100 increase it. The last area painted wins where areas overlap. **Undo area** removes the latest cost stroke. Each section supports up to 256 such areas. A separate object with **Blocks movement** may still obstruct travel at cost 1.

## Read the report

The `.001.svsnav` file sits beside your map. Running the check updates `.001.nav-report.json` with endpoints, visited faces, route coordinates and area data. The navigation panel shows the file path.

| Message | What to check |
| --- | --- |
| Set both endpoints | Click the corresponding button for each position. Typing coordinates alone does not set an endpoint. |
| Endpoint off surface | After reshaping terrain, pick the position again on the current mesh. |
| Start or goal blocked | Move the endpoint off a closed face and check active obstacles. |
| Unreachable goal | Check the opening, connected regions, actor height and any zero-cost areas separating the rooms. |

Rebuilding carries over readable areas and endpoints for the same section. Check them again after changing the surface. Moving actors use navigation data in the [export](world-export.md). Save the mesh beforehand to keep your chosen parameters and route costs.
