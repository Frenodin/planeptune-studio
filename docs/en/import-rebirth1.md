# Hyperdimension Neptunia Re;Birth1 · PC

MAGES. is a useful first project in the PC edition of Re;Birth1. Her profile has a single form and the default set shows how different tables link a model, costume, accessory and weapon.

## Connect the game

In [import settings](import-start.md), select the folder with `Steam_appid.txt` containing `282900` and `data/GAME200000.pac`. Keep the original `DLC` directory alongside it if you use add-ons. The 2010 PS3 game has a [separate source](import-ps3.md).

## Assemble the MAGES. set

1. Enter the full ID below. Confirm `model/chara/191/002.ism2`. Use **View in 3D** for the individual file.
2. Select character `#14` and click **Model · 3D**. Check for Magic Uniform, Magic Academy Hat and Mage Staff in the default set.
3. Open [Items](import-items.md) and find `#3571`, Mayushii Hat. Return to the character, change the accessory in the [equipment list](import-sets.md) and compare it with `#3570`. Check for clipping against the hair as the head turns.
4. Choose `101` to test [motion](import-motion.md). This source provides no separate HDD form for MAGES. Check the prototype settings in the wizard if the mod needs a transformation.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `282900/data/GAME200000.pac#8117` | 41 | `101` · 35 · 30 |

## Other resources

- For a [map](import-maps.md), find `model/dungeon/map/0300/001/col_ground.ism2`. **Whole map** collects sections `001` and `003`. A gap at `002` is valid.
- For [audio](import-media.md), open **Audio and video** and enter `282900/data/SOUND.xwb#5541`. In the tested copy this is a single channel lasting 3.72 seconds.
- For the [gallery](import-gallery.md), compare `database/stgallery.gbin` in `data/SYSTEM00000.pac` with thumbnails in `data/GAME00000.pac`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 16 profiles and 24 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#8` Uni, `#9` Rom, `#10` Ram |
| Base | `#11` IF, `#12` Compa, `#13` Falcom, `#14` MAGES., `#15` CyberConnect2, `#16` Broccoli, `#17` MarvelousAQL, `#18` Tekken |
