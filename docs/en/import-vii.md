# Megadimension Neptunia VII · PC

VII has four characters with a base form, HDD and NEXT. Each transformation stage can have its own clip. Start with Vert to see how both the model and archive change.

## Connect the game

In [settings](import-start.md), select the root with `Steam_appid.txt` containing `460120` and `CONTENTS/GAME00000.pac`. Model archives live under `CONTENTS`. The scanner looks under `DLC` for add-ons. VII uses its own directory and table structure.

## Check Vert in three forms

1. Select `#4` and open the base form. Confirm `model/chara/031/002.ism2`. The default set includes Princess Dress, Princess Ribbon and Pike.
2. Select [weapon](import-sets.md) `#2302` Javelin and compare it with Pike `#2301` in **Model · 3D**. Changing the form resets the equipment selection.
3. Switch to HDD and NEXT. Check folders `331` and `333` in `GAME00002.pac`. Clip `002` appears in all three lists. Preview it for each form before assigning [combat moves](import-combat.md).
4. If you want the selected weapon, set it again on the base form before entering the wizard. Check the NEXT transitions in the project.

| Form | Full ID | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `460120/CONTENTS/GAME00001.pac#5747` | 30 | `002` · 60 · 30 |
| HDD | `460120/CONTENTS/GAME00002.pac#365` | 44 | `002` · 65 · 30 |
| NEXT | `460120/CONTENTS/GAME00002.pac#437` | 32 | `002` · 65 · 30 |

## Inspect a map or song

In [map import](import-maps.md), find `model/map/0100/001/col_ground.ism2`. The sections are `001`, `002`, `003`, `004` and `100`. Three `lambert1` references lacked textures in the sample project. Check the report even when the map opens successfully.

For song titles, open `database_en/dbgallery.gbin` in the [table viewer](import-gallery.md). Find the tracks in [sound banks](import-media.md) under `CONTENTS/SOUND`. To contrast a short recording with music, try the 3.92-second entry `460120/CONTENTS/SOUND/JP_EVENT.xwb#4148`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 16 profiles and 29 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD + NEXT | `#1` Neptune, `#2` Noire, `#3` Blanc, `#4` Vert |
| Base + HDD | `#5` Nepgear, `#6` Uni, `#7` Rom, `#8` Ram, `#11` Uzume Tennouboshi |
| Base | `#9` IF, `#10` Compa, `#12` Neptune, `#13` S-Sha, `#14` B-Sha, `#15` C-Sha, `#16` K-Sha |
