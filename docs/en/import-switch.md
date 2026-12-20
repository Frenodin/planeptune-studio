# Neptunia Sisters VS Sisters · Switch

SvS on Switch is a separate source for a PC mod. The settings label mentions NSZ, and the check also accepts a prepared RomFS folder for base version v0. Search by Unity bundle name to compare Rom’s forms.

*These examples were checked while preparing Planeptune Studio 0.1 Beta.2. The release is still in development. Entry numbers can differ in another RomFS copy. Check the bundle name before opening it.*

## Select the source folder

In [settings](import-start.md), choose **Neptunia Sisters VS Sisters · Switch · NSZ**. There are two supported options.

- A RomFS root must contain `Data/StreamingAssets/aa/Switch/database_object_assets_all.bundle`. Reading also requires character bundles and `interfacecharastatus_assets_all.bundle`. Studio checks the data against the v0 base release. Individual profiles may be missing in an incomplete set.
- For a supported NSZ copy, select a folder with one matching `*0100A9001C042000*.nsz` file directly inside it or one level down. The filename check is the first step. Studio then checks the actual edition when reading it.

[Unlimited](import-unlimited.md) uses a separate settings entry. Paths such as `chara_c0100__qual_low` belong to that other naming scheme.

## Compare Rom’s forms

1. Click **Select character…** and choose Rom, profile `#7`. Search for the two bundles below in turn. In the tested [file browser](import-browser.md) these are entries `#312` and `#313`.
2. Click **Model · 3D** and check both forms. The index lists each entire bundle. For [motion](import-motion.md), Studio reads clips with a numeric prefix inside the corresponding model bundle.
3. To transfer [stats and growth](import-combat.md), enable the checkbox before configuring the move set. Profiles `#1`–`#8` offer this feature. Maho `#11` offers two models without the growth checkbox.

| Form | Bundle name |
|---|---|
| Base | `chara_quality_low_c0700_assets_all.bundle` |
| HDD | `chara_quality_low_c0710_assets_all.bundle` |

## Check a map and a movie scene

1. Enter `#1962` and look for `high_map_1500_910_finalizescene_scenes_all.bundle`. Click [Whole map](import-maps.md). You can also start from `#2160`, `low_map_1500_010_finalizescene_scenes_all.bundle`.
2. Both starting points give you eight sections of map `1500`. This edition stores `010`, `020`, `030` and `040` at `LOW` quality and `910`, `920`, `930` and `940` at `HIGH`. Studio selects the quality for each section independently. Similarly named `locator_assets_all` bundles contain placement data. Start the import from a scene bundle.
3. For a shorter test, open `#2068`, map `1110`. It has just two sections, `010` and `020`. In the `.svsworld` project, choose **Map objects** and click **View section in 3D**. Compare **World collision** and **Camera collision**. The tested map has 93 objects and 12 placement markers.

In [Audio and video](import-media.md), look for `EV00040190_EN.usm` in `MOVIE.CPK`, entry `#1`. Compare it with `EV00040190_JP.usm`, entry `#3`. These are separate movies with one soundtrack each. Search `EVENT.CPK` for voice lines.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 12 profiles and 21 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Noire, `#3` Blanc, `#4` Vert, `#5` Nepgear, `#6` Uni, `#7` Rom, `#8` Ram, `#11` Maho |
| Base | `#9` Shanghai Alice, `#10` Higurashi, `#12` Anri |

## Open a model and a clip from the same bundle

1. Return to **All files**. Find `#294`, `chara_quality_low_c0100_assets_all.bundle`, and click **Browse package**. Choose `PrefabVariant` in the type list. These are assembled models with their parts in the original relative positions.
2. Select `C0100_001` and click **Use for motion**. The check mark confirms your choice. Click **View in 3D** to inspect the model before playback.
3. Return to the type list in the same bundle. Choose `AnimationClip`. Enter `20021_BT_Run_Loop_C0100` in **Name or #ID** and click **Motion tracks**. This run cycle has 31 frames and 246 channels. Click the plot to compare values at the start and midpoint.
4. Click **On model**. A `Humanoid` motion needs Studio’s animation player and the avatar template from an installed PC copy of Sisters VS Sisters. The Switch bundle alone is enough to inspect the plot.

For another tested pair, open bundle `#320`. Select model `C5001_001`, click **Use for motion** again and find clip `10172_DG_Run_Loop_C5204`. It has 52 frames. The tracks fit the model despite the different numbers in their names. Bundle `#401` contains a `C9000` node and clips with no model geometry.

## Find a ladder, an icon and an original texture

| Where to look | What to select | What to check |
|---|---|---|
| `#1818` · bundle with `gimmickladder` in its name | **View data** → **Prefab variant** → **Open 3D** | Inspect the shape of the ladder in `gobj001_gimmickladder_0000`. In-game interaction requires separate setup. |
| `#2193` · `model_icon_assets_all.bundle` | **Browse package** → `PrefabVariant` → `Icon_Accessory` | There are six variants. Choose one by name and click **View in 3D**. |
| `#24` · `attach_a0001_assets_all.bundle` | **Browse package** → `Texture2D` → `003_acce_s1` | Click **View texture**. The 512 × 512 image has ten mip levels. |

To find an image from the model itself, click its surface in 3D or choose **Inspect materials**. Studio uses a neutral color for a part with no material reference.

## Inspect a catalog and open a sound bank

To check the contents of the installation, find `#2466`, `Data/StreamingAssets/aa/catalog.json`, and click **View data**. This catalog connects addresses to bundles and their dependencies. For `#0`, `global-metadata.dat`, click **Browse package**, select `Assembly` and find `Assembly-CSharp`. The tested edition lists 80 assemblies. You can read names and declaration details. The editor does not run game code.

In **Audio and video**, find `Event00040190.acb` in `event_scenario_00040190_assets_all.bundle`. Click **Preview** and choose a track. This bank has 53. Click **Preview** again after changing tracks. The Unity bundles add 446 banks with 714 tracks to the media library.

The checks covered 75 main map sections and plots for all 7,218 clips. Fourteen clips have no motion keys. Their duration and event information remain available. On-model playback was tested with selected compatible pairs.
