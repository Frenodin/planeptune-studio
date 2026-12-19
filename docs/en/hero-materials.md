# Materials, textures, variants and layers

Change the tint of Smart Rifle #200602 in its normal form, keep two variants and check which one will be exported. A material combines shader properties, colour and texture references. Editing a shared material can affect multiple surfaces and items.

## Find the surface

1. Open #200602 in [3D](hero-viewer.md). Check for `W1101_002`. HDD uses another asset.
2. Click **Materials**. Select `002_M_weapon` and expand **Source and surfaces**. For this model in build 11797782, the material’s `PathID` is `-9125706429385481954`. **Copy PathID** helps distinguish similarly named materials in different containers.
3. Search for `_BaseColor`. Check the **Base color** label and the **In game** value before editing.

## Compare two tints

1. Enter `#60CED4` or click the colour swatch. Toggle **Show original** on and off. Return to the edited view before the next change.
2. Expand **Variants and layers**, enter the name “Sunset” and click **+ Variant**. This creates a copy of the current state. Leave the name blank for automatic numbering. Variant names must be distinct regardless of case, up to 64 characters.
3. With `_BaseColor` still selected, click **+ Layer** and enter `#FFB46B`. Clear and recheck the last layer. The last enabled layer for the property supplies its value. Layer values are not averaged.
4. Switch between variants in the list. **×** removes a layer. **Delete variant** is available when at least two exist. **Reset property** restores the original game value. In layer mode this can appear as an **Original** layer.
5. Choose the release variant and click **Save changes**. Reopen the model and verify the active variant and checkboxes.

Enter a colour as `#RRGGBB`, `#RRGGBBAA` or four space-separated RGBA values, for example `0.4 0.8 0.9 1`. Decimal numbers accept either a point or comma. Respect the type and limits of integer and restricted properties. The base colour and base texture update in 3D. Other properties may only become visible with the game’s shader.

## Replace a texture map

For the same rifle, find `_MainTex`. Expect the base texture `002_Tex_c` at 1024 × 2048. Prepare your own PNG with the same UV layout and check the alpha channel. Matching the aspect ratio helps prevent distortion. The maximum is 8,192 pixels per side.

Click **Replace with PNG**, select the file and inspect the surface. Replacement is available for supported `Texture2D` slots. This material also has maps such as `_1st_ShadeMap` and `_NormalMap`. Confirm the property name before each replacement. To restore the original map, reset the property or disable the layer.

### Inspect individual channels

When an asset offers **Inspect materials**, it opens a separate map viewer. Choose a material, texture and available `Mip` level. Compare RGBA and opaque RGB, then inspect R, G, B and A separately. **Background** cycles through a checkerboard, white and black. Use **Fit**, 1:1 scale, the zoom buttons or `Ctrl` with the wheel. To compare images, use [Versions](hero-viewer.md). This viewer is for inspection. Save game material edits through **Materials**.

## Export and recovery

Click **Export .bundle** after saving, then **Export folder**. The build includes the active edits from the entire `Materials.svsmaterials.json` project. Each affected source container gets its own copy using the game path. For a second variant, select it, save and export again. Avoid mixing identical file paths from two releases.

Export is unavailable with unsaved edits, an invalid value or a material loading error. If the selected variant has no active changes and no other material was changed, there is nothing to build. Reopen the model if another window modified the material.

**Revert edits** restores the last saved material settings for the open model. To restore the original surface, reset the affected properties and save. For an applied release, roll back its package or restore the previous verified build.
