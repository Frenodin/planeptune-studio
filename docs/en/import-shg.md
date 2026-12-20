# Superdimension Neptune VS Sega Hard Girls · PC

A single model path in Sega Hard Girls can appear in two base archives. Use the full ID to return to the exact copy you inspected. Choose Mega Drive for a first comparison.

## Connect the game

In [settings](import-start.md), choose the folder with `Steam_appid.txt` containing `571530` and `data/GAME200000.pac`. Add-ons can live under `DLC_EN`, `DLC_JP` and `DLC_CN`. If a table appears more than once, check both the base archive and the language directory for the add-on.

## Compare two addresses for Mega Drive

1. Enter `model/chara/031/002.ism2`. Clear any individual archive selection. The tested index has two rows. Use **View in 3D** on each one and keep the ID of the entry you choose.
2. In **Select character…**, choose `#7`. Inspect the Mega Drive Coat and VSS Book Cover set. To test the [weapon selector](import-sets.md), compare `#1183` and `#1185` VSS Book Cover +1. The accessory list can be empty for this profile.
3. Preview [clip](import-motion.md) `101`. Both rows refer to a single base form. The clip counts in the table repeat the same profile list. Mega Drive has no separate HDD form here.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `571530/data/GAME200000.pac#1315` | 46 | `101` · 30 · 30 |
| Base | `571530/data/GAME200001.pac#3277` | 46 | `101` · 30 · 30 |

## Maps, sound and tables

- For a [map](import-maps.md), select `model/dungeon/map/0300/001/col_ground.ism2`. The five sections run from `001` through `005`.
- For an [audio track](import-media.md), use **Audio and video** and `571530/data/SND/JP_EVENT.xwb#2959`. Expect 2.99 seconds.
- To verify the language, find `database/stgallery.gbin`. The base English [gallery table](import-gallery.md) has 45 entries. Row `5` reads `History Destroyed`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 14 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#2` Neptune, `#3` Plutia, `#4` Nepgear, `#5` Uzume |
| Base | `#1` IF, `#6` Segami, `#7` Mega Drive, `#8` Sega Saturn, `#9` Game Gear, `#10` Dreamcast |
