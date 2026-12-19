# Models, parts and textures

The importer offers three ways into 3D. Each opens a different selection. Use them to tell a problem in a source model apart from an outfit assembly or motion mapping issue.

| Control | What opens |
|---|---|
| **View in 3D** on the right | The selected catalogue row and any linked variants |
| **Model · 3D** at the top | The character from **Select character…** with available forms and equipment |
| **▶ Preview** next to a motion | The [clip on the selected form](import-motion.md) after track preparation |

## Compare an assembled outfit with the source mesh

1. In Re;Birth2, find `model/chara/051/002.ism2` and click **View in 3D**. Find Uni’s base form in **Show**. Her set includes Mystique Black, Black Circle and Rifle.
2. Drag with the left mouse button to rotate and use the wheel to zoom. Enable **Auto-rotate** for a turntable view. **Reset view** stops rotation and restores the camera.
3. Under **Model parts** on the right, clear the weapon checkbox. Click **Solo** next to the accessory to examine it on its own. **Show full set** restores the groups. Symmetrical parts can share a group.
4. Switch to **Show → File only**. Examine the mesh without parts attached through the tables. Switch to **HDD** if linked. Changing the variant rebuilds the set and resets hidden parts.

The variant list comes from the full index. One search result is enough. A single mesh cannot be split arbitrarily. Visibility and variant choices in this 3D window last only for the preview. Use [fitting](import-sets.md) or the [hero wizard](import-heroes.md) to transfer an appearance.

## Inspect a surface and its texture levels

A short click on a surface opens its material when images are available. Dragging still rotates the model. **Inspect materials** opens the full list. If the surface has no standalone file reference, Studio may show the image already prepared for the model.

For standalone files, **Image** and thumbnails are available in Re;Birth1–3, VII and Sega Hard Girls. Supported inputs include recognised TID variants and `.png`, `.jpg`, `.dds` and `.bmp` files. In other sources you may see a texture on the model without a separate button for the file.

Try [gallery thumbnails](import-gallery.md) for a comparison across two games.

### Check sharpness on Uni’s rifle

1. Enter `351710/data/GAME200001.pac#3846`. Verify `model/weapon/101/texture/001/tex_c.tid` and click **Image**.
2. At `Mip 0` expect DXT1, 512 × 1024. Switch to `Mip 4` and check for 32 × 64. These levels are stored in the TID itself. Zooming leaves the selected level unchanged.
3. **Fit** displays the entire image. **1:1** maps image pixels to screen pixels. Use **+**, **−** or `Ctrl` and the wheel to zoom.
4. Compare **RGBA**, **RGB · opaque** and individual **R / G / B / A** channels. This texture has an alpha of 255 throughout. For translucent edges, click **Background** to cycle between checkerboard, white and black.
5. If you have the corresponding DLC variant, compare [Gate Keeper](import-items.md). Its `model/weapon/101/texture/005/tex_c.tid` is entry `#3854` in the same base archive.

## Special cases

- In [Ninja Wars](import-ninja-wars.md), try `adv/mdl/tmd/M2_cha05.tmd2`. Layered portraits offer one drawing per layer, **Hidden** and **Reset layers**. This produces a static composition. The similar path without `adv/` leads to a different file.
- On [Hyperdevotion Noire](import-noire.md) maps, the outer shell and surface overlay can be hidden initially. Restore them in the parts list.
- Cameras, effect nodes and expression tables without meshes have [other viewing options](import-data.md). A zero-length file or an empty 100-byte ISM2 header may be labelled **No geometry**.

If a part is grey or absent, check **Missing parts or textures** on the right and compare the path with the [original material reference](import-links.md). Viewing a mesh in 3D does not guarantee that it will pass the stricter checks during a mod build.
