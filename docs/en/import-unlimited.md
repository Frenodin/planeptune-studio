# Hyperdimension Neptunia Unlimited · Switch

Unlimited stores the model, expressions and animations separately. Use Ciel to match three bundles belonging to one character and identify the version that supplied each form.

## Check RomFS and update layers

In [settings](import-start.md), select the RomFS root for game `01005A901EE3E000`. The initial check looks in `Data/StreamingAssets/aa/Switch` for `chara_c0100__qual_low_assets_all.bundle`, `chara_c0190__qual_low_assets_all.bundle` and `database_dbcharaplayer__qual_high_assets_all.bundle`. Reading also requires `database_strdatabase__qual_high_assets_all.bundle` and `interface_icon_charabustshot__qual_high_assets_all.bundle`.

The version comes from `Data/StreamingAssets/MASTER_VERSION`. If this file is absent, Studio assumes `1.00`. Supported versions run from `1.00` through `1.03`. For `1.03`, the `aa` folder must include the base `Switch` and all three nonempty directories `Switch101`, `Switch102` and `Switch103`. Studio uses the latest available version of each entry. The archive column identifies the layer that supplied that bundle.

## Inspect Ciel’s bundles

1. Select `#3`. In the tested 1.03 version the base body came from `Switch` and HDD from `Switch101`. Look for `qual_low` for the model.
2. Find `chara_c0300__qual_high_assets_all.bundle` and click [View expressions](import-data.md). The table has 26 rows. A bundle marked `high` does not necessarily contain another body mesh.
3. Find `chara_c0300_anim_base__qual_high_assets_all.bundle`. In the [motion panel](import-motion.md), check `10021_DG_StnbyMotion_Start_C0300` and the corresponding clip `10021_DG_StnbyMotion_Start_C0390` on HDD. The list reads `anim_base`. Neighboring `anim_event` and `anim_exedrive` bundles do not guarantee that their clips are selectable.

| Form | Bundle name | Listed clips |
|---|---|---:|
| Base | `chara_c0300__qual_low_assets_all.bundle` | 163 |
| HDD | `chara_c0390__qual_low_assets_all.bundle` | 153 |

## What you can transfer

Ciel supplies models and motions. [Growth](import-combat.md) transfer is available for `#1` and `#11`–`#17`. For example, Uni `#15` corresponds to SvS prototype `#6`. Check the skipped skills even if all 99 levels were read.

For a [map](import-maps.md), enter `map_1600_010__qual_low_scenes_all.bundle`. Expect sections `010` and `910`. For a [skill demonstration movie](import-media.md), find `Skill_Description_03041.usm` in `MOVIE_000.CPK`. You can preview and save the movie independently of the combat action.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 12 profiles and 24 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Rouge, `#3` Ciel, `#4` Anna, `#5` Lott, `#11` Noire, `#12` Blanc, `#13` Vert, `#14` Nepgear, `#15` Uni, `#16` Rom, `#17` Ram |
