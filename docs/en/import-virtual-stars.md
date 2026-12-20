# Neptunia Virtual Stars · PC

In Virtual Stars, the leading number in a path identifies an archive pair. Use it to distinguish Vice’s card in `053`, her 3D model in `054` and map geometry in `055`.

## Connect the game

In [settings](import-start.md), choose the folder containing `resource/bin/NeptuniaVirtualStars.exe`. Studio needs pairs of `GxArchivedFileNNN.dat` and `GxArchivedTableNNN.csh` in `resource/masterWin64`. The path check looks for numbers `001`, `053` and `054`. Keep the other corresponding pairs as well, especially `055` for maps.

## Compare Vice’s card and model

1. Enter `053/Cards/C030.tex`. Look for `15087` in the ID column. The suffix `#1626` identifies the entry inside its archive. The card opens at 344 × 488. To assemble the character, open **Select character… → #3 · Vice**.
2. In archive `054`, find the row below. The same folder contains `C030.sskk` and `C030.mdc`. Subdirectories `FA001` and `FA002` contain separate parts. Click **Model · 3D** for the assembled preview.
3. Try [motions](import-motion.md) `038` and `039`. Studio builds the clip list using the MPK associated with the MDL hierarchy. Leave SvS motion selected if a suitable track is missing.
4. If another MDL offers only [View nodes](import-data.md), check its role. For example, `001/2597b2c3-fa61c1d7.mdl#16` yields 52 nodes. Use the hierarchy to follow the links between nodes. Return to `C030.mdl#337` to check Vice’s appearance.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `054/MODEL/CHARA/C030/C030.mdl#337` | 75 | `038` · 121 · 30 |

## Trace a Neptune motion back to its source

1. In the [browser](import-browser.md), select **All categories** and look up `C510.mdl#2283` in archive `054`. The ID column reads `29502`. The model has 19,330 vertices and 22,900 triangles. If you see a material table, check the extension. The adjacent `C510.mdc#2282` describes the materials.
2. Look up `02299_001_BASE_Idle_C510.mpk` and choose **View data**. This package lists 79 clips. Go back to the same entry and choose **Motion tracks**. The first clip, `001_BASE_Idle_C510`, runs for 71 frames. Select the `BDB_Center_Neutral_spine_002_402_G1` channel below the search field and drag the slider. Compare the graph with the values beneath it.
3. Open **Select character… → #11 · Neptune**. Keep the default costume, find motion `054-02299-001-001_BASE_Idle_C510` and watch the pose change. The character preview lists fewer clips because playback requires a compatible skeleton. [Prepare a character for SvS](import-heroes.md).

## Inspect facial animation and texture levels

Find `001/45435b38-9ea9caf8.bsp#275` and choose **Motion tracks**. The first clip has a flat line. Open **Clip** and pick the last one, `074   601_BASE_AcceIdle_C010`. The first channel, `FAC:brow_05_anger2Shape`, has a minimum of 0 and a maximum of 1. Drag the slider to follow the facial weight across 81 frames. This file contains 21 channels. The nearby MPK describes the bones.

To compare smaller versions of a texture, find `052/dfd9ed50-6c786150.raw#48`. Open the data and select the row with index `2`. **Open mip 2** shows a 32 × 32 image. Switch to level 0 and compare it with the original 128 × 128 image. The texture has eight levels. Changing the level affects only the preview.

## Assemble a map and distinguish the floor from camera boundaries

1. In [map import](import-maps.md), find `055/MODEL/MAP/1000/010/collision.cms#1`. Choose map 1000. The base version has five sections from `010` through `050` in steps of 10. Save the `.svsworld` project in a separate folder and open it again.
2. Find `001/MODEL/MAP/1000/050/collision.cms#6621` in the browser. Choose **View data**, filter for **Collision layer**, select row `#5` and click **Open 3D**. The window isolates the selected layer. Its settings are in the adjacent `collision.bin#6620`.
3. Section `050` in archive `001` updates collision data. Studio uses the visible geometry from `055` when assembling this section. In the map editor, compare ground and camera collision layers separately. A surface that restricts the camera can sit above the floor.

Where multiple CSD scenes exist for a section, Studio reads the first primary scene. Inspect the other CSD entries for lighting variants and effect settings. The scene viewer does not run game scripts.

## Compare two versions of a video

Search [Audio and video](import-media.md) for `10231.usm`. Compare `bin/OFF/10341/10231.usm` and `bin/ON/10341/10231.usm`. The names match, so check the path of the selected entry before importing. For Japanese voice lines, look up `VOICE_ADV_JP.xwb` and listen to a track. If a different video requires Bink 2, check for a compatible library from this game in `resource/bin`.

## Heroes and forms

[Select character…](import-heroes.md) lists 10 profiles and 14 forms in the tested copy. Studio matched 53 costumes and 13 weapon sets. Each of the ten base forms has 406 accessory choices. Vice holds a weapon in each hand, Licht uses the left hand and Towa has no separate weapon model here. If a DLC item retains its Japanese name, use the ID to compare it.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#11` Neptune, `#12` Noire, `#13` Blanc, `#14` Vert |
| Base | `#1` Me, `#2` You, `#3` Vice, `#4` Licht, `#21` Towa Kiseki, `#22` Kizuna Ai |
