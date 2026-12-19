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

For a [map](import-maps.md), select `mdl/tmd/bg00_00.tmd2`. Code `00` groups 27 sections, from `00` through `26`. For [AWB tracks](import-media.md), search for `voice_adv.awb`. For movies, try `Ending.usm`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 10 profiles and 10 forms.

| Forms | ID and name in this game |
|---|---|
| Base | `#4` Asuka, `#5` Homura, `#6` Yumi, `#7` Miyabi, `#8` Yuuki, `#9` Goh |
| HDD | `#0` Purple Heart, `#1` Black Heart, `#2` White Heart, `#3` Green Heart |
