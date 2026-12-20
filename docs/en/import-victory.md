# Hyperdimension Neptunia Victory · PS3

In Victory on PS3, character motions use CL3 and the body uses ISM2. With Rom, you can compare two model folders and see how one weapon behaves after transformation.

## Connect edition BLUS31150

In [settings](import-start.md), select `PS3_GAME` containing `PARAM.SFO` or its parent. Verify the code `BLUS31150` and file `USRDIR/contents/GAME.CPK`. When reading the folder, Studio expects four CPK archives named `game`, `movie`, `sound` and `system`.

## Compare Rom’s forms

1. Choose **Select character… → #9 · Rom → Base**. Check folder `MODEL/CHARA/041/`. HDD uses `MODEL/CHARA/079/`. In [Re;Birth3](import-rebirth3.md), code `041` belongs to Nepgear.
2. Open **Model · 3D**. Check the original Ice Coat `#1863`, Ice Muffin `#2422` and Die Pencil `#1180`. On HDD, compare the pencil’s position with the Dee-Ess Light parts.
3. Return to the base form. In [equipment](import-sets.md), set **Outfit → Violet Coat** `#1864`, **Accessory → Violet Muffin** `#2423` and **Weapon → Melee Pencil** `#1181`. Choose **Motion → 106 → ▶ Preview**. Pause halfway through to check the grip.
4. Switch to **HDD**. The equipment selection resets. Choose `121` and preview it. You can also check `110` on this form.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `MODEL/CHARA/041/002.ism2#4899` | 51 | `106` · 40 · 30 |
| HDD | `MODEL/CHARA/079/002.ism2#6899` | 48 | `121` · 50 · 30 |
| HDD | `MODEL/CHARA/079/002.ism2#6899` | 48 | `110` · 30 · 30 |

## Compare the graph with motion on the model

1. Find `MODEL/CHARA/079/MOTION/110.cl3#6925` in the [browser](import-browser.md). Open **Motion tracks**. In the tested version this clip has 109 tracks and 545 channels and runs for one second at 30 fps.
2. Select a channel whose value changes, click the graph and expand **Keys and control points**. For comparison, open `MODEL/CHARA/079/MOTION/121.cl3#6926`. This clip has 111 tracks and 553 channels.
3. For [playback on the model](import-motion.md), select `110.cl3#6925` in the browser and click **Find skeleton**. Confirm Rom, HDD and `110`, then click **▶ Preview**. Studio mapped 52 tracks automatically. If an older build reports `Bad clip timing`, update Studio. You can use `121` in the meantime.

On the base form, clip `106` is in `MODEL/CHARA/041/MOTION/106.cl3#4926`. Click **View data** for the adjacent `MODEL/CHARA/041/face.anm#4900`. It has 54 records. Select `#0` to see which textures supply the eyes, brows and mouth.

## Check the pencil and texture levels

1. Open `database_en/stItem.gbin#29` in the [data viewer](import-data.md). The table has 1,845 rows. Compare `#1180` and `#1181`. Both pencils use `MODEL/WEAPON/011/R_weapon.ism2`. Die Pencil gets its color from `TEXTURE/002/` and Melee Pencil from `TEXTURE/001/`.
2. Find `MODEL/DUNGEON/MAP/TEXTURE/m16_sky_c.tid#10424` and click **Image**. The list offers six levels of detail. Switch from **Mip 0** (1,024 × 512) to **Mip 1** (512 × 256). You see the same texture at different sizes.
3. For a comparison with PC, open `EVENT/MA/0137/tex_01.tid#396`. The image measures 1,280 × 976 in this version. In [Re;Birth3](import-rebirth3.md) the same folder holds a 5,536 × 4,221 version.

## Find English data, audio and a map

Search for `database_en/stQuest.gbin#35` or `database_en/stGallery.gbin#25`. These tables have 181 and 98 rows respectively. For [audio](import-media.md), find `VOICE/EVENT/90609028.hca#11858` in `SOUND.CPK` and click **Show in media library → Preview**. Press `Alt+←` to return to the file. For a movie, try `en/game_event001.usm`.

[Whole map](import-maps.md) from `MODEL/DUNGEON/MAP/0300/001/col_ground.ism2` collects three sections, `001`–`003`. The sample project has 31 objects. The corresponding [Re;Birth3](import-rebirth3.md) sample has 32.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 20 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Plutia, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#7` Peashy, `#8` Uni, `#9` Rom, `#10` Ram |

## Tell a browser number from an archive position

Version 0.1 Beta.2 lets you compare two entries in `GAME.CPK`. Choose **All categories** in the [browser](import-browser.md) and enter `#53`. Entry 53 has a path ending in `CAreaMax/main.CL3#50`. Searching for the full path `BATTLE/PARTS/CGuardBreak/main.CL3#53` selects a different row, entry 56. The suffix on a path gives its position inside the CPK.

1. Find `BLUS31150/GAME.CPK/BATTLE/PARTS/CAreaMax/main.CL3#50`. Click **View data** and select **Effect geometry**. There are four MGP2 models.
2. Find `#7`, the file `04.mgp2`. Click **Open 3D** to rotate this part or **Vertices and materials** to inspect its 16 source points and eight polygons. The surface lists `tex4.dds`. Click **Open image** to see the linked texture.
3. Return to the CL3 list. Clear the query, then choose **CWD effect → main.CWD → Open data**. Select **Effect key** and enter `#13`. The `HEX` event at frame 0 uses a different part, `01.mgp2` with 198 triangles.

## Inspect the lettering background and the full sheet

1. Click **View data** for `BATTLE/PARTS/CGuardBreak/main.CL3#53`. Choose **TI atlas** and select `#3`, the file `BACK.TI`. Click **Open data**.
2. Select **Sprite**. Use **Open image** to compare `#0` and `#1`, the left and right background regions. Each measures 384 × 128. Select `TI_FILE` to inspect the shared 384 × 256 sheet.
3. For an example with a single region, search the browser for `EVENT/EFFECT/027.CL3#328`, entry 333. The one sprite in `moya.TI` occupies the full 128 × 128 sheet.

The test object `MODEL/DUNGEON/MAP/OBJECT/001/model.ism2#10062` at entry 10069 has four materials without their source maps. Its mesh matches the [sample from mk2](import-mk2.md). Both games store two motions beside it and lack the body, eye and mouth images. The 3D viewer shows the model in a neutral color.
