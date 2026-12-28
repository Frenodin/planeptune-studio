# Neptunia Riders VS Dogoos · PC

All six Riders profiles provide base models. Uzume’s model number differs from the number in her clip names. Check the character list for the pairing so you do not miss a matching motion.

*These examples were checked while preparing Planeptune Studio 0.1 Beta.2. The release is still in development. If a file number differs in your copy, search by name or part of the path.*

## Connect the game

In [settings](import-start.md), choose the folder with `NeptuniaRidersVSDogoos.exe`. Inside `NeptuniaRidersVSDogoos_Data`, check for `app.info` ending with `NeptuniaRidersVSDogoos` and `StreamingAssets/aa/catalog.json` with its Unity bundles. Catalog addresses and physical bundle filenames can differ.

## Find Uzume’s walk cycle

1. Click **Select character…**. Choose Uzume, profile `#5`, and verify `C0501_001.prefab`. Her default costume is Uzume Rider `#300501`.
2. In [equipment](import-sets.md), try Uzume Apocalyptic Costume `#300503` and Biker Cap `#400003`. Open **Model · 3D** to check how the cap sits.
3. In [motion](import-motion.md), select `10041_DG_Walk_Start_C0502` and then `10042_DG_Walk_Loop_C0502`. Both clips for this character end in `C0502`.
4. To create a character for SvS, review the prototype in the wizard. The shared transformation code `1510` in Riders does not provide six separate HDD models. HDD uses the SvS model.

| Form | Browser path | Listed clips |
|---|---|---:|
| Base | `Assets/AppData/Resource/Quality/HIGH/Model/Chara/C0501/Prefab/C0501_001.prefab` | 74 |

## Three sections and a tutorial movie

1. Enter `#3288` in the [file browser](import-browser.md). Check for `/Map/1110/020/Division/FinalizeScene.unity` under `HIGH` and click [Whole map](import-maps.md).
2. Start with the middle section, `020`. Choose **Map objects** and click **View section in 3D**. Compare it with sections `010` and `030`. Their source addresses have IDs `#3420` and `#4037`.
3. Check the layout. Sections `010`, `020` and `030` showed 18, 81 and 101 markers in an earlier Studio check. The corresponding Locator.asset files contain 18, 80 and 101 entries. Check what your Studio version counts in section 020. The three scenes reference 109, 111 and 111 distinct meshes respectively. Importing the map does not transfer riding physics to SvS.

In [Audio and video](import-media.md), find `shared_gimmickvideo_002.usm`. In the tested copy this is entry `#4` in `MOVIE_000.CPK`. It is a standalone movie. To replace a movie in SvS, assign it to the target entry separately.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 6 profiles and 6 forms.

| Forms | ID and name in this game |
|---|---|
| Base | `#1` Neptune, `#2` Noire, `#3` Blanc, `#4` Vert, `#5` Uzume, `#6` NeptuneA |

## Find the windmill model and its motion

1. Click **All files** if the media library is open. Enter `#1282`, select `map_1400_deps__qual_high_assets_all.bundle` and click **Browse package**.
2. Select the `PrefabVariant` type. A prefab stores a set of object parts and their relative positions. Enter `windmill` in **Name or #ID**. Two variants share the same name. For this example, choose `mobj003_windmill_1400` with internal number `#81` and click **View in 3D**.
3. Return to the package, clear the search and select `Mesh`. Search for `windmill_model` to find separate meshes named `LOD0`, `LOD1` and `LOD2`. These are three levels of detail for the same model. Compare their silhouettes.
4. Clear the search, select `AnimationClip` and open **Motion tracks** for `windmill_move`. The clip has 1,001 frames and eight channels. Click the plot to see the value at a particular frame. For another example, inspect the door clips `doorA_open` and `doorB_close` in package `#1258`.

## Check a motion on a character

1. Select `#3100`, `C0102_001.prefab`, in the browser and click **Use for motion**. The check mark confirms your choice.
2. Find package `#213`. Click **Browse package**, select `AnimationClip` and enter `10011_DG_Idle_C0102`. Click **Motion tracks**.
3. This idle motion has 161 frames and 257 channels. Compare the position at the start and midpoint of the plot. Click **On model**. The motion is subtle. During testing it affected 84 of the 177 nodes.

To preview `Humanoid` motion on a model, Studio needs its animation player and the avatar template from an installed PC copy of Sisters VS Sisters. The package alone is enough for the plot. All 951 Riders clips were checked. Three contain just one frame each.

## Check a vehicle material and a layout scene

In `#4450`, `V9001_001.prefab`, the original `bike_model` part has an empty material reference. Click **View in 3D**. On the right, click **Solo** next to `bike_model [0]`. Studio displays the shape in grey. The original prefab disables this branch and its vertices have no colour values. Click **Show full set**, then isolate `001_M_bike_a`. Only that part has the original blue material. Compare it with `#5315`, `gobj004_screenmonitor_1110.prefab`. Studio found the monitor’s material through its linked mesh. Click **Inspect materials** to examine the images.

For a file outside the model category, try `#5347`, `EF_BG_029_001.prefab`. Click **View data**, select **Prefab variant**, then **Open 3D**. The effect appears as a static model. Entries `#1888` and `#1368` share a source, layout scene `93000003` without geometry. Click **View nodes** to inspect its properties. For an example with two markers, select `#1626` and click **Whole map**.

## Choose a movie soundtrack

1. Click **Audio and video** and find `Movie~/EN/ED/00001/00001.usm`. Check for archive `MOVIE_000.CPK` and entry `#10`. Click **Preview**.
2. In the track list, select **Video** with the first track. Click **Preview**. Repeat with the second track. Switching tracks stops playback.
3. To compare the soundtracks without the picture, select **Audio only** with the desired track number. Choose **Video without audio** to watch the picture on its own.

The tested edition of Riders contains 12 movies. One has two soundtracks, ten have one each and one is silent in the source files. Both tracks in the ending movie were checked separately.
