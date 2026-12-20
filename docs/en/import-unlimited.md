# Hyperdimension Neptunia Unlimited · Switch

Unlimited stores the model, expressions and animations separately. Use Ciel to match three bundles belonging to one character and identify the version that supplied each form.

*These examples were checked with game version 1.03 while preparing Planeptune Studio 0.1 Beta.2. The editor release is still in development. If your entry numbers differ, search by bundle name and check the archive column.*

## Check RomFS and update layers

In [settings](import-start.md), select the RomFS root for game `01005A901EE3E000`. The initial check looks in `Data/StreamingAssets/aa/Switch` for `chara_c0100__qual_low_assets_all.bundle`, `chara_c0190__qual_low_assets_all.bundle` and `database_dbcharaplayer__qual_high_assets_all.bundle`. Reading also requires `database_strdatabase__qual_high_assets_all.bundle` and `interface_icon_charabustshot__qual_high_assets_all.bundle`.

The version comes from `Data/StreamingAssets/MASTER_VERSION`. If this file is absent, Studio assumes `1.00`. Supported versions run from `1.00` through `1.03`. For `1.03`, the `aa` folder must include the base `Switch` and all three nonempty directories `Switch101`, `Switch102` and `Switch103`. Studio uses the latest available version of each entry. The archive column identifies the layer that supplied that bundle.

## Inspect Ciel’s bundles

1. Click **Select character…** and choose Ciel, profile `#3`. Open the two models in the table below in the [file browser](import-browser.md). Check the archive column. In version 1.03 the base body comes from `Switch` and the HDD body from `Switch101`.
2. Find `#1626`, `chara_c0300__qual_high_assets_all.bundle`, and click [View expressions](import-data.md). For HDD, open `#1633`. Both tables have 26 rows. Some expressions have no name in the source files.
3. Find `#1628`, `chara_c0300_anim_base__qual_high_assets_all.bundle`. Click **Browse package**, select `AnimationClip` and enter `10021_DG_StnbyMotion_Start_C0300`. For HDD, find `10021_DG_StnbyMotion_Start_C0390` in bundle `#1635`. The [character’s motion list](import-motion.md) uses `anim_base`. You can explore `anim_event` separately.

| Form | Bundle name | Listed clips |
|---|---|---:|
| Base | `#1627` · `chara_c0300__qual_low_assets_all.bundle` | 163 |
| HDD | `#1634` · `chara_c0390__qual_low_assets_all.bundle` | 153 |

## What you can transfer

Ciel supplies models and motions. [Growth](import-combat.md) transfer is available for `#1` and `#11`–`#17`. For example, Uni `#15` corresponds to SvS prototype `#6`. Check the skipped skills even if all 99 levels were read.

For a [map](import-maps.md), start with `#5209`, `map_1600_010__qual_low_scenes_all.bundle`. Expect sections `010` and `910`. For a [skill demonstration movie](import-media.md), find `Skill_Description_03041.usm` in `MOVIE_000.CPK`, entry `#156`. You can preview and save the movie independently of the combat action.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 12 profiles and 24 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Rouge, `#3` Ciel, `#4` Anna, `#5` Lott, `#11` Noire, `#12` Blanc, `#13` Vert, `#14` Nepgear, `#15` Uni, `#16` Rom, `#17` Ram |

## Preview a motion from another bundle

1. Select `#1592`, `chara_c0100__qual_low_assets_all.bundle`. Click **Browse package**. Choose the `PrefabVariant` type, then `C0100_001`. This is the assembled model with its parts in their original positions. Click **Use for motion**.
2. Return to the browser and click **Browse package** for `#1593`, `chara_c0100_anim_base__qual_high_assets_all.bundle`. Choose `AnimationClip` and enter `20021_BT_Run_Loop_C0100`.
3. Click **Motion tracks**. This run cycle has 31 frames and 284 channels. Choose a position or rotation channel, click different points on the plot and compare the values. Click **On model** to see how the pose changes. The tested motion affected 86 nodes on this model.

To play `Humanoid` motions, Studio needs its animation player and the avatar template from an installed PC copy of Sisters VS Sisters. The clip bundle alone is enough for the plot. In `#1697`, select `70001_Scenario00010_Cut01_C1290`. Its 8,701 frames and 346 channels exceed the 3,601-frame limit for on-model `Humanoid` playback. You can inspect the full clip on the plot.

## Find the fountain and check the water material

1. Enter `#5213`, `map_1600_deps__qual_high_assets_all.bundle`, and click **Browse package**. Choose `PrefabVariant`. This bundle has 214 variants.
2. Enter `fountain` or `#93` in **Name or #ID**. The number 93 applies within this bundle’s variant list. Click **View in 3D**.
3. Click a surface or choose **Inspect materials**. The fountain’s original `_WaterColor` parameter supplies the water color. A separate color image is optional here. Water remains still in the static preview.

For a regular texture, open bundle `#107`, select `Texture2D`, then `001_acce_e` and **View texture**. The 128 × 128 image has eight mip levels. To compare an assembled accessory and a single part, open `#311` and find `A1044` and `A1044_L_hip` under `PrefabVariant`.

## Trace the source of a map’s geometry

Select a scene bundle in the browser and click **Whole map**. Once the `.svsworld` project opens, choose a section and the **Map objects** layer. Click **View section in 3D**, then compare it with **World collision**.

| Entry | What to check |
|---|---|
| `#5253` · `1900/040` | The `HIGH` version has collision data and a reference to an unavailable scene. The geometry comes from `#5255`, the `LOW` version of the same map and section. |
| `#5284` · `2000/920` | Studio adds collision data from `#5286` and keeps a single copy of the model. |
| `#5311` · `5000/010` | The original scene has four sky objects and no separate ground surface. Studio generates a fallback layer for inspection. |
| `#5455` · `map_locator_scene_00009990` | This standalone layout has 19 objects and 66 markers. Entry `#5615` only has data available through **View nodes**. |

The checks covered 76 main sections and 33 linked scenes. Seven of the linked scenes came from earlier bundle versions. Keep the available update folders together with the base `Switch` folder.

## Tell a silent movie from a sound bank

In **Audio and video**, open `Skill_Description_03041.usm` and click **Preview**. The original contains 76 frames and no soundtrack. Of the 470 movies checked in this game, 468 are silent in the source files. For comparison, choose `#55` or `#56` in `MOVIE_000.CPK`. Both have audio.

To try a separate sound, enter `EF_SE_001022.acb`. This bank in `effect_se__qual_high_assets_all.bundle` has 25 tracks with the same label. Choose by number and click **Preview** again after changing tracks. In the tested copy, Unity bundles supply 109 additional banks with 443 tracks.
