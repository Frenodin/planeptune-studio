# Hyperdevotion Noire · PC

In Hyperdevotion Noire, one PCK can hold both an MDL model and ANM motion files. The browser also lists cameras, effect nodes and battlefields. Use the path and available actions to distinguish them.

## Connect the game

In [settings](import-start.md), select the folder with `Noire.exe`. Inside `Data`, check for `Script/databaseA.bin`, `Model/Character/c002a.pck` and `Model/Proc/PROC07A_C.pck`. The file browser starts the corresponding paths at `Model/`.

## Find Ryuka and her motion

1. Select `#19`. Search for `Model/Character/c019a.pck/`. Locate the body MDL shown below.
2. Open **Model · 3D**. Look for Sake Bottle in Ryuka’s set. Compare the result with the individual model.
3. Find `Model/Character/c019a.pck/012.anm#2`. To play it, select [motion](import-motion.md) `012` in the upper list. The `2` after the hash is the position in the package.
4. The list includes supported uncompressed ANM entries with `NodeAnm` tracks. Profiles `#29` and `#30` do not offer these clips in this version. Keep the standard SvS motion in the wizard if you have no suitable clip.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `Model/Character/c019a.pck/c019a_mod.mdl#0` | 40 | `012` · 60 · 30 |

## Distinguish a camera, arena and movie

- Use [View nodes](import-data.md) on `Model/Camera/camera.pck/camera_cam04.mdl#6`. The sample has six nodes and no character body.
- For a [map](import-maps.md), try `Model/Map/Battle/btmap00.pck/btmap01_mod.mdl#0`. The PCK and MDL numbers differ. The whole map has a single section `001` with 20 objects. Check the parts list for hidden surface layers.
- In [Audio and video](import-media.md), look for `Voice.pck` for voice lines and `ch_logo.movie` for a movie. Importing the latter saves a WMV container.

## Inspect an ANM independently of the character’s motion list

1. In the [browser](import-browser.md), select `Model/Character/c019a.pck/012.anm#2` (entry 5064 in the tested copy). Click **View data**. The `AnmName` row shows the model path and 28 `NodeAnm` tracks.
2. Click **Motion tracks**. Select a channel, click the graph and expand **Keys and control points** to inspect the source values. Click **On model** to see the motion on the MDL in this package.
3. Open `Model/Gimmick/warp_blue.pck/01.anm#1` (7582) the same way. This portal has one `UVAnm` track. The image moves across a stationary surface. The 3D viewer plays the first pair of UV coordinates. The data viewer exposes any additional pairs.
4. Compare this with `Model/Camera/camera.pck/camera_cam01.anm#1` (2729). In 3D, node markers show the camera position. Some effects without meshes use the same display.

The browser lets you inspect 7,894 populated ANM files independently of the character’s motion list. Another 122 entries occupy 96 bytes each. For instance, the data for `Model/Character/c001b.pck/011.anm#1` (2820) shows the MDL path and two empty track groups. No graph button appears for that entry.

## View Ryuka’s assembled portrait and expressions

1. Search the browser for `Data/Chara/Mp/Mp01901.pck/`. Select `face.mpb#0` (1434) and click **Image**. **Image 1** shows the assembled portrait and **Image 2** shows the whole sheet of parts. Subsequent images show individual regions.
2. On `01901.amb#7` (1441), click **Portrait motion**. Click **Pause** and move the slider from the start to the middle. The first and last frames of this motion look the same. In **Motions**, choose `01902.amb#8`.
3. Click **Motion tracks** for the first AMB entry. It has 99 channels and 60 frames at 30 fps. To inspect six expression parameter records, open the data for `exprLoop.exl#4`.

The tested copy has 652 motions across 40 portraits. The viewer reproduces mesh deformation and layer opacity. Head rotation, gaze, mouth movement and lighting can differ from the game. If a channel has no matching mesh, you can still inspect its values on the graph.

## Find an effect object, board tiles and voice lines

- **Effect.** On `Exi_NOR.pck/NOR.exi#79` (2640), click **View data**. Select the **Effect object** type, enter `#0` in the table search and click **Open 3D**. The `sq` object has 26 vertices. To find the texture, switch to the `TNAM` type with the same number and follow the arrow to `Exi_NOR.pck/sq.tex#0`.
- **Field.** Select `MapData/MapData_01_01.bin` (2647) and click **Whole map**. Compare sections `001` and `201` using **View section in 3D**. The first shows the field with 45 objects, the second shows its tiles. The path `MapData/MapGrid_01_01.bin` opens the same map with the tiles selected.
- **Voice.** Find `Voice.pck/en/001_000_001.snd#0` and click **Show in media library**. For comparison, select `Voice.pck/jp/001_000_001.snd#5652`. The English line also has an entry at `Venv.pck/en/001_000_001.env#0`. Click **Motion tracks** to inspect the envelope graph sampled at 120 Hz.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 24 profiles and 28 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Noire, `#2` Neptune, `#3` Blanc, `#4` Vert |
| Base | `#11` Lee-Fi, `#12` Moru, `#13` Vio, `#14` Lid, `#15` Saori, `#16` Wyn, `#17` Ein Al, `#18` Estelle, `#19` Ryuka, `#20` Tsunemi, `#21` Blossom Aisen, `#22` Resta, `#23` Little Rain, `#24` Generia G, `#25` Ai Masujima, `#26` Lady Wac, `#27` Sango, `#28` Poona, `#29` DoS Arfoire, `#30` True Arfoire |
