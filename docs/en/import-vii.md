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
