# Hyperdimension Neptunia: Producing Perfection · PS Vita

The preview build adds source 22 for the `PCSE00400` edition. Use it to identify your game, check add-ons and see which files Studio can preview. The published Studio 0.1 Beta.2 still has the 21 sources listed in the [compatibility table](import-support.md).

## Connect your game

1. Open **Settings → General → Paths**. For **Producing Perfection · PS Vita**, select the folder containing both `app` and `addcont`. For a base game on its own, you can select `app/PCSE00400` with its `romdata` folder and `sce_sys/param.sfo` file.
2. Select **Apply**. Open [Import from other games](import-start.md), select **Producing Perfection · PS Vita** and click **Refresh**.
3. Select record `#0` in the full list and check `TITLE_ID` and `CONTENT_ID` on the right. The tested copy identifies itself as **Hyperdimension Neptunia PP** with `APP_VER` set to `01.00` and `VERSION` set to `01.01`.

## Find a costume or stage item

Select **DLC** and **All categories**. Type `Politan` to find **Stage Item Politan**. Select the row and compare the end of its `CONTENT_ID` with the add-on folder name. Clear the search and type `Swimsuit` to list all four sets.

| In-game title | Folder in addcont/PCSE00400 | IFO size in the tested copy |
| --- | --- | --- |
| Neptune's Sweet Swimsuit Set | NEPPCOS000000001 | 208 B |
| Noire's Cool Swimsuit Set | NEPPCOS000000003 | 208 B |
| Blanc's Smart Swimsuit Set | NEPPCOS000000005 | 208 B |
| Vert's Buoyant Swimsuit Set | NEPPCOS000000007 | 208 B |
| Nep Doll | NEPPCOS000000020 | 176 B |
| Stage Item Politan | NEPPOBJ000000001 | 176 B |

The list shows the size of the `param.sfo` metadata file. **IFO** in the details panel gives the size of a separate add-on file. **Missing IFO** means it is missing or empty. For an invalid record, check that the add-on ID matches the folder. If DLC is missing from the list, check that `addcont/PCSE00400` and `app/PCSE00400` share the same root.

## Check which files can be opened

Click **Refresh** to rescan the source. There is no need to reset your settings after adding new files. Clear the query, select the entire source in the tree, include the base game and DLC, and select all categories. Open **All results** under the game selector. The result filter works alongside search and category filters.

| Filter | What it shows | Tested copy |
| --- | --- | ---: |
| Metadata | Game and add-on records | 7 |
| Archives and tables | Readable CPK and CAT directories, FNM and IFO tables | 0 |
| Preview candidates | Images, models, motions and potential media clips | 0 |
| Unknown header | File signature differs from the one expected for the extension | 92 |
| Unsupported | Unrecognized layout or compression, or no viewer for that format | 14 |
| Errors and limits | Empty files, read errors, invalid data, size limits or missing IFO | 0 |

The tested copy produced 113 entries, including 107 base game entries and six DLC records. Of the 14 unsupported entries, ten FNM files and one CAT file failed layout checks. Two TXT files and one DAT file have properties only. All six DLC descriptions were readable, but the companion IFO layout was unrecognized.

Select **Unknown header** and type `gdoll`. The details panel shows the path and size of `romdata/cpk/gdoll.cpk`. A possible PFS protection notice appears when both PFS metadata and signature mismatches are present. This does not establish file corruption. Each file is checked separately, so readable assets in the same folder remain available. Search for `sound/en/` to locate English voice banks by path.

## Inspect recognized assets

These actions were tested with purpose-built samples. The contents of the original PCSE00400 archives remain unverified.

- **Archives.** Select the CPK branch. A TOC provides paths, while an ITOC uses numbers such as `id/000017`. Studio supports plain UTF directories and CRILAYLA compression. Select **View data** for a CAT to see sections and sizes. Recognized nested resources appear in the main list.
- **Tables.** Search FNM entries for names and paths. Open a compatible IFO from the add-on record. Only validated Tamsoft layouts are accepted. Individual decoded resources are limited to 64 MiB with a cumulative inspection budget of 512 MiB per scan.
- **Images.** Double-click a GXT image. Select other surfaces or mip levels in the texture viewer when available. GXT v3 support covers linear and selected swizzled layouts, BC1–BC3 and selected uncompressed formats. Palettes, PVRTC, tiled layouts and cube maps remain unsupported. Standard PNG, JPEG, BMP and DDS images are also supported.
- **Meshes.** Click **View in 3D** for a compatible TMD0. Use **View data** to inspect bones and parent relationships. The preview uses a neutral material. Automatic character texture binding is unavailable.
- **Animation.** Select a TMO0 or TMO1 and open **Motion tracks**. **On model** requires a unique match for the complete set of joint IDs. Models from the same archive take priority. Ambiguous matches leave the graph available without 3D playback. The test clips use 60 frames per second.
- **Media.** Select **Audio and video** for recognized clips. Finding an AFS2 bank or video header does not guarantee playback.

Transferring characters or costumes from Producing Perfection to SvS remains unavailable. Studio reads the source folder without modifying it.
