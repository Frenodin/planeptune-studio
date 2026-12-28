# Hyperdimension Neptunia: Producing Perfection · PS Vita

A build from the `main` branch includes source 22 for the `PCSE00400` edition. Use it to identify your game, check add-ons and see which files Studio can preview. The published Studio 0.1 Beta.2 still has the 21 sources listed in the [compatibility table](import-support.md).

## Connect your game

1. Open **Settings → General → Paths**. For **Producing Perfection · PS Vita**, select the folder containing both `app` and `addcont`. For a base game on its own, you can select `app/PCSE00400` with its `romdata` folder and `sce_sys/param.sfo` file.
2. Select **Apply**. Open [Import from other games](import-start.md), select **Producing Perfection · PS Vita** and click **Refresh**.
3. Select record `#0` in the full list and check **Edition ID** and `CONTENT_ID` on the right. The tested copy identifies itself as **Hyperdimension Neptunia PP** with `APP_VER` set to `01.00` and `VERSION` set to `01.01`.

Select **Edition** to see SFO metadata. Scroll down in the right pane for the app version, system version, parental control level and additional fields. Numeric attributes are displayed as recorded.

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

Expand **Add-ons** and click **Neptune** to select her costume set. Select **Items** to see Nep Doll and Stage Item Politan. The DLC descriptions confirm these names. The original IFO contents could not be read.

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

## Find concert assets and voices

Select **Producing Perfection · PS Vita** in the source tree. Clear the query and select **All results**. The tree groups files by name, location and DLC description. Groups overlap. For example, English concert voices appear under both Concerts and Audio. Do not add counts across branches.

1. Select **Concerts**. The tested folder has nine entries. Two are song files and five are voice or effects files. The others are the `LiveFile.fnm` table and the **Stage Item Politan** add-on record. This count does not tell you how many songs are in the game.
2. Expand **Audio → English voices**. Six files appear from `romdata/sound/en/`. Select `vo_live.acb` and click **Go to AWB** in the right pane. Check that the selected file is `romdata/sound/en/vo_live.awb`. Use the arrow above the tree or **Alt+Left** to return.
3. Select **Audio → Default voices**. The six entries use the same names under `romdata/sound/`. The folder name alone does not establish the spoken language.

An external pair must share a filename stem, directory and archive. Eight pairs were found, covering `bgm`, `song` and three voice banks per folder. There is no separate AWB beside `se_adv`, `se_common` or `se_live`. This alone does not indicate an incomplete installation. Jumping to a companion selects its record. Playback requires a readable bank and a supported track.

## Compare two scans

On the first scan Studio saves a summary outside the game, under `VitaScans-v1` in the editor settings directory. The folder path identifies the source. Opening the catalogue or clicking **Refresh** compares the current scan with the last one and replaces the previous summary. Switching languages preserves the baseline.

1. After refreshing, select the game root, **Base and DLC** and all categories. Clear the query.
2. Select **Newly available**. This filter includes newly recognized entries such as archives or tables. The details pane lists the new capability. A preview candidate still needs to pass playback or display checks.
3. **Added or changed** also includes new records with an unknown format and resources that lost access. The summary shows how many entries disappeared. Select the edition record to see up to 12 missing names. An unchanged scan should return empty results for both filters.

Studio compares paths, archives, statuses, sizes and selected properties. It can miss changes that leave these values intact. To keep independent JSON reports, developers can use `producing_perfection.py <folder> --check` and `producing_perfection.py <folder> --compare <previous.json>`. Comparison accepts PCSE00400 reports.

## Inspect recognized assets

These actions were tested with purpose-built samples. The contents of the original PCSE00400 archives remain unverified.

