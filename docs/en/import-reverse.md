# Neptunia ReVerse · PS5

ReVerse includes profiles with identical names and different IDs. Select the intended roster entry first and check its model path in `GAME2.cpk`. RED is a convenient single-form example.

## Check the edition and version

In [settings](import-start.md), select the game root or its parent. Studio looks for `sce_sys/param.json` with `titleId` equal to `PPSA02721` and `CONTENTS/GAME2.cpk`. When reading the game it checks that `contentVersion` is `01.000.000`. If there are multiple matching folders, select the specific root.

Keep the associated archives `GAME.cpk`, `GAME2.cpk`, `MOVIE.cpk`, `SOUND.cpk` and `SYSTEM.cpk` in `CONTENTS`. Geometry alone is insufficient for character tables, items and portraits.

## Check RED

1. Choose **Select character… → #24 · RED → Base**. Find `PPSA02721/GAME2.cpk/MODEL/CHARA/261/002.ism2#16104`. In the [browser](import-browser.md) the row number is `9779`, while the entry inside `GAME2.cpk` has number `16104`.
2. Under **Outfit**, choose Benizakura `#5571`. Under **Accessory**, choose Hairpiece R `#5591`. Click **Model · 3D**. In the tested version RED has one option in each of these lists. **Weapon** is disabled because her profile has no separate weapon model to select.
3. Choose **Motion → 107 → ▶ Preview**. Pause to check the hands. For [playback on the model](import-motion.md), also set the PC SvS folder in settings. This edition supports [manual bone mapping](import-bones.md).

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `MODEL/CHARA/261/002.ism2#16104` | 52 | `107` · 35 · 30 |

## Open a motion from a different Neptune outfit

1. Select **#1 · Neptune → Base**. Parka One-Piece `#2801` uses the model in `MODEL/CHARA/005/` and has 73 clips. The list has no `207`.
2. Change the [outfit](import-sets.md) to Jersey Dress `#2803`. It uses `MODEL/CHARA/001/002.ism2#1543`. Motion `207` is now available. For this test choose Black D-Clips `#3002` and Bamboo Sword `#2002`.
3. Select **Motion → 207 → ▶ Preview**. The preview produced 56 frames at 30 fps and 52 mapped tracks. If you select Parka One-Piece again, the motion resets to **SvS** because `207` is absent from that list.
4. To start from the file, find `MODEL/CHARA/001/MOTION/207.cl3#1582`. Click **Find skeleton**, choose Neptune `#1` with Jersey Dress and click **▶ Preview**. Use **Motion tracks** to inspect the 100 source tracks and 500 channels.

Neptune also has profile `#31` with the same model folders. The two Falcom profiles use different folders. For `#13` it is `171` and for `#30` it is `161`. Keep the profile number with the full file ID.

## Compare tables and textures

1. Click **View data** on `database/stItem.gbin#212`. The [table](import-data.md) has 2,389 rows. Find `#2803` inside it and confirm the name Jersey Dress. The `database_arrange` folder holds a different item table with 2,695 rows.
2. Compare `database/stQuest.gbin#295` and `database/stquest10.gbin#296`. The first has 179 rows and the second has 13. Enter `#1003` in the second to find Proof of the Wild.
3. For an environment cube map, find `map/environment/0300/cube.tid#726` and click **Image**. Switch from `+X` to `−Z`. This file has six faces of 512 × 512 each.
4. For comparison, open `MODEL/DUNGEON/MAP/2200/TEXTURE/m22_graas01_c.tid`. The spelling is `graas`. Its list has four levels of detail. Switching from **Mip 0** to **Mip 1** reduces the size from 1,024 × 1,024 to 512 × 512.

## Map, voice and video

For a [map](import-maps.md), find `MODEL/DUNGEON/MAP/0300/001/col_ground.ism2` and click **Whole map**. The sample project has two sections, `001` and `003`, with 15 objects each.

For a [voice line](import-media.md), find `VOICE/EVENT/80206015.hca#8538`. Click **Show in media library → Preview**. Press `Alt+←` to return to the row in `SOUND.cpk`. For a movie, try `MOVIE/EN/game_event_001.usm`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 25 profiles and 35 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#8` Uni, `#9` Rom, `#10` Ram, `#22` Uzume Tennouboshi, `#31` Neptune |
| Base | `#11` IF, `#12` Compa, `#13` Falcom, `#14` MAGES., `#15` CyberConnect2, `#16` Broccoli, `#17` MarvelousAQL, `#18` Tekken, `#24` RED, `#25` Cave, `#26` 5pb., `#27` Kei Jinguji, `#28` Mina Nishizawa, `#29` Chika Hakozaki, `#30` Falcom |
