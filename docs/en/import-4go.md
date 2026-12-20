# Cyberdimension Neptunia 4 Goddesses Online · PC

In 4 Goddesses Online, a body, a texture and a clip can all use the UAsset extension. When searching for Rom, start with the path prefix. `pl/` leads to models, `wep/` to weapons and `motion/` to animations.

*These examples were checked while preparing Planeptune Studio 0.1 Beta.2. The release is still in development. If the numbers differ in your copy, search by filename.*

## Connect the game

In [settings](import-start.md), select the folder with `CyberdimensionNeptunia4GoddessesOnline.exe`. The check requires `CyberdimensionNeptunia4GoddessesOnline/Content/Paks/CyberdimensionNeptunia4GoddessesOnline-WindowsNoEditor.pak`. The editor displays virtual Unreal paths inside the PAK.

## Match Rom’s model and skill

1. Click **Select character…** and choose Rom, profile `#6`. Click **Model · 3D** and look for `n06Wep00_00` in the set. To inspect the model itself, select `#19564` in the file browser, check the path against the table and click **View in 3D**.
2. Enter `n06Wep00_00.uasset`. The weapon in the tested copy is entry `#19971`. Variants ending in `_TEX.uasset` are textures.
3. Compare `room_00` and `atk_skill_01` in the [motion list](import-motion.md). For the latter, check `motion/pl_n/pl_n06/pl_n06_atk_skill_01.uasset#24615`. Studio checks the sequence against its associated skeleton.
4. Assigning a clip in the [move set](import-combat.md) uses an SvS event. The name `atk_skill_01` alone supplies no damage, cost or effect. Rom has no separate HDD model in this edition.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `pl/n06/n06Cos00/n06Cos00_00/n06Cos00_00.uasset#19564` | 25 | `room_00` · 31 · 30 |

## What the map includes

For a quick check, enter `#27600` in the [file browser](import-browser.md). The level `bg/Maps/map04_00.umap` produces one main section with 343 placed objects. For a larger map with terrain and vegetation, try the following example.

1. Find `#26711` and check the path `bg/Maps/map00_00.umap`. Click **Browse package**. In the type list, choose `World`, then **View in 3D** for a quick preview of the level. Choose `LevelMeshes` to inspect a single object or `Foliage` for a group of plants.
2. Return to the file browser and click [Whole map](import-maps.md). Once Studio creates the `.svsworld` project, look for the three main sections `00`, `01` and `02`. Each has a simplified terrain surface for the overview.
3. The list also includes three detailed terrain sections and 41 groups of vegetation, for a total of 47 sections. The X and Y ranges in the detailed section names help you find adjacent tiles.
4. Choose a main section and click **View section in 3D**. Compare **World collision** and **Camera collision** to see what blocks the player and the camera. Obstacles from vegetation belong to the main section. The separate foliage pages avoid duplicating them.

The seven map projects tested contained 94 sections. All 14,946,304 height samples across 643 terrain tiles matched the game’s physics surface. The preview uses the original material blending masks. Lighting, wind and viewing distance can affect how grass and soil look in the game. The 19 `WorldData` records have no geometry. Use **View data** to find links to levels.

For [audio and video](import-media.md), try `adv_voice.awb` and `ED2CH.usm`. Search for `Town/Gallery/` in the regular list for gallery interface files.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 8 profiles and 12 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#0` Neptune, `#1` Noire, `#2` Blanc, `#3` Vert |
| Base | `#4` Nepgear, `#5` Uni, `#6` Rom, `#7` Ram |

## Find the original texture for Rom’s accessory

1. Enter `#19553` and click **Browse package** for `acc00_MAT.uasset`. Select `MaterialInstanceConstant`. This is a material with settings for a specific model.
2. Look for `ColorTexture` in the properties. The name `acc00_TEX` identifies the base color. Its browser ID is `#19552`. Nearby entries include the normal map `#19550`, which affects the appearance of surface detail, and the parameter map `#19551`.
3. Select `#19552` and click **Image**. Start at level 0, 512 × 512, then switch to level 1, 256 × 256. This texture has ten mip levels. For a texture with six cube faces, try `#30`, `EpicQuadPanorama_CC+EV1`.

Geometry can also have several levels of detail. Click **Browse package** on `#293`, `map00_s_grass00`. The `StaticMesh` type contains the original model with 128 triangles. Under `MeshLOD`, compare the simplified versions with 32 and 8 triangles. Choose **View in 3D** for each. If Studio cannot identify the base color, it displays a gray surface so you can still inspect the shape.

## Compare motion frames on a model

1. Find Neptune’s model `#16235`, `n00Cos00_00.uasset`. Click **Use for motion**. The check mark confirms your model choice for this game.
2. Find `#16095`, `pl_n00_ntrl00.uasset`, and click **Motion tracks**. This clip has 31 frames and 180 channels. Each channel describes a change to one property, such as a bone’s position or rotation.
3. Select a channel and click the start of the plot, then the midpoint at `16 / 31`. Compare the values below the plot. Expand **Keys and control points** to see the source values over time. Click **On model** to inspect the pose.
4. For comparison, open `#23307`, `pl_n00_atk_skill_01_MON`. This is an `AnimMontage`, a sequence of animation segments. Click **View data** to check links to the original clips. Trimming, looping or a speed change can affect a segment’s duration.

The checks covered 2,206 clips and 2,483 montages with segments. Another 14 montages are empty in the game files. Their properties are still available. Previewing a motion does not run attack scripts.

## Follow a registry entry to a map

1. Enter `#27844`, select `AssetRegistry.bin` and click **View data**. This file describes 27,867 assets.
2. Enter `#1038` in the data window’s search field. Select `map01_00` and click **Open in registry**. The number here identifies a registry row.
3. Select the row that links to `bg/Maps/map01_00.umap` and click the arrow with the filename. **Back** returns to the previous entry. To import the map from the main browser, use `#27516`.

This view helps you check which resources an asset uses and which assets reference it. Some reverse links are missing from the original registry. Studio flags these cases next to the link.

## Inspect colour and transparency

- Open `#383`, `bg/Props/map04/map04_obj04.uasset`, in 3D. The note on the right explains that a mask and material settings produce the colour. Such a surface may have no single image of the final colour.
- The sphere at `#38` has an empty material slot. The engine assigns its default material from `BaseEngine.ini`. Studio displays the UE4 grid at close range. The brightness stays fixed as you zoom out.
- Open `#21541`, `EF_TubeRibbon00_SM.uasset`. A blue triangle shows the shape. Clear **Show hidden geometry in blue** and the triangle disappears. The original surface is fully transparent. The highlight is local to the preview.
- The colour and opacity of `#23453` come from vertex data. Particles, level lighting and angle-dependent effects may look different during gameplay.

## Trace a sound from a standalone package

1. Select the whole game in the source tree. Search for `ActSETable.uasset`, record `#28645`. **Browse package** lists a table and its import metadata. This file lives outside the main PAK.
2. Find `adv_impact4.uasset`, record `#28752`. Open **Browse package → SoundAtomCue**. A property links to a sound bank inside the main archive. Compare the source paths before and after the jump. For playback, open the [media library](import-media.md).
3. The file `sys_voice.uasset` at `#40814` describes a whole `SoundAtomCueSheet`. The cue that requests playback and the audio data can reside in different files.

The tested edition contains 12,114 standalone packages with 13,277 objects and 34,082 links. Of those links, 3,192 lead to objects in the same package.