- **Archives.** Select the CPK branch. A TOC provides paths, while an ITOC uses numbers such as `id/000017`. Studio supports plain UTF directories and CRILAYLA compression. Sample coverage includes CAT v1 and v3, multi-group FNM and IFO with several IDs. Select **View data** for a CAT to see sections and sizes. Recognized nested resources appear in the main list.
- **Tables.** Search FNM entries for names and paths. Open a compatible IFO from the add-on record. Only validated Tamsoft layouts are accepted. Individual decoded resources are limited to 64 MiB with a cumulative inspection budget of 512 MiB per scan.
- **Images.** Double-click a GXT image. Select other surfaces or mip levels in the texture viewer when available. GXT v3 support covers linear and selected swizzled layouts, BC1–BC3 and selected uncompressed formats. P4 and P8 palettes, 4444, 1555 and two-channel LA and AL are supported. PVRTC, tiled layouts and cube maps remain unsupported. Standard PNG, JPEG, BMP and DDS images are also supported.
- **Meshes.** Click **View in 3D** for a compatible TMD0. Use **View data** to inspect bones and parent relationships. For a named mesh `actor.tmd`, Studio looks for `actor.slot0.gxt` or another supported image extension for slot 0 in the same archive and directory. A single-slot mesh can also match `actor_c` or `actor`. If several candidates match at the same priority, the slot remains neutral. This is a preview convention. The game's own naming rules remain unconfirmed.
- **SvS skeleton.** Check the candidate count and list of missing required joints. The bone record's `svsTarget` field suggests a target name in SvS. Known Tamsoft IDs map to names prefixed with `Character1_`. A matching name does not verify bind poses or skin weights.
- **Animation.** Select a TMO0 or TMO1 and open **Motion tracks**. **On model** requires a unique match for the complete set of joint IDs. Models from the same archive take priority. Ambiguous matches leave the graph available without 3D playback. The test clips use 60 frames per second.
- **Media.** Select **Audio and video** for recognized clips. Finding an AFS2 bank or video header does not guarantee playback.

Transferring characters or costumes from Producing Perfection to SvS remains unavailable. Studio reads the source folder without modifying it.

## What the three other Tamsoft games tell us

A build from the `main` branch can check familiar layouts in readable files. The following PC games were used as controls. You do not need to install them to inspect Producing Perfection.

| Reference game | Sample files | What to look for |
| --- | --- | --- |
| Neptunia U · Action Unleashed | `cos/n00c00.cat`, `chara/n00h00.cat` | Look for BODY, HEAD or HAIR in the CAT directory. When exactly one model and one bank in that directory share a label, material indices refer to slots in the bank. |
| MegaTagmension Blanc + Neptune VS Zombies | `data/enemy3/en33_00.cat`, `data/enemy3/en33_mot.cat` | The body has 45 joints and two UV sets. The first set places the diffuse texture. The weapon is a separate mesh. |
| Neptunia x SENRAN KAGURA · Ninja Wars | `pl000_face00_00.tmd2`, the matching LDS and `pl000_face.tmo2` | The face matched 82 joint IDs in a 101-frame clip. A TMD2 file can begin with `tmd0`. Header fields determine the layout. |

### Checking readable assets in the PS Vita source

1. In a CAT directory, open the row with the matching label. If the label is blank, use the section number and entry number. Labels apply within one directory. Two BODY entries from different archives do not form a pair.
2. Check **Matched textures** on the model. A missing texture reference or multiple matches leave the surface neutral. For a loose model under `tmd`, check the sibling `tex` folder for a bank with the same stem. Open the bank to switch layers and available mip levels. Very large BC7 atlases have a half-size preview.
3. Open a clip. Cameras expose position, target and lens curves. **Graph only** indicates a repeated joint ID or a key beyond the declared timeline. When the transform key count is zero, Studio shows the clip metadata without playback.
4. If only SFO records are readable, that matches the PCSE00400 copy tested here. Similar PC formats cannot establish what is inside `gdoll.cpk`. This check does not enable export to SvS.

## What still needs testing

Studio read the game metadata and six add-on records in the tested copy. None of the 113 entries produced a preview. The following items are planned.

1. Identify unnamed CAT and FNM entries in CPK archives. Compare TOC and ITOC results and reject truncated data.
2. Add an on-demand content check that detects changes even when the file size stays the same.
3. Report discovery, structure validation, preview and transfer to SvS separately.
4. Group duplicate manual pages while keeping all 51 paths accessible. The tested copy has 34 distinct pages.
5. Link voice variants by role and language folder. Check the eight ACB/AWB pairs and standalone ACB files.
6. Keep the DLC title and version from SFO visible when the IFO file is missing or unreadable. Report content availability separately.
7. Test search, gaps, ambiguous matches and repeat scans on sample folders in English and Russian.

Verifying the actual models and animations inside `gdoll.cpk` requires a readable archive from this edition. The PC comparisons do not establish that PS Vita assets can be transferred to SvS.
