# Neptunia x SENRAN KAGURA Ninja Wars · PC

In Ninja Wars, the four Hearts occupy HDD slots. The other six profiles provide base models. The game also includes layered TMD2 portraits you can inspect in the 3D viewer.

## Connect the game

In [settings](import-start.md), select `GameData` or its parent. Check for `Neptunia x SENRAN KAGURA Ninja Wars.exe` and `steam_appid.txt` containing `1836860` in `GameData`. The initial check also needs `mdl/tmd/pl000_cos00_00.tmd2`, `mdl/mdl.adf`, `binary/CharaModelConnecter.bin` and `mot/facial/pl000_face.tmo2`.

## Check both of Homura’s hands

1. Choose `#5` and inspect the base form. Look for `pl005_face00_00.tmd2` and weapon models `pl005_weapon00_00_L.tmd2` and `pl005_weapon00_00_R.tmd2` alongside the costume.
2. Click **Model · 3D** and inspect both sides. Choose [motion](import-motion.md) `047`. For this model, Studio looks for compatible clips in `mot/act005.tactpkg`. Adjacent numbers may be absent after clip structure checks.
3. If necessary, match the left and right hands in the [bone map](import-bones.md). Check which form comes from SvS in the wizard.
4. For comparison, select `#1` Black Heart. That profile provides HDD and inherits the base model from the prototype.

| Form | Browser path | Listed clips | Clip · frames · fps |
|---|---|---:|---|
| Base | `mdl/tmd/pl005_cos00_00.tmd2` | 36 | `047` · 181 · 60 |

## Distinguish a portrait from a combat model

Find `adv/mdl/tmd/M2_cha05.tmd2` and open the [portrait layers](import-models.md). Choose an image, hide a layer and reset the selection. The path `mdl/tmd/M2_cha05.tmd2` without `adv/` points to a different resource. Layer controls affect the preview only.

For a [map](import-maps.md), select `mdl/tmd/bg00_00.tmd2` and click **Whole map**. Alongside the 27 individual parts from `00` through `26`, you can select the full scene `999` and camera variant `998`. Find `Sound/voice_adv.awb` for [AWB tracks](import-media.md) or `movie/en/Ending.usm` for the English movie. Click **Show in media library**.

## Open a clip inside a motion package

1. In the [browser](import-browser.md), find `mot/act005.tactpkg` (entry 5069 in the tested copy). Click **View data** and select **TMO2 clip** in the type list.
2. Enter `#47` in the table search. The displayed number has a leading zero, so the row reads `047` and `pl005_ntrl01`. Click **Open tracks**, then **On model**. This is Homura’s motion from the example above.
3. For comparison, open `mot/act008.tactpkg` (5072) and find `#14`. In clip `014`, named `pl008_extreme_hd`, the head, hair and body move together.
4. In `mot/demo/en/pl008_extreme.tdemopkg` (5194), open the tracks for `CAM 000` and `VIS 000` in turn. The first describes the camera and the second controls part visibility. Both package tracks are available as graphs.

Of 2,792 skeletal clips, 87 lack a complete match to the bones of a source model. These clips have a graph without the **On model** button. For entries marked `_cso_1_` or `_cso_3_`, you can inspect the name, ID, offset and size. Studio does not interpret their contents.

## Inspect lip motion and an individual effect model

- For a portrait, select `adv/mot/M2_cha00_mouth01.btmv` (484) and click **Motion tracks**. There are six layers and 26 frames. Check when visibility changes and click **On model**. Studio finds the paired TMO2 motion. All 137 standalone BTMV files in this copy work this way.
- For an effect, choose `FxED/ch00.cat/0#3` (2403) and click **View data**. Of the 30 **TMD2 model** rows, select `#0`, `EF_Slash01.tmd2`. Click **Open 3D**. This part has 231 vertices and 384 triangles. In the shared library `FxED/com.cat/0#3` (2446), the same number identifies `EF_Plane00.tmd2`.
- For a shared texture, find `FxED/common.fbin` (2469). In the data viewer, select the `Graphics` type and enter `#38`. The `maps` field lists `FxED/common.lds/19`, and the arrow leads to the model `FxED/common.cat/0#9`.

## Follow a table entry to its file

Click **View data** for an entry in the first column. Find the row in the [data viewer](import-data.md) and click the button with an arrow and a filename. If a name appears more than once, check the record type and language.

| Entry | Select | Destination |
|---|---|---|
| `binary/Adv/AdvParam.cat/0#0` · 828 | `ADV_SCRIPT` · `m0001` | `binary/Adv/tsc/m0001.tsc` · 847 |
| `binary/Game/SkillData.cat/0#0` · 1286 | `SKILL_DEMO` · `en` | `mot/demo/en/pl000_extreme.tdemopkg` · 5186 |
| `binary/Physics/body/pl000_cos00_00.cat/0#0` · 1750 | `PHYSICS` · 36 nodes, 58 constraints | `mdl/tmd/pl000_cos00_00.tmd2` · 4866 |
| `binary/Tutorial/tutorial.cat/0#13` · 2315 | `TUTORIAL_PAGE` · `Barrier Types` | `ui/en/swap/tutorial_14.cat/6#2` · 7503 |
| `binary/texture.cat/0#0` · 2281 | `CAT_TEXTURE` · `blood_decal00_nml` | `binary/texture.cat/0#1` · 2282 |

Click **Image** for the last destination. This archive has 20 GNF textures, from `0#1` to `0#20`. You can also use this button to open the standalone texture `argb.ttex` (774).

## Compare the scene and camera collision

1. Select `mdl/tmd/bg07_00.tmd2` (4310), click **Whole map** and choose `999`. The full scene has 68 objects and 131 textures. Switch to `00` or `01` to inspect one part.
2. In the full scene, use **View section in 3D** to compare **Map objects** and **Camera collision**. Camera boundaries may extend beyond the visible walls.
3. In the browser, open the data for `mdl/tch/bg07_00_cam.tch` (2622). It contains 1,412 vertices and 1,402 triangles. Camera variant `998` uses a separate file, `mdl/tch/bg07_cam.tch`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 10 forms.

| Forms | ID and name in this game |
|---|---|
| Base | `#4` Asuka, `#5` Homura, `#6` Yumi, `#7` Miyabi, `#8` Yuuki, `#9` Goh |
| HDD | `#0` Purple Heart, `#1` Black Heart, `#2` White Heart, `#3` Green Heart |
