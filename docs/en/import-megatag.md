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

## Find an attack and watch the enemy perform it

1. In **All files**, find `enemy0/en00_mot.cat/9#1` (entry 7733 in the tested copy). Click **View data** and enter `en00_atk_01` in the table search.
2. Select the **Motion** row and click **Open tracks**. The link leads to `enemy0/en00_mot.cat/2#0` (7725). In [Action Unleashed](import-action-u.md) the path for the same attack ends in `2#5`.
3. The clip has 14 channels and 111 frames. Select a channel, click the graph and choose **On model** to watch the enemy move.

When there is no link, inspect the entry itself. For example, **View data** on `motion/n00_mot.cat/2#72` (10271) shows the name `pl_ncom_riri` and the field `keys = 0`. This entry has no keyframes. In the behaviour rules for `enemy3/en30_mot.cat/9#2` (8260), the `missing` field identifies target 5 as absent.

## Trace an effect to its model and texture

1. Open the data for `sfx/effect_en33.cat/9#25` (11661). The `emd_circle00` entry links to a shared model. Click the arrow to `sfx/effect_act.cat/9#113`, then **View in 3D**.
2. Find `sfx/effect_en33.cat/9#44` (11680). Click **View data**, select `eff_tex_circle00` with ID `#0` and click **Open image**. The `source` field identifies the archive supplying the texture.
3. Click **Motion tracks** for `sfx/effect_act.cat/9#0` (11474). There are 38 channels. At 50% you are halfway through the effect. The graph draws straight lines between keys. The data viewer shows the original curve parameters.
4. To see the opacity change, select `ui/adveff_ui.cat/6#2` (13509) and choose **Motion tracks → On model**. The `K_EFF_02_ON` clip lasts 121 frames.

## Inspect Uzume’s portrait and menu elements

| Entry | What to check |
|---|---|
| `adv/c12/n12_00.cat/9#0` · 296 | In the **Image** window, select **Image 1** for the portrait or **Image 2** for the sheet of parts. Individual regions follow. The tested copy contains 19 such portraits with no motion clips. |
| `bootstrap/main_font.cat/9#2` · 6002 | Click **View data**, type `#33` in the table search and click **Open glyph**. This is the Latin letter `A` (`U+0041`) in a 64 × 64 cell. The 29 button icons are in `bootstrap/main_font.cat/9#3`. |
| `touch/TouchUiRectData.cat/data#0` · 13312 | Open the data and find `top_story`. Its touch area starts at (22, 120) and measures 400 × 124. |
| `ui/shop/shop_ui.cat/9#0` · 14946 | Search for `#6` in the [data viewer](import-data.md). For `Caliburn`, the `buy` field gives a price of 12,500. |
| `sound/en/n00en.wsb` · 13220 | Open the data to check sound names, then click **Show in media library**. The audio is in the paired `sound/en/n00en.wwb`. |

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 14 profiles and 28 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#0` Neptune, `#1` Noire, `#2` Blanc, `#3` Vert, `#4` Nepgear, `#5` Uni, `#6` Rom, `#7` Ram, `#8` Dengekiko, `#9` Famitsu, `#10` Plutia, `#11` Peashy, `#12` Uzume, `#13` Tamsoft |
