# Neptunia Riders VS Dogoos · PC

All six Riders profiles provide base models. Uzume’s model number differs from the number in her clip names. Check the character list for the pairing so you do not miss a matching motion.

## Connect the game

In [settings](import-start.md), choose the folder with `NeptuniaRidersVSDogoos.exe`. Inside `NeptuniaRidersVSDogoos_Data`, check for `app.info` ending with `NeptuniaRidersVSDogoos` and `StreamingAssets/aa/catalog.json` with its Unity bundles. Catalog addresses and physical bundle filenames can differ.

## Find Uzume’s walk cycle

1. Choose `#5` and verify `C0501_001.prefab`. Her default costume is Uzume Rider `#300501`.
2. In [equipment](import-sets.md), try Uzume Apocalyptic Costume `#300503` and Biker Cap `#400003`. Open **Model · 3D** to check how the cap sits.
3. In [motion](import-motion.md), select `10041_DG_Walk_Start_C0502` and then `10042_DG_Walk_Loop_C0502`. Both clips for this character end in `C0502`.
4. To create a character for SvS, review the prototype in the wizard. The shared transformation code `1510` in Riders does not provide six separate HDD models. HDD uses the SvS model.

| Form | Browser path | Listed clips |
|---|---|---:|
| Base | `Assets/AppData/Resource/Quality/HIGH/Model/Chara/C0501/Prefab/C0501_001.prefab` | 74 |

## Three sections and a tutorial movie

Open `/Map/1110/020/Division/FinalizeScene.unity` under `HIGH` and click [Whole map](import-maps.md). The sections are `010`, `020` and `030`. Inspect layouts separately from the geometry. Map import leaves out riding physics.

In [Audio and video](import-media.md), find `shared_gimmickvideo_002.usm`. In the tested copy this is entry `#4` in `MOVIE_000.CPK`. It is a standalone movie. To replace a movie in SvS, assign it to the target entry separately.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 6 profiles and 6 forms.

| Forms | ID and name in this game |
|---|---|
| Base | `#1` Neptune, `#2` Noire, `#3` Blanc, `#4` Vert, `#5` Uzume, `#6` NeptuneA |
