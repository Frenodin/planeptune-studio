# MegaTagmension Blanc + Neptune VS Zombies · PC

MegaTagmension has 14 two-form profiles. Each character number has its own folder for body, head and weapon files. Uzume uses number `12`.

## Connect the game

In [settings](import-start.md), choose the folder with `MegaTagmension Blanc.exe`. Inside `data`, Studio checks `Fnames/CharaP.fnm`, `chara/00/n00Cos02_00.cat`, `chara/00/g00Pro00_00.cat` and `ui/comtex.cat`. The import browser displays paths relative to `data`.

## Compare Uzume’s sets

1. Select `#12` and find the base body file below. Its name contains `Cos02`. The HDD costume uses `Cos00`.
2. Check [related parts](import-links.md) for the base form. Look for the head and hair in `chara/12/n12head00_00.cat` and the weapon in `chara/12/n12Wep00_00.cat`.
3. Click **Model · 3D** and switch forms. For HDD, inspect how `g12head00_00` and `g12Wep00_00` fit together.
4. Compare [clip](import-motion.md) `032` in both forms. The `motion/n12_mot.cat` and `motion/g12_mot.cat` containers provide different clip counts. Check the desired number in each list.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `chara/12/n12Cos02_00.cat/body.tmd0#0` | 33 | `032` · 121 · 60 |
| HDD | `chara/12/g12Cos00_00.cat/body.tmd0#0` | 31 | `032` · 181 · 60 |

## Split one map into two sections

In the regular list, select `bg/bg00_00.cat/data#0` and click [Whole map](import-maps.md). Expect sections `00` and `01`. In [Action Unleashed](import-action-u.md), the identical path leads to a map with one section.

For [media](import-media.md), enter `MegaTag/data/sound/en/n00en.wwb#42` or `Opening.wmv`. To locate gallery interface assets, return to **All files** and find `ui/gallery_ui.cat/data#0`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 14 profiles and 28 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#0` Neptune, `#1` Noire, `#2` Blanc, `#3` Vert, `#4` Nepgear, `#5` Uni, `#6` Rom, `#7` Ram, `#8` Dengekiko, `#9` Famitsu, `#10` Plutia, `#11` Peashy, `#12` Uzume, `#13` Tamsoft |
