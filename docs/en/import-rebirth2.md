# Hyperdimension Neptunia Re;Birth2: Sisters Generation · PC

Re;Birth2 lets you follow a single character from the item table to a movement and voice line. Uni's base and HDD models live in different folders, while the same entry number can occur in several archives.

## Connect the game

In [settings](import-start.md), select the folder with `Steam_appid.txt` containing `351710` and `data/GAME200000.pac`. Keep the original directories under `DLC` for add-on items. The steps below work with base resources.

## Find Uni’s equipment

1. Select `#8`. The base form uses `model/chara/051/002.ism2` and HDD uses `model/chara/310/002.ism2`. Paste the full IDs into the browser one at a time.
2. Compare the [models](import-models.md) with the raw file. The base set includes Mystique Black, Black Circle and Rifle. HDD adds the Cradle parts.
3. In [Items](import-items.md), look up `#1124` and compare the weapon path with `#1123`. Set Heavy Revolver in [equipment](import-sets.md) to carry your selection forward.
4. Select the base form and [clip](import-motion.md) `103`. In 3D, check the rifle's movement relative to the hand. Return to **SvS** if you only want the appearance.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `351710/data/GAME200000.pac#2694` | 45 | `103` · 20 · 30 |
| HDD | `351710/data/GAME200000.pac#9751` | 42 | `201` · 120 · 30 |

## Check related data

- Find Blue Sonic in the [skill table](import-data.md) and compare the row number with `skill/06107/main.cl3`. A command in the archive does not add a skill to the new character.
- For [Uni’s audio tracks](import-media.md), open `model/chara/051/sound/004.acb` in the regular list. For music and other long recordings, switch to **Sound banks**.
- For a [map](import-maps.md), use `model/dungeon/map/0200/001/col_ground.ism2`. It has four sections, `001`, `002`, `004` and `005`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 22 profiles and 30 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#3` Noire, `#4` Blanc, `#5` Vert, `#6` Nepgear, `#8` Uni, `#9` Rom, `#10` Ram |
| Base | `#11` IF, `#12` Compa, `#13` Falcom, `#15` Cyberconnect2, `#16` Broccoli, `#17` MarvelousAQL, `#18` Tekken, `#19` Histoire, `#20` Red, `#21` Cave, `#22` 5pb., `#23` Kei Jinguji, `#24` Mina Nishizawa, `#25` Chika Hakozaki |
