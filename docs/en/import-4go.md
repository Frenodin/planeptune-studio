# Cyberdimension Neptunia 4 Goddesses Online · PC

In 4 Goddesses Online, a body, a texture and a clip can all use the UAsset extension. When searching for Rom, start with the path prefix. `pl/` leads to models, `wep/` to weapons and `motion/` to animations.

## Connect the game

In [settings](import-start.md), select the folder with `CyberdimensionNeptunia4GoddessesOnline.exe`. The check requires `CyberdimensionNeptunia4GoddessesOnline/Content/Paks/CyberdimensionNeptunia4GoddessesOnline-WindowsNoEditor.pak`. The editor displays virtual Unreal paths inside the PAK.

## Match Rom’s model and skill

1. Select `#6`. For the base form, find the path below and click **Model · 3D**. Look for `n06Wep00_00` in the set.
2. Enter `n06Wep00_00.uasset`. The weapon in the tested copy is entry `#19971`. Variants ending in `_TEX.uasset` are textures.
3. Compare `room_00` and `atk_skill_01` in the [motion list](import-motion.md). For the latter, check `motion/pl_n/pl_n06/pl_n06_atk_skill_01.uasset#24615`. Studio checks the sequence against its associated skeleton.
4. Assigning a clip in the [move set](import-combat.md) uses an SvS event. The name `atk_skill_01` alone supplies no damage, cost or effect. Rom has no separate HDD model in this edition.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `pl/n06/n06Cos00/n06Cos00_00/n06Cos00_00.uasset#19564` | 25 | `room_00` · 31 · 30 |

## What the map includes

Find `bg/Maps/map00_00.umap#26711` and click [Whole map](import-maps.md). This produces sections `00`, `01` and `02`. The level `bg/Maps/map04_00.umap` has a single section. Static objects may appear without Landscape terrain or foliage. Layered materials use one available color texture.

For [audio and video](import-media.md), try `adv_voice.awb` and `ED2CH.usm`. Search for `Town/Gallery/` in the regular list for gallery interface files.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 8 profiles and 12 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#0` Neptune, `#1` Noire, `#2` Blanc, `#3` Vert |
| Base | `#4` Nepgear, `#5` Uni, `#6` Rom, `#7` Ram |
