# Hyperdimension Neptunia mk2 · PS3

In mk2, both models and motions use ISM2. Uni's base form has code `006`. This is a useful example of how an archive entry number and a browser number can point to different files.

## Connect edition BLUS30901

In [settings](import-start.md), select `PS3_GAME` or its parent. Studio needs `PARAM.SFO` containing `BLUS30901` and `USRDIR/contents/GAME.CPK`. When reading the folder, it checks for three CPK archives named `game`, `movie` and `system`. Voice lines can live inside `GAME.CPK` itself.

## Find Uni by the correct number

1. In the [browser](import-browser.md), choose **All categories** and paste `BLUS30901/GAME.CPK/MODEL/CHARA/006/002.ism2#2868`. Select Uni’s body. The number column shows `3059`, while the path ends with `2868`, the entry number inside the archive.
2. Try searching for `#2868`. The numeric filter checks the number column, so the result in `GAME.CPK` is now the clip `MODEL/CHARA/006/MOTION/004.ism2#2871`. To return to a specific file, save its full address with **Copy ID**.
3. Choose **Select character… → #2 · Uni → Base**, then **Model · 3D**. The original set includes Mystique Black `#7008`, Black Circle `#8052` and Rifle `#3101`. HDD shows the Cradle parts.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `MODEL/CHARA/006/002.ism2#2868` | 66 | `204` · 103 · 30 |
| HDD | `MODEL/CHARA/092/002.ism2#9886` | 49 | `106` · 50 · 30 |

## Change colors and check the weapon in motion

1. On the base form, set [equipment](import-sets.md) to **Outfit → Radiant Purple** `#7009`, **Accessory → Purple Circle** `#8053` and **Weapon → Heavy Revolver** `#3102`. In the tested copy Uni has 4 outfits, 32 accessories and 18 weapons.
2. Choose **Motion → 204 → ▶ Preview**. For [playback on the model](import-motion.md), also set the PC SvS folder in settings. Pause the clip and compare the positions of the hand and weapon across several frames. Automatic bone mapping produced 52 tracks on the model.
3. To inspect the color separately, find `MODEL/CHARA/006/TEXTURE/002/body_c.tid#3069` and click **Image**. For the weapon, find `database/stItem.gbin#27` in `SYSTEM.CPK`, click **View data** and enter `#3102` inside the table of 1,100 rows. Heavy Revolver uses `MODEL/WEAPON/007/R_weapon.ism2#15282`.
4. Switch to **HDD** and choose `106`. The preview has 50 frames at 30 fps. Returning to the base form resets the equipment lists to **Default**. Select the specific items again before entering the wizard if you want to keep them.

## Tell a motion from a model in the MOTION folder

- Open **Motion tracks** on `MODEL/CHARA/006/MOTION/204.ism2#2903`. The source has 141 tracks and 705 channels. To start from this file, click **Find skeleton**, confirm Uni and her base form, then click **▶ Preview**. The 3D window counts only tracks mapped to the skeleton.
- The file `MODEL/CHARA/001/MOTION/001.ism2#1739` has 134 tracks and 670 channels. Click **Play**, then **Pause**, and click the graph. The clip lasts six seconds at 30 fps.
- The file `MODEL/CHARA/503/MOTION/Model.ism2#13176` contains geometry. Click **View in 3D**. The same command works for `MODEL/PROCESSOR/001/TEXTURE/001/head.ism2#14591` even though it sits among the textures.

## Inspect an effect, a recording and a map

1. Find `SKILL/00014/main.CL3#15934` and click **View data**. Choose the **CL3 entry** type, find `nep_syougeki_tex.tid` and click **Open image**. The embedded texture is 64 × 64. Viewing the file never runs the skill.
2. For a [voice line](import-media.md), find `SOUND/VOICE/EVENT/0923003.hca#26122`. Click **Show in media library → Preview**. Press `Alt+←` to return to the row in `GAME.CPK`. For a movie, try `logo_5pb.usm`.
3. For a [map](import-maps.md), choose `MODEL/DUNGEON/MAP/0200/001/col_ground.ism2` and click **Whole map**. The sample project has 47 objects across sections `001`, `002`, `004` and `005`. Compare this set with [Re;Birth2](import-rebirth2.md).

You can also open `database/stQuest.gbin#29` and `database/stGallery.gbin#25` in the [data viewer](import-data.md). The tested copy has 160 and 133 rows respectively.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 13 profiles and 21 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Nepgear, `#2` Uni, `#3` Rom, `#4` Ram, `#5` Neptune, `#6` Vert, `#7` Noire, `#8` Blanc |
| Base | `#9` Compa, `#10` IF, `#11` Gust, `#12` Nisa, `#13` 5pb. |

## Follow an effect command to an image

In 0.1 Beta.2 you can follow a CWD event to a region of an image. Choose **All categories** in the [browser](import-browser.md) and paste `BLUS30901/GAME.CPK/BATTLE/PARTS/CGuardBreak/main.CL3#3`.

1. Click **View data**. Choose **CWD effect**, select `main.CWD` and click **Open data**. It contains 13 objects and 166 keys.
2. Choose **Effect key** and find `#11`. This command for `GUARD` at frame 0 references `GUARD BREAK.TI`. Click **Open data**. The atlas has four regions.
3. Choose **Sprite → #0 → Open image**. The `GUARD` region measures 256 × 64. To see the full 256 × 128 sheet, close the image, select type `TI_FILE` and click **Open image**.
4. For a 3D component, search the browser for `BATTLE/PARTS/CAreaMax/main.CL3#0`. Inside `main.CWD` select **Effect key → #4 → Open 3D**. You will see `01.mgp2` with 198 triangles. Close the model and click **Vertices and materials** on the same row to inspect the table.

## Compare a thumbnail and a model material

- Find `MODEL/ACCESSORY/084/TEXTURE/001/Thumbs.db#1480` in `GAME.CPK`. The number column shows `1479`. Click **View data**, then **Thumbnail → #0 → Open image**. This database holds one 96 × 96 JPEG. Search for `Thumbs.db#1483` and `Thumbs.db#6221` to see the other thumbnails.
- Return to the model from `503/MOTION` above and click **Inspect materials**. The `tex` material stores the name `tex.dds`. Its color comes from `MODEL/CHARA/503/TEXTURE/001/Tex_c.tid#13193`. The texture coordinates match across all 14,820 triangles of both model variants.
- At `MODEL/DUNGEON/MAP/OBJECT/001/model.ism2#14028`, entry 14030, you can inspect the untextured mesh. This test model lacks four primary textures. Only two motions sit next to it. Even the closest character model uses a different layout for the eyes and mouth, so Studio keeps a neutral color.
