# Hyperdimension Neptunia Re;Birth3: V Generation · PC

All ten characters in the tested Re;Birth3 copy have two forms. Choose Peashy to compare equipment. Check her costume and gloves separately, then switch to HDD for its own parts and clip list.

## Connect the game

In [settings](import-start.md), select the folder with `Steam_appid.txt` containing `353270` and `data/GAME200000.pac`. Base archives live in `data` and add-ons in `DLC`. Start with **Base game** for files with duplicate names.

## Compare Peashy’s forms

1. Choose **Select character… → #7 · Peashy → Base**. The base form uses `model/chara/251/002.ism2` and HDD uses `model/chara/314/002.ism2`.
2. In **Model · 3D**, inspect the original Mr. Bee `#1955`, Bomb Bon Bon `#2427` and Cat Gloves `#1235` set. Check both hands.
3. In [equipment](import-sets.md), choose **Weapon → Paw Gloves** `#1237`. Select **Motion → 203 → ▶ Preview**. Pause the clip and step through a few frames with the arrows. A single weapon entry supplies both gloves.
4. Switch to **HDD**. Compare the Base Core parts with the base set, choose [clip](import-motion.md) `216` and click **▶ Preview** again. Changing forms resets the equipment selection.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `353270/data/GAME200000.pac#7039` | 67 | `203` · 17 · 30 |
| HDD | `353270/data/GAME200000.pac#8237` | 76 | `216` · 15 · 30 |

## Trace both gloves and the motion to their files

1. Find `353270/data/SYSTEM00000.pac#50`. On `database/stitem.gbin`, click **View data** and compare [items](import-items.md) `#1235` and `#1237`. They share model `461` and use different colors.
2. Enter `model/weapon/461/` in the [browser](import-browser.md). Check the left and right pieces, `l_weapon.ism2` and `r_weapon.ism2`. To compare colors, open `texture/001/tex_c.tid` and `texture/003/tex_c.tid` from this folder with **Image**.
3. Return to Peashy’s base form. Select **Outfit → Pea's Swimsuit** `#1962`. It has its own folder, `model/chara/252/`. Choose Paw Gloves again and check `203`. This folder has a local `motion/203.cl3` that produces 17 frames.
4. Now choose `121`. Folder `252` has no such file. Studio uses `model/chara/251/motion/121.cl3` from Peashy’s original form. Look for the hint **Motion from the character’s base model**. The preview produces 50 frames at 30 fps. This is why the list still has 67 clips after the outfit change.

## Compare textures from one scene on PC and PS3

Find `event/ma/0137/` in `data/GAME00001.pac`. Open `main.ma` with **View data**. The file has six rows, starting with `MAL0002`. Return to the browser and select `tex_01.tid` and `tex_02.tid` in turn. Click **Image** and compare the dimensions.

| File | Re;Birth3 on PC | [Victory on PS3](import-victory.md) |
|---|---:|---:|
| `tex_01.tid` | 5,536 × 4,221 | 1,280 × 976 |
| `tex_02.tid` | 320 × 320 | 160 × 160 |

In Victory, these images are in `GAME.CPK` under `EVENT/MA/0137/`. Match them by folder and filename. The two images from this scene use different scale factors across the editions.

## Compare with related editions

The [gallery](import-gallery.md) thumbnail `gallery/thum/014.tid` has twice the width and height of its counterpart in Re;Birth2. The [sound bank](import-media.md) entry `353270/data/SOUND.xwb#10258` is a short 3.02-second mono recording.

When [importing a map](import-maps.md) from `model/dungeon/map/0300/001/col_ground.ism2`, click **Whole map** to collect 32 objects across sections `001`, `002` and `003`. The same code appears in [Victory on PS3](import-victory.md). Geometry and materials can differ.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 20 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Plutia, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#7` Peashy, `#8` Uni, `#9` Rom, `#10` Ram |

## Inspect an effect inside one archive

In 0.1 Beta.2 you can explore this effect from a single file. Choose **Base game → All categories** in the [browser](import-browser.md) and paste `353270/data/GAME00000.pac#53`. Click **View data** for `battle/parts/cguardbreak/main.cl3`.

1. Choose **CWD effect → main.CWD → Open data**. Select **Effect key** and find `#16`. This command at frame 0 references `ZNP_ba_crystal`. Click **Open 3D** to inspect the crystal. **Vertices and materials** opens a separate list of points, polygons and surfaces.
2. Go back to the CL3 contents. Select **TI atlas** and enter `#9`. Click **Open data** for `R2NP_sy_GUARDBREAK_moji.TI`. Choose **Sprite**, then `#0` and **Open image**. The region measures 1,024 × 256. To see the entire 1,024 × 512 sheet, select `TI_FILE` and clear the search.
3. For comparison, open `353270/data/GAME200001.pac#759`, the file `model/dungeon/map/2000/effect/002/main.cl3`. Its embedded `main.CWD` has a single object and no keys. This static entry has no **Effect key** filter.

## Check a backup and supporting files

- Click **View data** for `353270/data/GAME00000.pac#85`. The backup `discmake/title.ssa.bak` contains 640 rows. Enter `#H` for the `SSAD` header showing 60 Hz or `#0` for the first `PART`. The backup stays in place.
- At `353270/data/GAME200001.pac#966` click **View data** and select **Empty entry**. The `_l` suffix in `equip_02_l.ism2` marks the left part. Follow the arrow to the right part, `equip_02_r.ism2` at entry 967. Both files are 0 bytes long, so there is no model here.
- At `353270/data/SYSTEM00000.pac#255` search inside `wavnamelist.dat` for `dlc_aaa`. Click **Show in media library**. Name 0 opens track 1595 in `data/SOUND_S.xwb`.
- If you have package `NRB3DLC000000023`, choose **DLC** and search for `event/script/9991/eventbattle.h`. Click **View data** and select `#H`. The arrow leads to `event/script/9991/main.cl3` at entry 4 in the same package. You can search the header for variable names and inspect their numeric values.
