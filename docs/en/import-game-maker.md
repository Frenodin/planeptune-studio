# Neptunia Game Maker R:Evolution · PC

Game Maker offers two-form profiles, equipment changes and compatible combat effects. Use Jarga to check models and one of the eight shared characters to import growth data.

*These examples were checked while preparing Planeptune Studio 0.1 Beta.2. The release is still in development. Profiles, items and files have separate number lists. To find a file, use its [browser](import-browser.md) ID or part of its path.*

## Connect the PC edition

Find **Neptunia Game Maker REvolution** in [settings](import-start.md). The root must include `MicrosoftGame.Config` with identity `IdeaFactoryInterntionalIn.NeptuniaGameMakerREvolut`. Check two files in `Neptunia Game Maker REvolution_Data`.

- The last line of `app.info` must read `Neptunia Game Maker REvolution`.
- The `StreamingAssets/aa/catalog.json` file needs its bundles in `StreamingAssets/aa/StandaloneWindows64`. Studio gets addresses and dependencies from the catalog. A copy of the JSON alone is insufficient.

The `DLC/*/main.json` files add information about add-ons. Separate CPK archives live in `StreamingAssets/Resource/CPK`.

## Change Jarga’s outfit

1. Click **Select character…** and choose Jarga, profile `#52`. The base form path contains `C1700` and HDD uses `C1710`. Search the file list for the path endings below.
2. In base form [equipment](import-sets.md), compare Wild Scar `#301701` with Sunset Denim `#301702`. The latter has its own address, `C1760/Prefab/C1760_001.prefab`.
3. Replace DTM Jagaa Claws `#205201` with Bit Hook `#205202`. Click **Model · 3D** and inspect both hands. Try `10041_DG_Walk_Start_C1700` for a motion test.
4. Both forms list some clips ending in `C1700`. Check the binding on the intended form. Open the wizard after selecting equipment to carry it into the project.

| Form | Browser path | Listed clips |
|---|---|---:|
| Base | `Assets/AppData/Resource/Quality/HIGH/Model/Chara/C1700/Prefab/C1700_001.prefab` | 148 |
| HDD | `Assets/AppData/Resource/Quality/HIGH/Model/Chara/C1710/Prefab/C1710_001.prefab` | 129 |

## Combat and maps

The [move set](import-combat.md) can use supported `EF_BT_CO_*` and `EF_BT_PL_*` effects. Growth import is unavailable for Jarga. Choose Uni `#6` to see her skills matched to SvS events.

Try `1110` for a small [map](import-maps.md) or `2100` to check switch-to-door links. Both examples are covered below. In the [media library](import-media.md), search for `MOVIE_000.CPK` or `EVENT_001.CPK`. The checks decoded 15,636 audio tracks and 11 movies in this edition. All 11 movies have audio.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 12 profiles and 24 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Noire, `#3` Blanc, `#4` Vert, `#5` Nepgear, `#6` Uni, `#7` Rom, `#8` Ram, `#50` NeptuneA, `#51` Pipi, `#52` Jarga, `#53` Lidio |

## Inspect Neptune’s run one frame at a time

1. Return to **All files** and enter `#17159`. Check that the path ends in `C0100/Prefab/C0100_001.prefab`. A prefab groups the model parts and stores their positions relative to each other. Click **Use for motion**.
2. Find package `#742`, `chara_c0100__qual_high_assets_all.bundle`, and click **Browse package**. Choose `AnimationClip` in the type list. Enter `20021_BT_Run_Loop_C0100` in **Name or #ID**.
3. Click **Motion tracks**. This run cycle has 31 frames and 250 channels. Select a position or rotation channel and click different points on the plot. Expand **Keys and control points** to compare the times and values stored in the clip.
4. Click **On model**. For a `Humanoid` motion, Studio needs its animation player and the avatar template from an installed PC copy of Sisters VS Sisters. The source package alone is enough to inspect the plot.

For comparison, select `#10015`, the model with the same name under `Patch/101`. Click **Use for motion** again and repeat the steps with package `#742`. The motion changed 65 nodes on each model during testing. The models have different total node counts.

## Open a model variant and find a texture

1. Enter `#13301` and click **View data** for `EF_BG_008_001.prefab`. Select the **Prefab variant** row, then **Open 3D**. This lets you inspect models from the effects folder. Particles remain still in this preview.
2. In the 3D window, click a model surface or choose **Inspect materials**. Select a part and compare its available images. File `#16603`, `A4000/Prefab/effect.prefab`, is an example of an effect with six meshes.
3. To inspect an original image separately, find package `#2`, click **Browse package** and choose `Texture2D`. Find `003_acce_s1` and click **View texture**. The texture has 12 mip levels. Switch from level 0 at 2048 × 2048 to level 1 at 1024 × 1024.

Of the 3,032 `.prefab` files checked, 2,275 have geometry for 3D viewing. The other 757 contain data only. For example, `#18327`, `SystemLight.prefab`, lets you inspect lighting and scene nodes. For `#20663`, `VideoScene`, this edition only includes catalog information.

## Compare a map, a layout and a mechanism

1. Enter `#17789` and check for the path ending `HIGH/Model/Map/1110/010/Division/FinalizeScene.unity`. Click **Whole map**. The resulting `.svsworld` project contains sections `010` and `020` with 94 objects and six placement markers in total.
2. For section `010`, choose **Map objects** and click **View section in 3D**. Repeat with **World collision** and **Camera collision** to compare the visible objects with obstacles that block the player and camera.
3. Find `#18098`, scene `2100/010`, and click **Whole map** again. Package `#5291` opens the same scene. Seven **Switch → door** links were verified across the four sections of map 2100. To inspect the mechanism itself, find door model `#18262`, click **Use for motion** and open the `door_close` clip in package `#5427`. It has just two frames.
4. For a standalone layout, open `#18531`, `MapLocator/08510201`. It contains 13 markers. Entries `#18684` and `#5750` share a source, `MapLocator/90000009`. It has no geometry. Use **View nodes** to inspect coordinates and properties.

The checks covered 85 main sections and 112 quality, patch and regional variants. Review the SvS assignments separately when importing a map. An enemy number from Game Maker does not identify an enemy in SvS on its own.
