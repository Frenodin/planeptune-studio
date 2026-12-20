# Hyperdimension Neptunia Re;Birth1 · PC

MAGES. is a useful first project in the PC edition of Re;Birth1. Her profile has a single form and the default set shows how different tables link a model, costume, accessory and weapon.

## Connect the game

In [import settings](import-start.md), select the folder with `Steam_appid.txt` containing `282900` and `data/GAME200000.pac`. Keep the original `DLC` directory alongside it if you use add-ons. The 2010 PS3 game has a [separate source](import-ps3.md).

## Assemble the MAGES. set

1. In the [browser](import-browser.md), choose **Base game → All categories**. Paste `282900/data/GAME200000.pac#8117`. Confirm `model/chara/191/002.ism2` and click **View in 3D**. Use **Show** to compare the outfit with **File only**.
2. Return to the browser. Choose **Select character… → #14 · MAGES. → Base**, then **Model · 3D**. Check the original Magic Uniform `#2919`, Magic Academy Hat `#3570` and Mage Staff `#2380`.
3. In [equipment](import-sets.md), set **Outfit → Mayushii** `#2920` and **Accessory → Mayushii Hat** `#3571`. Choose **Weapon → Mage Staff** for this example. Both hats use the model in folder `511`. Mayushii Hat gets its color from `model/accessory/511/texture/002/acce_c.tid`.
4. Choose **Motion → 101 → ▶ Preview**. Pause [playback](import-motion.md) and check the hat against the hair as the head turns. To play a motion on a model, also set the PC SvS folder in settings.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `282900/data/GAME200000.pac#8117` | 41 | `101` · 35 · 30 |

MAGES. has one form in this game. To see the original clip values separately, search for `model/chara/191/motion/101.cl3` and click **Motion tracks**. The file has 131 tracks and 655 channels. Studio mapped 52 tracks to the skeleton when preparing the model preview.

## Find a letter on a font page

1. Search for `282900/data/SYSTEM00000.pac#390`, the file `window/font/advfont.ffu`. Click **View data**. The tested version has 7,110 records.
2. Enter `#65` inside the viewer. This record holds the lowercase Latin letter `a` with code `U+0061`. The FFU record number and character code can differ.
3. Click **Open page 2**. On the 280 × 352 sheet, find the letter at X = 2, Y = 1. To browse all 112 pages, open the file with **Image** and use the page list.

## Inspect a CPK inside an add-on

This example requires `NRB1DLC000000007`. Choose **DLC** and search for `282900/DLC/NRB1DLC000000007/DL0100000.pac#8`. Click **View data** for `dl01.cpk`. Its directory has 1,630 entries.

1. Find `#131072` in the directory. Copy or note the path `dl01.cpk/database/stability07.gbin`.
2. Return to the browser and enter that path. Click **View data**. The table has four rows, starting with `Virus Immunity`.
3. For an example with geometry, search for `dl01.cpk/model/accessory/662/head.ism2` and click **View in 3D**. Restore **Base game** for the next exercises.

## Map, portrait and audio

- On the [map](import-maps.md) entry `model/dungeon/map/0300/001/col_ground.ism2`, click **Whole map**. The sample project has two sections, `001` and `003`, and 20 objects. For a different map, try `model/dungeon/map/1400/001/model16.ism2`. Click **View nodes**. The file contains the node `model16_wall` and material `alpha002_mat`. It has no mesh.
- For the portrait `event/mp/0011/face.mpb`, use **View data** to inspect the layers. For `event/mp/0011/anm/0101.amb`, open **Motion tracks**. This animation has 83 channels and lasts one second at 30 fps.
- For [audio](import-media.md), open **Audio and video** and enter `282900/data/SOUND.xwb#5541`. In the tested copy this is a single channel lasting 3.72 seconds. Files with the `.lip` extension hold lip sync data. For example, `voice/battle/lip/00010101.lip` opens as a table with 55 rows.
- For the [gallery](import-gallery.md), compare `database/stgallery.gbin` in `data/SYSTEM00000.pac` with thumbnails in `data/GAME00000.pac`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 16 profiles and 24 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#8` Uni, `#9` Rom, `#10` Ram |
| Base | `#11` IF, `#12` Compa, `#13` Falcom, `#14` MAGES., `#15` CyberConnect2, `#16` Broccoli, `#17` MarvelousAQL, `#18` Tekken |

## Inspect the battle area boundary

In 0.1 Beta.2 you can follow an effect command to its model inside the [data viewer](import-data.md). Choose **Base game → All categories** for this exercise.

1. Paste `282900/data/GAME00000.pac#11` in the browser. Click **View data** for `battle/parts/careamax/main.cl3`. Select the **CWD effect** named `main.CWD` and click **Open data**.
2. Set the type to **Effect key** and enter `#13`. This command belongs to `HEX` at frame 0. Click **Open 3D** to inspect `01.mgp2` with 198 triangles. The viewer shows one component of the effect. It does not play the battle sequence.
3. Close the 3D view and click **Vertices and materials** on the same row. Select **Surface**, then **Open image**. The row preserves the original name `tex1.dds`. The image comes from the linked TID.
4. For comparison, go back to the browser and open `282900/data/GAME00000.pac#14`. Select **TI atlas → texture.TI → Open data**. The **Sprite** list has nine entries. **Open image** shows the selected region. Use the same button on the `TI_FILE` row for the full sheet.

## Compare shaders and find a sound by name

- Click **View data** for `282900/data/SYSTEM00000.pac#1`. The `ism2default_dungeon_vp.cg` shader has 122 lines. Enter `#1` for the first line and its offset. Search for `#H` to see file details and an arrow to the matching version under `sw_custom_shader`, entry 270. Studio displays both sources without compiling them.
- Open `wavnamelist.dat`, entry 389 in the same archive. Choose **Sound track**, enter `#1301` and check the name `kaa`. Click **Show in media library** to select track 1301 in `data/SOUND_S.xwb`. Its position in the name table is 0. The entries named `dummy` and `gfn` have no confirmed track.
- If you explored add-on 7, open the project next to `dl01.cpk`, entry 9 named `dl01.cpkproj`. Follow `CPK_FILE` to the file in the PAC or `CPK_LAYOUT` to its entry inside the CPK. The project opens read-only.
