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

Clear the search, switch to **Base game** and type `gdoll`. Studio finds `romdata/cpk/gdoll.cpk` in the tested copy. Its header is unreadable, so Studio shows the path and file size only. Search for `sound/en/` to locate the English voice files by path.

The tested folder produced 113 records, including 107 base game entries and six DLC entries. Studio read seven metadata files. Of the 106 entries with file properties only, 92 had unrecognized headers and 14 were listed without decoding. No image or media preview was available in this copy.

For readable data, Studio can list named CPK entries, preview standard PNG, JPEG, BMP and DDS images, and identify media files and AFS2 tracks. Recognizing a header does not guarantee playback. CPK indexing, PNG decoding and track detection were tested with separate synthetic samples. Transferring characters, models or costumes from this edition to SvS is currently unavailable. Studio reads the source folder without modifying it.
