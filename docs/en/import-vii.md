# Megadimension Neptunia VII · PC

VII has four characters with a base form, HDD and NEXT. Each transformation stage can have its own clip. Start with Vert to see how both the model and archive change.

## Connect the game

In [settings](import-start.md), select the root with `Steam_appid.txt` containing `460120` and `CONTENTS/GAME00000.pac`. Model archives live under `CONTENTS`. The scanner looks under `DLC` for add-ons. VII uses its own directory and table structure.

## Check Vert in three forms

1. Choose **Select character… → #4 · Vert → Base**. Confirm `model/chara/031/002.ism2`. The original set includes Princess Dress `#5301`, Princess Ribbon `#7301` and Pike `#2301`.
2. Set [Weapon](import-sets.md) to Javelin `#2302` and compare it with Pike in **Model · 3D**. Close the window and choose **Motion → 002 → ▶ Preview**. Pause to check how Vert grips the spear.
3. Switch to **HDD**, then **NEXT**. Check folders `331` and `333` in `GAME00002.pac`. Select `002` again for each form. Compare the results with the table before assigning [combat moves](import-combat.md).

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `460120/CONTENTS/GAME00001.pac#5747` | 30 | `002` · 60 · 30 |
| HDD | `460120/CONTENTS/GAME00002.pac#365` | 44 | `002` · 65 · 30 |
| NEXT | `460120/CONTENTS/GAME00002.pac#437` | 32 | `002` · 65 · 30 |

The HDD and NEXT clips have the same duration. To see the difference, use **Motion tracks** in the [browser](import-browser.md) for `model/chara/331/motion/002.cl3` and `model/chara/333/motion/002.cl3`. The first has 137 source tracks and 689 channels. The second has 156 and 814. When you return to the base form, select Javelin again if you want to send it to the wizard.

## Inspect several motions inside one CL3

1. Find `460120/CONTENTS/GAME00001.pac#5428`, the file `model/chara/001/motion/base.cl3`. Click **Motion tracks**. The **Clip** list has 16 entries.
2. Select `m001.ism2`. The header shows 107 tracks, 532 channels and a duration of about 5.33 seconds at 30 fps. Click the graph and expand **Keys and control points**.
3. Switch to `m016.ism2` in the same window. The duration changes to 0.5 seconds. Dragging the slider makes it easier to inspect short clips.

For comparison, open `model/map/0800/object/001/motion.ism2` with **Motion tracks**. This map object has two tracks and ten channels at 60 fps. The file `voice/event/env/11001002.env` has one channel that shows how the voice level changes over time.

## Find an accessory texture

1. Choose **Base game** and find `460120/CONTENTS/GAME00001.pac#624`, the file `model/attach/a1107/texture/001.cl3`. Click **View data**. Inside are two files, `acce_c.tid` and `toon_shadow.tid`.
2. Select `acce_c.tid` and click **Open image**. The texture is 512 × 512. Return to the browser and open the adjacent `model/attach/a1107/model.ism2` with **View in 3D**. Select **File only** to see just the accessory.
3. Some parts have extra digits in their names. Copy the full path `model/attach/t2440/model.ism2a05756`. This model also opens in 3D.

## Find a skill or item in an add-on

Choose **DLC → All categories**. Each example requires its corresponding add-on. If a package is missing, restore **Base game** to try the resources above.

1. Enter `460120/DLC/DLC000000000000300000.pac#0`. Click **View data** on `contents.arc`. Of the two entries, select `#65541`. It lists the path `skill/53001/main.cl3`.
2. Return to the browser and find `460120/DLC/DLC000000000000300000.pac#65541`. Open the data and choose the **CL3 entry** type. Find `BloomEnergy.tid` and click **Open image**. The texture opens at 128 × 128. The skill commands never run in the viewer.
3. For an item table from another add-on, find `460120/DLC/DLC000000000002900000.pac#65542`. The table `system/database_en029/dbitem.gbin` has three records. Search for `#4103` inside the table to find Sentai Transformation Bracelet.

## Inspect a map or song

In [map import](import-maps.md), find `model/map/0100/001/col_ground.ism2` and click **Whole map**. The sample project has 28 objects across sections `001`, `002`, `003`, `004` and `100`. All five sections loaded without missing textures.

For song titles, open `database_en/dbgallery.gbin` (198 rows) in the [table viewer](import-gallery.md). Find the tracks in [sound banks](import-media.md) under `CONTENTS/SOUND`. To contrast a short recording with music, try the 3.92-second entry `460120/CONTENTS/SOUND/JP_EVENT.xwb#4148`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 16 profiles and 29 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD + NEXT | `#1` Neptune, `#2` Noire, `#3` Blanc, `#4` Vert |
| Base + HDD | `#5` Nepgear, `#6` Uni, `#7` Rom, `#8` Ram, `#11` Uzume Tennouboshi |
| Base | `#9` IF, `#10` Compa, `#12` Neptune, `#13` S-Sha, `#14` B-Sha, `#15` C-Sha, `#16` K-Sha |

## Find a model and a motion inside an effect

