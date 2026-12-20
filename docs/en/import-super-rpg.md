# Super Neptunia RPG · PC

Characters in this game are made of flat, layered pieces. You can play the original Spine animations, change skins, transfer body motion to a hero project and open layered locations. This walkthrough uses Neptune and the city of Leanbox.

## Connect the game

1. Open [Import from other games](import-start.md) and choose **Super Neptunia RPG**. Select the directory containing `SuperNeptuniaRPG_Data`. If the list is empty, move up one level from the data folder.
2. Refresh the list. The tested installation has 28,472 entries. Clear any category filter and search for `fighters/characters/neptune/neptune.skel`.
3. Keep the `.skel` row selected to play an animation. The separate `textures/neptune/Neptune.png` entry opens a sheet of character parts.

## Play a motion and switch skins

1. Click **Spine animation** and find `Idle_battle`. Then choose `Run`. This skeleton has 313 bones, three atlas pages, 182 animations and six skins.
2. Select `cat` from the skin list. Press Space to pause. Step through the 16-frame cycle at 24 fps with the left and right arrow keys. Compare the position of the hands and feet as you change skins.
3. If an effect starts on an empty frame, scrub to the middle. Some parts only appear for a brief interval. Open a texture or sprite separately to check a particular image.

## Prepare a hero for SvS

Choose Neptune in the [roster](import-heroes.md), select a form and a body motion, then click **To hero wizard**. Check the portrait and silhouette from the front. The flat mesh all but disappears when viewed edge-on. Turn the camera to face the character squarely.

| Profiles | Forms |
|---|---|
| 1 Neptune, 2 Vert, 3 Noire, 4 Blanc | Base and HDD |
| 5 Artisan, 6 Chrome, 7 IF, 8 Compa | Base |

The project keeps the original 2D meshes, texture coordinates and vertex weights. Body motion maps 18 joints to the 52-bone SvS skeleton. Use the Spine player to see the full sequence with clothing, expression swaps and separate effects. Colour blending and complex bone constraints can differ from the original game. The imported character stays flat.

## Read a profile and find a translation

- Select `data/resources.assets/gamedefinitions/characterprofiles/character_01.asset` and click **View data**. This profile opens with 1,030 rows. Find its portrait references, then compare the stats for two levels.
- Look up a key in `data/resources.assets/I2Languages.asset` to compare the English, Japanese, Chinese, Korean and French strings. The table contains 22,231 rows. Some translations are empty in the source.
- Open a `.mat` file to inspect its image reference. Of 847 materials, 810 have a colour map. Some others use dynamic font atlases. Inspect `.atlas.txt` for region boundaries. Unidentified fields show their offsets and numeric values.

## Assemble Leanbox

1. Search for `levels/018/leanbox_city.unity`. **View data** displays 290 rows. Close the table and choose **Whole map** on the same entry.
2. Save the [map project](import-maps.md) to a separate folder. Open section `000` of map `0018`. The example contains 102 placed objects and 86 markers. Start with a front view, then turn the camera slightly to see how the layers line up.
3. Turn on collisions and compare the lower contour with the visible road. Surfaces follow the game's 2D outlines. Assign SvS characters and rewards to the markers before exporting. Source scripts, particles, moving platforms and event conditions do not run automatically.

## Compare voices and watch a video

Search the [media library](import-media.md) for `08_m022_0730.wav`. Compare `voices/jp/character_06/` with `voices/en/character_06/`. Both are mono, 48,000 Hz, with durations of about 0.70 and 0.83 seconds respectively. Try `1_10_BGM08_item_shop.wav` for music and `ending_60fps_ch.mp4` for video. The latter contains story spoilers. Audio import needs FFmpeg with libvorbis.

## Compare battle platforms

1. Clear the category filter and find `meshes/resources.assets/Plane001.mesh`, record `#2262`. **View data** shows 81 vertices and 128 triangles. Close the table and open the same row in 3D.
2. Choose `lastation_road_fight` in **Scene**. Look for the snowy road on the platform. Switch to `leanbox_forest_fight` to see the same surface with grass and hanging roots.
3. Click the platform or select **Inspect materials**. The road uses image `#1169` and the forest uses `#2093`. Both originals are 4096 × 4096. The `forest_cutscenes` placement also uses `#2093`. These three scenes share one mesh and two textures.

The scene object stores the link between the mesh and the material. This is why a change of scene can change the appearance of the same model. To inspect surrounding objects and collision shapes, return to a playable `.unity` entry and choose **Whole map**.

## What was checked

Editor checks covered 358 skeletons, 7,033 animations at three points per clip, 682 body motion options and all 12 form builds. All 37 playable scenes reopened with markers and collisions. Eleven utility scenes expose their node trees. These checks cover project preparation without starting an SvS battle.
