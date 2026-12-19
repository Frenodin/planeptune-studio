# Hyperdimension Neptunia Victory · PS3

In Victory on PS3, character motions use CL3 and the body uses ISM2. With Rom, you can compare two model folders and see how one weapon behaves after transformation.

## Connect edition BLUS31150

In [settings](import-start.md), select `PS3_GAME` containing `PARAM.SFO` or its parent. Verify the code `BLUS31150` and file `USRDIR/contents/GAME.CPK`. When reading the folder, Studio expects four CPK archives named `game`, `movie`, `sound` and `system`.

## Compare Rom’s forms

1. In **Select character…**, choose `#9`. Check folders `MODEL/CHARA/041/` and `MODEL/CHARA/079/`. Keep the game name with the path. In Re;Birth3, folder `041` belongs to Nepgear.
2. Open **Model · 3D**. Check Ice Coat, Ice Muffin and Die Pencil. On HDD, compare the position of Die Pencil with the Dee-Ess Light parts.
3. In the [motion panel](import-motion.md), select `106` for the base form. The browser entry is `MODEL/CHARA/041/MOTION/106.cl3#4926`. For HDD, choose `121` and compare with `MODEL/CHARA/079/MOTION/121.cl3#6926`.
4. Enable expressions if available for the clip and check the face. The file `MODEL/CHARA/041/face.anm#4900` sits beside the body. Use the [bone map](import-bones.md) for manual skeleton adjustments.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `MODEL/CHARA/041/002.ism2#4899` | 51 | `106` · 40 · 30 |
| HDD | `MODEL/CHARA/079/002.ism2#6899` | 48 | `121` · 50 · 30 |

An entry in the list can still fail at preview time. In the tested copy, `MODEL/CHARA/079/MOTION/110.cl3#6925` appears in the HDD list but produces `Bad clip timing`. Keep the form selected and try `121` or `004`. The latter produced 20 frames at 30 fps.

## Locate English data

In the [table viewer](import-data.md), enter `database_en/stQuest.gbin#35` or `database_en/stGallery.gbin#25`. For a [movie](import-media.md), try `en/game_event001.usm`.

[Whole map](import-maps.md) from `MODEL/DUNGEON/MAP/0300/001/col_ground.ism2` collects three sections, `001`–`003`. The sample project has 31 objects. The corresponding [Re;Birth3](import-rebirth3.md) sample has 32.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 20 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Plutia, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#7` Peashy, `#8` Uni, `#9` Rom, `#10` Ram |
