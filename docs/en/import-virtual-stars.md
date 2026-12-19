# Neptunia Virtual Stars · PC

In Virtual Stars, the leading number in a path identifies an archive pair. Use it to distinguish Vice’s card in `053`, her 3D model in `054` and map geometry in `055`.

## Connect the game

In [settings](import-start.md), choose the folder containing `resource/bin/NeptuniaVirtualStars.exe`. Studio needs pairs of `GxArchivedFileNNN.dat` and `GxArchivedTableNNN.csh` in `resource/masterWin64`. The path check looks for numbers `001`, `053` and `054`. Keep the other corresponding pairs as well, especially `055` for maps.

## Compare Vice’s card and model

1. Enter `053/Cards/C030.tex`. Check for number `#1626`. This is a texture entry. To assemble the character, open **Select character… → #3 · Vice**.
2. In archive `054`, find the row below. The same folder contains `C030.sskk` and `C030.mdc`. Subdirectories `FA001` and `FA002` contain separate parts. Click **Model · 3D** for the assembled preview.
3. Try [motions](import-motion.md) `038` and `039`. Studio builds the clip list using the MPK associated with the MDL hierarchy. Leave SvS motion selected if a suitable track is missing.
4. If another MDL offers only [View nodes](import-data.md), check its role. For example, `001/2597b2c3-fa61c1d7.mdl#16` yields 52 nodes. Some models can open with missing materials.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `054/MODEL/CHARA/C030/C030.mdl#337` | 75 | `038` · 121 · 30 |

## Assemble a map and check media

In [map import](import-maps.md), select `055/MODEL/MAP/1000/010/collision.cms#1`. Studio reads the main models between CMS and CSD. Expect five sections, `010` through `050` in steps of 10. Extra `mobj` placements may be absent.

In [Audio and video](import-media.md), search for `VOICE_ADV_JP.xwb` and `10231.usm`. If the player asks for Bink 2, check for a compatible library from this game in `resource/bin`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 14 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#11` Neptune, `#12` Noire, `#13` Blanc, `#14` Vert |
| Base | `#1` Me, `#2` You, `#3` Vice, `#4` Licht, `#21` Towa Kiseki, `#22` Kizuna Ai |
