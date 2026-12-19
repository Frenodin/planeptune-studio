# Neptunia ReVerse · PS5

ReVerse includes profiles with identical names and different IDs. Select the intended roster entry first and check its model path in `GAME2.cpk`. RED is a convenient single-form example.

## Check the edition and version

In [settings](import-start.md), select the game root or its parent. Studio looks for `sce_sys/param.json` with `titleId` equal to `PPSA02721` and `CONTENTS/GAME2.cpk`. When reading the game it checks that `contentVersion` is `01.000.000`. If there are multiple matching folders, select the specific root.

Keep the associated archives `GAME.cpk`, `GAME2.cpk`, `MOVIE.cpk`, `SOUND.cpk` and `SYSTEM.cpk` in `CONTENTS`. Geometry alone is insufficient for character tables, items and portraits.

## Check RED

1. Select `#24`. Check for `MODEL/CHARA/261/` in the path. In the tested index, the row number is `9779` and the entry inside `GAME2.cpk` is `16104`.
2. Open **Model · 3D** and check for Benizakura and Hairpiece R. Some other ISM2 files contain utility nodes. Use [data view](import-data.md) for those when available.
3. Choose [motion](import-motion.md) `107` and match it with `MODEL/CHARA/261/MOTION/107.cl3#16132`. Check the face and hand positions. This edition supports [manual bone mapping](import-bones.md).

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `MODEL/CHARA/261/002.ism2#16104` | 52 | `107` · 35 · 30 |

## Other resources

The two Falcom profiles use numbers `#13` and `#30`. Neptune also has `#1` and `#31`. To return to a selection, keep the source character ID and [full model address](import-browser.md).

The files `database/stQuest.gbin#295` and `database/stquest10.gbin#296` are separate tables. For a [map](import-maps.md), find `MODEL/DUNGEON/MAP/0300/001/col_ground.ism2`. The project includes sections `001` and `003`. For a [movie](import-media.md), search for `MOVIE/EN/game_event_001.usm`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 25 profiles and 35 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#8` Uni, `#9` Rom, `#10` Ram, `#22` Uzume Tennouboshi, `#31` Neptune |
| Base | `#11` IF, `#12` Compa, `#13` Falcom, `#14` MAGES., `#15` CyberConnect2, `#16` Broccoli, `#17` MarvelousAQL, `#18` Tekken, `#24` RED, `#25` Cave, `#26` 5pb., `#27` Kei Jinguji, `#28` Mina Nishizawa, `#29` Chika Hakozaki, `#30` Falcom |
