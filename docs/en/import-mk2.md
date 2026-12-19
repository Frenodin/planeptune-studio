# Hyperdimension Neptunia mk2 · PS3

In mk2, both models and motions use ISM2. Uni's base form has code `006`. This is a useful example of how an archive entry number and a browser number can point to different files.

## Connect edition BLUS30901

In [settings](import-start.md), select `PS3_GAME` or its parent. Studio needs `PARAM.SFO` containing `BLUS30901` and `USRDIR/contents/GAME.CPK`. When reading the folder, it checks for three CPK archives named `game`, `movie` and `system`. Voice lines can live inside `GAME.CPK` itself.

## Find Uni by the correct number

1. Select `#2`. For the base body, enter `BLUS30901/GAME.CPK/MODEL/CHARA/006/002.ism2#2868`. This is row `3059` in the tested list.
2. Enter only `#2868`. The numeric filter checks the number column. In this copy you get `MODEL/CHARA/006/MOTION/004.ism2#2871`. Use [Copy ID](import-browser.md) for an unambiguous reference.
3. Click **Model · 3D** for Uni's profile. The base set includes Mystique Black, Rifle and Black Circle. HDD uses Cradle parts.
4. Compare [motion](import-motion.md) `204` on the base form and `106` on HDD. The paths end in `MOTION/204.ism2` and `MOTION/106.ism2`. To adjust arms and feet, open the [bone map](import-bones.md).

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `MODEL/CHARA/006/002.ism2#2868` | 66 | `204` · 103 · 30 |
| HDD | `MODEL/CHARA/092/002.ism2#9886` | 49 | `106` · 25 · 15 |

## Data, map and voice

- Try `database/stQuest.gbin#29` in the [data viewer](import-data.md). For the gallery, look for `database/stGallery.gbin#25`.
- For a [map](import-maps.md), choose `MODEL/DUNGEON/MAP/0200/001/col_ground.ism2`. Compare sections `001`, `002`, `004` and `005` with [Re;Birth2](import-rebirth2.md).
- For [audio](import-media.md), open `SOUND/VOICE/BATTLE/00000001.hca`. For a movie, try `logo_5pb.usm`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 13 profiles and 21 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Nepgear, `#2` Uni, `#3` Rom, `#4` Ram, `#5` Neptune, `#6` Vert, `#7` Noire, `#8` Blanc |
| Base | `#9` Compa, `#10` IF, `#11` Gust, `#12` Nisa, `#13` 5pb. |
