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

- In **Base game**, select `model/dungeon/map/0300/001/col_ground.ism2` for a [map](import-maps.md). Click **Whole map** to collect 52 objects across five sections from `001` through `005`.
- For a standalone texture, find `571530/data/GAME200001.pac#191` and click **Image**. The file `game2/chara/002/texture/001/eyelid_00.tid` is 1,024 × 1,024.
- In **Audio and video**, find `571530/data/SND/JP_EVENT.xwb#2959`. The recording lasts 2.99 seconds.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 14 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#2` Neptune, `#3` Plutia, `#4` Nepgear, `#5` Uzume |
| Base | `#1` IF, `#6` Segami, `#7` Mega Drive, `#8` Sega Saturn, `#9` Game Gear, `#10` Dreamcast |