Version 0.1 Beta.2 lets you inspect another CL3 inside the selected archive. Return to **Base game → All categories**. Find the outer file in the browser, then enter the shorter `#` queries in the **Data viewer**.

1. Find `460120/CONTENTS/GAME00002.pac#6`, the file `model/chara/303/effect/001.cl3`. Click **View data** and enter `#0.6`. The first number selects `E01.cl3` and the second selects entry 6 inside it. Several other embedded archives also contain a file named `BloomEnergy_soft.mgp2`.
2. Click **Open 3D**. Close the model and click **Vertices and materials**. The file has nine source points and eight triangles. Select **Surface** and click **Open image**. This opens image `#0.7` from that same `E01.cl3`.
3. Return to the original list and enter `#0.0`. Click **Open data** for `E01.CWD`. Choose **Effect key** and find `#7`. The command at frame 0 leads to the same model. This lets you check which of the identically named parts the effect uses.
4. Now click **View data** for `460120/CONTENTS/GAME00004.pac#51`, the file `skill/05509/main.cl3`. Choose **ISM2 model** and find `#108`. Click **Open 3D** to inspect a model with two materials. Click **Vertices and materials**, choose **Material map** and open the image. Return to the CL3 file list. Change the type to **ISM2 motion**, enter `#112` and click **Open tracks**. The graphs show the original clip with 95 frames and 137 channels.

## Open a sprite and check its ID

At `460120/CONTENTS/GAME00004.pac#115` click **View data** for `skill/06302/main.cl3`. Select **TI atlas**, enter `#20` and open `ZNP_S_Text.TI`. Choose **Sprite**, enter `#1` and click **Open image**. This strip is 73 pixels high on the actual sheet. The original layout used a sheet half the size.

- At `460120/CONTENTS/SYSTEM00000.pac#226` compare atlases `#3` and `#5` inside `global/cw/cutin/frame.cl3`. The first has a background image. The second stores a **Region** named `ZNP_cutin_01.png` without a link to a sheet. The image button is unavailable for that row. The neighboring `frame_couple.cl3` has similar entries.
- At `460120/CONTENTS/GAME00000.pac#36` open `Lose.CWD` and select **Effect key → #0**. This key requests block 0, but the linked TI contains only IDs 1 through 4. Click **Open data** and check the `TI_BLOCK` list. The same warning appears in `colosseum/cw/win.cl3` and on key `#24` in `world/command/bg/0701.cl3`.

## Understand model warnings

In 0.1 Beta.2 select a model and click **View data**. The **Model structure** row shows vertex and triangle counts in the file on the left and in the 3D preview on the right. Each **Material** row lists the map names and the UV range. UV coordinates tell you where each vertex falls on the image.

- At `460120/CONTENTS/GAME00002.pac#2199` and `460120/CONTENTS/GAME00002.pac#2247` choose **Material map** and enter `m03_screen`. Channel 3 uses `specular_non.dds` as its base map. Click **Open image** to see the file `specular_non.tid`. Channel 1 requests an additional map, `screen.dds`, which is missing. Its row has no image button. You can still inspect the geometry in 3D.
- Use **View in 3D** for `460120/CONTENTS/GAME00003.pac#266`, the file `model/map/0900/003/model03.ism2`. The rear surface of the screen is missing `screen.dds`. Two panels from `model05.ism2` at entry 268 sit in front of it. Under **Inspect materials** select **Overlay on adjacent model** to see `m09_display_03_c.tid`. You can hide the panels in the individual preview. **Whole map** assembles seven objects and includes the panels once.
- At `460120/CONTENTS/GAME00001.pac#5649` all four materials are present in `model/chara/021/002.ism2`. The **Damaged triangles skipped** message refers to seven faces. Click **View data** and choose **Skipped face**. In row `#638` for the `body` material the UV coordinates are intact, but XYZ values read `NaN`. This means the numeric coordinates are missing. All 21 affected vertices have this problem. To compare nearby faces, choose **Face range**, enter `#1.512` and click **Open faces**. This range contains five skipped faces. The other two are in range `#1.768`. Nearby models contain no exact copy of this area. Studio shows the remaining 14,931 triangles.
- Entry `460120/CONTENTS/GAME00001.pac#860` is an empty temporary file. Click **View data**, then follow the arrow to `model/attach/a2104/model.ism2` to select the model with geometry.

If you also have [VIIR](import-viir.md) connected, look up `057/MODEL/MAP/0900/TEXTURE/screen.tex#2269` in its catalog for comparison. The four triangles on the back of the screen have nearly identical positions and the same UVs as entry 266 in VII. VIIR uses a solid black 32 × 32 image here. Studio never applies that image to VII. You can inspect VII models without installing VIIR.

## Listen to variations of one sound

Click **View data** for `460120/CONTENTS/SYSTEM00000.pac#426`, the file `wavnamelist.dat`. Search for `system_abu` and select **Sound track**. The tested version has 65 variations. Choose a row and click **Show in media library**. The names `game_ahq` and `game_aio` have no confirmed tracks.
