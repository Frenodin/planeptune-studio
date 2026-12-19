# Asset browser and search

The import window lists files from one game. Use **Search games** in the editor to search across editions. The two windows treat some queries differently, especially numbers.

## Find a file in one game

**Sources** on the left sets the scope. Selecting the game clears the archive restriction. Expand it to choose **Base game**, **DLC** or a single package. If two packages share a filename, the tree shows their paths. Drag the dividers to resize the panes.

The game, **Base and DLC / Base game / DLC** scope, category and text filters work together. Scope may be disabled in media mode and for sources without separate DLC classification.

| Search text | Result in Re;Birth2 |
|---|---|
| `model/chara/051/` | Files in Uni’s base form folder, including models and motions |
| `/051/` | Paths containing the component 051 |
| `051` or `#51` | Entry 51 in every matching archive |
| `GAME200001.pac` | Rows from this archive within the current scope |
| `351710/data/GAME200001.pac#3844` | One specific rifle model |
| `Heavy Revolver` | Matching outfit labels where links exist. To find the item itself by name, open [item cards](import-items.md) |

Text is matched as one case-insensitive substring. Backslashes are converted to `/`. The filter checks paths, archive names, purpose, category and linked model labels. A full ID must match in full. A number means an exact entry number, with leading zeros discarded.

1. Type your query. Press `Enter` in the search box to apply the filter immediately and move to the list.
2. Check the visible and total record counts at the bottom. Select a row and verify the archive and full path on the right.
3. Click **Copy ID** to save the address for another search. When writing instructions for someone else, include the path too. Entry numbers can vary between builds.
4. Press `Enter` in the list or double-click the row. Depending on the file, Studio opens the data viewer, a map section, playback, skeleton lookup, a 3D model or an image. If you only see file properties, try [Related files](import-links.md).

Use **×** or `Esc` in a non-empty search field to clear the query. If the results are still empty, check the tree branch and category.

## Categories and columns

A category can describe the subject of an asset or its file type. For example, `model/weapon/101/texture/001/tex_c.tid` appears under both **Weapons** and **Textures**. The row shows its primary category. **Equipment** includes clothing, accessories and HDD parts. Weapons have their own category.

The list depends on the index. It can include characters, enemies, items, skills and EXE, quests, locations, effects, 3D models, animations, audio, video, scripts and tables. Try **All categories** and **Other** for unfamiliar names. Studio often infers categories from paths. Finding a file under Quests says little about whether its conditions can be transferred.

Click the **Category** header to cycle through ascending, descending and original order. The numbers next to the path depend on the source.

| Columns | Interpretation |
|---|---|
| Size and Stored | Unpacked and stored sizes for archives |
| Bundle size and Dependencies | Size of the Unity bundle and its dependencies. Several assets can share one bundle |
| Offset | Position within the container. Some PCK offsets refer to decompressed data |
| Blocks | Storage information for an SvS Switch entry |

## Return to a previous view

Use the arrow next to **Sources** or `Alt+←` to step back through up to 64 changes. **← Back** in the top bar closes the importer. During the session, Studio remembers queries, sort order and selection by game, media mode, archive and category. Returning to a category can restore its earlier filter.

**Refresh** reads the selected catalogue again. **Cancel** stops indexing. Changing games also cancels the previous read. Use the separate search window to force a rebuild of a saved index.

## Compare several editions

1. In **Game editor**, click the globe for **Search games** or press the default `Ctrl+Shift+F`.
2. Leave **All games** selected or pick a source. Enter `model/chara/051/002.ism2` and click **Search**. If needed, enable **Rebuild index** first.
3. Compare results by title, archive and ID. A number means a catalogue record ID for SvS on PC and an entry number for other games. Results are limited to the first 200 matches per edition.
4. Click **Open**. A donor hit opens the importer with the full ID. An SvS hit opens the editor record. **Stop** interrupts the search.

The same path can identify different characters in different games. For instance, `model/chara/031/002.ism2` belongs to Vert in [VII](import-vii.md) and Mega Drive in [Sega Hard Girls](import-shg.md).
