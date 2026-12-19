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

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 24 profiles and 28 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Noire, `#2` Neptune, `#3` Blanc, `#4` Vert |
| Base | `#11` Lee-Fi, `#12` Moru, `#13` Vio, `#14` Lid, `#15` Saori, `#16` Wyn, `#17` Ein Al, `#18` Estelle, `#19` Ryuka, `#20` Tsunemi, `#21` Blossom Aisen, `#22` Resta, `#23` Little Rain, `#24` Generia G, `#25` Ai Masujima, `#26` Lady Wac, `#27` Sango, `#28` Poona, `#29` DoS Arfoire, `#30` True Arfoire |
