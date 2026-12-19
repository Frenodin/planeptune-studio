# Hero models, NEXT and extra forms

**Models and forms** in the [hero wizard](hero-wizard.md) controls a new character’s appearance. Built-in heroes have a separate [battle forms and HDD transition editor](hero-transformation.md). Here you will prepare a model for Vega and give her two possible paths out of HDD.

## Choose a source

To keep Uni’s models, leave the normal and HDD slots on **From prototype** and NEXT on **No NEXT**. **View in 3D** shows the source model. For a new model, choose one of the following options.

- Open the form list and select an existing model from the project library.
- For your own scene, open the [Blender import wizard](hero-blender.md).
- For a ready-made AssetBundle, click **…** under **Import 3D model**, select a `.bundle`, `.unity3d` or `.assetbundle` file and click **Import bundle**.

Direct import expects a single script-free UnityFS bundle up to 256 MiB, built in Unity 2021.2 for Windows x64. Include textures and required animations. The wizard looks for a prefab with a skinned mesh, `Character1_Hips` and `Character1_Head` bones and a valid bind pose. External bone references and a mismatch between the bone count and bind matrices cause errors.

Check the model, bone, texture and material counts in the report. On the first import, the first model fills the normal slot. If exactly two models are found, the second may fill HDD automatically. Check both lists. A clip count in the bundle does not assign attacks.

## Adjust one form

1. Choose an assigned model on the left and click **View in 3D**. Check the form selector above the preview.
2. Set the scale to `102`%, for example. Imported models accept 10–400%. Left-drag to rotate and scroll to zoom. **Front**, **Side**, **Back** and **Fit** change the viewpoint and framing. Check the height below the model.
3. Expand **Face and proportions**. Try `104`% hair length and click **Update**. Compare front and side views. **Reset** returns these sliders to 100%.
4. Open **Part colours** → **Find textures**. Select a texture, enter `#60CED4` or click a swatch, then click **Tint**. **Original colour** restores the selected texture.
5. Under **In-game physics**, adjust hair, clothing and accessories from 0 to 100%. Zero disables motion. These settings require FPB or DPB bone chains. Check the effect in the game.

| Proportion | Range |
| --- | --- |
| Face width, eye spacing, shoulders | 90–110% |
| Hair length | 90–115% |
| Eye size | 80–120% |
| Waist and leg depth | 85–115% |

Available changes depend on the selected model’s bones and materials. If a neighbouring part changes along with the hair, inspect shared textures and [vertex bindings](hero-rig.md). For a form with assigned motion, open the [motion timeline](hero-motion.md).

## NEXT and branching paths

1. Assign a custom HDD model and select NEXT from **Extra forms**. Assign its model. HDD must have an explicit model here, so **From prototype** is insufficient.
2. For a temporary battle boost, enable **NEXT battle transformation**. Try duration `20` s, recharge `45` s, STR and INT `125`%, VIT and MEN `110`%. The limits are 1–300 s, 1–600 s and 100–300% for each pair. Only NEXT receives the boost.
3. Click **+ Form** and assign another model. Enable **Configure routes for all extra forms**. For **Extra form 1**, set both **Source form** and **Return to** to HDD. From HDD you can now enter NEXT or go straight to this extra form.
4. Save the project and reopen it. Check the model, scale, source and return for each slot, then [export the hero](hero-wizard.md).

You can add up to eight forms beyond NEXT. The arrows reorder extra forms and **Remove** deletes the selected extra slot. The NEXT slot stays in place. Fill or remove empty extra slots before saving. Without custom routes, forms cycle from HDD in list order.

## Test switching and returning

For the active hero, `Ctrl+N` advances to the next available form and `Ctrl+Shift+N` returns. With routes enabled, `Ctrl+Shift+1` opens the first extra form from its source. Use digits up to 8 for other slots. On a map, wait until you have control. When controlling Vega in battle, check the NEXT timer and recharge indicator. Press `F4` for the [form menu](hero-transformation.md).

For a cycle error, trace the source chain and the return chain separately. Both must end at the same starting form, normal or HDD, with a model assigned. Entering from HDD and returning directly to normal fails this check. To remove NEXT, first remove routes that depend on it and turn off the battle boost. Then choose **No NEXT** and save.
