# Hyperdimension Neptunia (2010) · PS3

The PS3 edition with code `BLUS30701` stores models and motion in PSSG files. Use Gust to locate a texture separately from a model. [Re;Birth1 on PC](import-rebirth1.md) needs a different source profile.

## Check the disc folder

In [settings](import-start.md), select `PS3_GAME` containing `PARAM.SFO` or its parent. You can also choose a directory with a single game subfolder containing `PS3_GAME`. If other games are present, choose the specific folder.

The path check looks for the code in `PARAM.SFO` and the archive `USRDIR/contents/obj_chara.cpk`. When reading the disc, Studio checks the full CPK set. The expected archive names in `USRDIR/contents` are `data`, `dungeon`, `effect`, `event`, `graphic`, `interface`, `movie`, `object`, `obj_chara`, `script`, `se`, `sound` and `system`.

## Read Gust’s PSSG

1. Select `#7`. Enter `3D/Unit/0007/`. Alongside `Model.PSSG` are variants with numeric suffixes and `Tex.PSSG#1658`. Start with the row below.
2. Click **Model · 3D**. Gust has a base form. For comparison with a character who has HDD, select Vert `#2`.
3. Return to Gust and try [clips](import-motion.md) `01` and `42`. Studio reads these from animation channels in the model itself. It transfers supported rotation tracks with a root. For rotation issues, check the [bone map](import-bones.md).

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `3D/Unit/0007/Model.PSSG#1654` | 59 | `42` · 20 · 24 |

## Find 28 sections and a voice line

Open `3D/Dungeon/0100/0001/Model01.PSSG#209` and click [Whole map](import-maps.md). The sample project has 25 consecutive sections `0001`–`0025` plus `0101`, `0102` and `0200`.

In [Audio and video](import-media.md), find `radio/20010101.ahx`. Listen and check the imported extension. AHX stays in its original format. For a movie container example, find `logo_if.sfd`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 8 profiles and 12 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Vert, `#3` Noire, `#4` Blanc |
| Base | `#5` Compa, `#6` IF, `#7` Gust, `#8` Nisa |

## Why the Gust entry looks like Noire

Compare `#3` and `#7` in base form at the same rotation. In the tested `BLUS30701` copy the second model resembles Noire without her weapon. A similar pair is `#4` and `#8`. Both the character table and the Studio labels show distinct names.

| Entries | Textures in `obj_chara.cpk` | File check |
|---|---|---|
| Noire / Gust | `0003/Tex.PSSG#1598` and `0007/Tex.PSSG#1658` | Identical bytes. Models `#1593` and `#1654` differ. |
| Blanc / Nisa | `0004/Tex.PSSG#1617` and `0008/Tex.PSSG#1671` | Identical textures. Models `#1612` and `#1667` differ. |

The paths in the table start with `3D/Unit/`. Check your own copy before sending a character to the wizard. For a separate comparison, select IF `#6`, open `3D/Unit/0006/Model.PSSG#1642` and check `Tex.PSSG#1647`. The name alone cannot establish appearance or the presence of extra assets in a different edition.
