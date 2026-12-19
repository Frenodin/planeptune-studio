# Custom areas, interiors and lighting

Build a boathouse on map `103001`. The player enters from the shore, walks through a gap in a partition and returns to the entrance. The room shares a project with its host map. For separate geometry, navigation and object events, use the [section editor](world-sections.md).

## Set the dimensions and two positions

Open **Map objects → Find map → 103001**. Switch to **Detailed scene** and click **Areas**. Choose **+ New area** under **Custom areas**.

| Field | Example | What to check |
| --- | --- | --- |
| Name | Boathouse | A non-empty name of up to 64 characters. |
| Columns, rows | `7` and `5` | From 3 to 32 on each side. Click **Resize** to update the grid. Shrinking it crops surplus cells. |
| Cell size and height, m | `3` and `4` | Cells measure 2–8 m per side. Walls are 3–15 m tall. This plan covers 21 × 15 m. |
| Map entrance · X, Y, Z | `−45 · 6 · −49` | A pad on the original floor. To choose another position, click **Pick** and then click the floor. |
| New area center · X, Y, Z | `−45 · 66 · −49` | The centre of the room floor. In this example it is 60 m above the entrance. Check for clear space there. |

Enable **Indoor area with ceiling**. Clearing it creates an open platform with low perimeter walls. Preview hides the ceiling even for an indoor room.

## Draw the plan

Click grid cells with the selected brush. Clear unwanted parts of the starter layout using **Floor**. Paint **Wall** down column four, leaving a gap in row three. **S · Spawn** and **E · Exit** move their respective points.

```text
...#...
.S.#...
.......
...#.E.
...#...
```

Dots indicate floor and number signs indicate walls. S sits in column two, row two. E sits in column six, row four. Use this diagram as a reference while painting. You do not need to type the rows into the form.

1. Click **Preview**. Check the partition and the opening in the middle. The green pad marks the spawn and the orange pad marks the exit.
2. Click **Entrance**. Look for a blue pad on the map. Make sure it sits clear of [triggers and barriers](world-triggers.md). Esc cancels a pending floor pick.
3. Click **Save**, reopen the map and choose **Boathouse** from the list. An unsaved preview disappears when the panel closes.
4. To roll back, select the area and click **Delete**, or undo the last action with **Ctrl+Z**. A [map export](world-map.md) includes all its rooms.

With the mod applied, approaching the pad during free movement transfers the player to S. The E pad returns the player to the original entrance. Walk off the pad before entering again. Travel pauses during battles, events and game pauses.

## If the plan fails validation

- Include exactly one S and one E. A walkable path must connect them across shared cell edges. Diagonal contact alone does not count.
- Put the entrance outside the area with a 2 m margin. Separate different entrances by at least 2 m along at least one axis.
- Each map supports up to 32 areas. Allow at least 1 m of clearance between room volumes and inspect the site in the original scene. Area overlap checks do not test every game wall.
- After changing the row or column count, click **Resize** again and check S and E. Save the current entry before switching areas.

## Set evening lighting

Click **Environment** on the editing toolbar. The layer of the same name controls model visibility. Lighting affects the whole map, so compare both the shore and the room with [camera bookmarks](world-camera.md).

Choose **Day**, **Sunset** or **Moonlight**, or reload values **From project**. Try these values for a soft evening light.

| Setting | Value | Accepted range |
| --- | --- | --- |
| Sky, ambient, sun color | `#A7C6DA`, `#788499`, `#FFD5A1` | `#RRGGBB` colours |
| Intensity | 0.9 | 0–8 |
| Azimuth, elevation | 115° and 22° | 0–360° and 0–90° |
| Fog color and density | `#CCD7E0` and `0.012` | 0–1, zero disables fog |

**Preview** applies your settings until the panel closes. Fog preview requires DirectX 11. **Save** records the lighting in the project. **Reset** clears the custom lighting settings and restores the game's lighting.
