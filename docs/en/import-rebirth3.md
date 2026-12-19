# Hyperdimension Neptunia Re;Birth3: V Generation · PC

All ten characters in the tested Re;Birth3 copy have two forms. Choose Peashy to compare equipment. Check her costume and gloves separately, then switch to HDD for its own parts and clip list.

## Connect the game

In [settings](import-start.md), select the folder with `Steam_appid.txt` containing `353270` and `data/GAME200000.pac`. Base archives live in `data` and add-ons in `DLC`. Start with **Base game** for files with duplicate names.

## Compare Peashy’s forms

1. In **Select character…**, choose `#7`. Check the base model under `model/chara/251/` and HDD under `model/chara/314/`. Both use a body file named `002.ism2`.
2. In **Model · 3D**, inspect the default Mr. Bee, Bomb Bon Bon and Cat Gloves set. Compare it with HDD and the Base Core groups.
3. Look up `#1237`, Paw Gloves, in [Items](import-items.md). Choose them in the weapon selector. In [motion preview](import-motion.md), try `203` for the base form and inspect both hands.
4. Open HDD's own clip list. Try `216`. Check the content of a clip before reusing its number on another form.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `353270/data/GAME200000.pac#7039` | 67 | `203` · 17 · 30 |
| HDD | `353270/data/GAME200000.pac#8237` | 76 | `216` · 15 · 30 |

## Compare with related editions

The [gallery](import-gallery.md) thumbnail `gallery/thum/014.tid` has twice the width and height of its counterpart in Re;Birth2. The [sound bank](import-media.md) entry `353270/data/SOUND.xwb#10258` is a short 3.02-second mono recording.

When [importing a map](import-maps.md) from `model/dungeon/map/0300/001/col_ground.ism2`, expect sections `001`, `002` and `003`. The same code appears in [Victory on PS3](import-victory.md). Geometry and materials can differ.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 20 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Plutia, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#7` Peashy, `#8` Uni, `#9` Rom, `#10` Ram |
