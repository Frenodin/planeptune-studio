# Superdimension Neptune VS Sega Hard Girls · PC

A single model path in Sega Hard Girls can appear in two base archives. Use the full ID to return to the exact copy you inspected. Choose Mega Drive for a first comparison.

## Connect the game

In [settings](import-start.md), choose the folder with `Steam_appid.txt` containing `571530` and `data/GAME200000.pac`. Add-ons can live under `DLC_EN`, `DLC_JP` and `DLC_CN`. If a table appears more than once, check both the base archive and the language directory for the add-on.

## Compare two addresses for Mega Drive

1. Choose **Base game → All categories**. If you are searching a single archive, select the whole game in the **Sources** tree. Enter `model/chara/031/002.ism2`. The tested copy has two rows. Click **View in 3D** on each one and compare the archives with the table below.
2. Choose **Select character… → #7 · Mega Drive → Base**, then **Model · 3D**. The set includes Mega Drive Coat `#1925` and VSS Book Cover `#1183`. The tested copy offers this profile one outfit, 12 weapons and an empty accessory list.
3. Under [Weapon](import-sets.md), choose VSS Book Cover +1 `#1185`. The cover looks the same. Both items use `model/weapon/061/r_weapon.ism2` and color `001`.
4. Choose **Motion → 101 → ▶ Preview**. Mega Drive has one form. Both rows below refer to the same list of 46 clips.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `571530/data/GAME200000.pac#1315` | 46 | `101` · 30 · 30 |
| Base | `571530/data/GAME200001.pac#3277` | 46 | `101` · 30 · 30 |

To compare the [source motions](import-motion.md), enter `model/chara/031/motion/101.cl3`. Open **Motion tracks** for entry `#1340` in `GAME200000.pac` and `#3302` in `GAME200001.pac`. Both entries have 81 tracks and 405 channels and run for one second at 30 fps. Studio uses the motion from `GAME200000.pac` for the character profile.

## Choose a table language

1. Search the [browser](import-browser.md) for `database/stgallery.gbin`. The same path appears in three base archives. Select `571530/data/SYSTEM00000.pac#58` and click **View data**.
2. Search for `#5` inside the [gallery table](import-gallery.md). The table has 45 rows. In the English version, this entry reads `History Destroyed`.
3. For comparison, open `571530/data/SYSTEM_JP00000.pac#58` or `571530/data/SYSTEM_CN00000.pac#59`. Look up `#5` inside the table again. The file itself has a different number in the Chinese archive.

## Inspect a CPK and play an embedded track

This example requires the English `NEPVSSEGAHADLC01` package. In **DLC**, several language folders can have identical filenames. Choose the archive under `DLC_EN`.

1. Paste `571530/DLC_EN/NEPVSSEGAHADLC01/NEPVSSEGAHADLC0100000.pac#0`. Click **View data** for `dl01.cpk`. Its directory has 186 entries.
2. Find `#131073` in the directory. Return to the browser and enter the path from that row, `dl01.cpk/database/stavtdec01.gbin`. Click **View data**. The nested table has one row.
3. In the same archive, find `dl01.cpk/voice/event/90020001.at9` and click **Preview**. If playback fails, check [audio settings](import-media.md). To find the recording through **Audio and video**, use the full package ID from step 1 with `#131082` in place of `#0`.

## Base game map, texture and sound

- Find `model/dungeon/map/0300/001/col_camera.ism2`. Select `#5643` in `GAME200000.pac` and click **Preview cell**. Close the window and repeat with `#7604` in `GAME200001.pac`. Both should show section `001`, with a rocky platform and three blocks on the right. The two files are byte-for-byte identical. To identify which copy you opened, keep the archive name with the record number.
- In **Base game**, select `model/dungeon/map/0300/001/col_ground.ism2` for a [map](import-maps.md). Click **Whole map** to collect 52 objects across five sections from `001` through `005`.
- For a standalone texture, find `571530/data/GAME200001.pac#191` and click **Image**. The file `game2/chara/002/texture/001/eyelid_00.tid` is 1,024 × 1,024.
- In **Audio and video**, find `571530/data/SND/JP_EVENT.xwb#2959`. The recording lasts 2.99 seconds.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 14 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#2` Neptune, `#3` Plutia, `#4` Nepgear, `#5` Uzume |
| Base | `#1` IF, `#6` Segami, `#7` Mega Drive, `#8` Sega Saturn, `#9` Game Gear, `#10` Dreamcast |

## Check an effect in the right language version

In 0.1 Beta.2 you can follow an individual event to its model. Choose **Base game → All categories** and search for `battle/parts/careamax/main.cl3`. The English version uses entry 66. Both `GAME_JP00000.pac` and `GAME_CN00000.pac` use entry 65.

1. For the English version paste `571530/data/GAME00000.pac#66` and click **View data**. Choose **CWD effect**, select `AreaMax.CWD` and click **Open data**. It contains eight objects and 60 keys.
2. Select **Effect key**, enter `#14` and click **Open 3D**. The command at frame 0 uses `ZNP_ba_purotesu.mgp2` from this archive. The model has 42 triangles. Close the preview and click **Vertices and materials** to inspect the point coordinates and linked image.
3. For the Guard Break lettering, click **View data** for `571530/data/GAME00000.pac#69`. Choose **TI atlas → #9 → Open data**, then **Sprite → #0 → Open image**. The region measures 256 × 64 in this version. The identically named region in [Re;Birth3](import-rebirth3.md) has a different resolution.

## Compare the add-on project with the files on disk

Under **DLC**, find `571530/DLC_EN/NEPVSSEGAHADLC01/DL0100000.pac#6`. This is the `dl01.cpkproj` project. Click **View data** and select type `CPK_FILE`.

1. Enter `#1`. The `database/stAvtDec01.gbin` row shows `present = true`. The arrow leads to entry 0 in this PAC.
2. Change the query to `#0`. The project lists `ARCHIVE/thum/028.tid`, which is absent from the selected archive. Its row shows `present = false` and has no arrow. Of the 186 files listed by the project, 95 are present in this PAC. Studio checks the Japanese and Chinese archives separately.

The base game also has empty entries without a file extension. Paste `571530/data/GAME200000.pac#7139` or `571530/data/GAME200002.pac#510` and click **View data**. Both entries under `model/dungeon/object/gimmick/` read as 0 bytes. They contain no model or image.

## Find a sound by its table name

Open `571530/data/SYSTEM00000.pac#204`, the file `wavnamelist.dat`. Search for `game_aaa` and click **Show in media library**. The first name in the table selects track 465 in `data/SND/SE.xwb`. If a different copy of `wavnamelist.dat` appears, check the archive. The table is entry 202 in `SYSTEM_JP00000.pac` and entry 203 in `SYSTEM_CN00000.pac`.
