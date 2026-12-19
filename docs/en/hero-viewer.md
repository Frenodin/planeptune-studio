# View a 3D model and compare versions

Use the 3D viewer to inspect the model behind a card, compare weapon variants and identify differences in geometry and materials. Start with Uni’s two rifles, #200601 and #200602.

## Inspect the model

1. Open Rifle #200601 and click **View in 3D**. Wait for the loaded message. In the asset list, select the normal form with key `W1101_001`.
2. Left-drag horizontally to rotate the model. Vertical movement changes the tilt. Scroll to zoom. The bottom controls include **Rotation**, **Zoom** and **Auto-rotate**.
3. Click **Reset view** to stop rotation and restore the camera. For the HDD weapon, select the corresponding asset entry. On heroes with two forms this list is called **Character form**.
4. **Copy model ID** copies the displayed model number. For the normal rifle this is `1101`, while its item ID is `200601`. The model key also shows colour variant `001`.

Changing the view leaves the project’s scale untouched. To resize an external model, use [form scale in the wizard](hero-forms.md). To check how the weapon sits in the hand, open [Try on](hero-fitting.md) on the hero.

## Compare two versions

1. Display the normal model for #200601. Choose **Versions ▾** → **Pin as A**. If the button is disabled, wait for loading to finish. Comparison is available for supported geometry.
2. Return to the catalog, open Smart Rifle #200602 in 3D and select normal model `W1101_002`. Under **Versions ▾**, click **Compare with A**. The current model becomes B.
3. Start with **Side by side**. Rotation and zoom are shared. Switch to **Overlay** and adjust the amount of B. Then choose **Differences** and inspect the highlights.
4. If both versions contain textures, enable **Textures** and select comparable images. For models with shared clips, choose **Motion** and the same **Frame**. Without shared clips, compare the rest poses.
5. Close the comparison. From **Versions ▾**, choose **Replace A** for the next pair or **Unpin A**.

| Indicator | What it compares |
| --- | --- |
| Red on the model | Triangles and UVs, the coordinates used to place the texture |
| Gold on the model | Changed material slots |
| Orange on a texture | Changed RGBA pixels or an area present only in B |
| Blue on a texture | An area present only in A |

Parts and indices are matched in order. A rebuilt mesh may show many changes even with a similar silhouette. Pixel comparison includes transparency and mismatched edges. The comparison area is limited to 16,777,216 pixels. Pins for models and individual textures are kept separately in the current session.

## Other viewer tools

- [Materials](hero-materials.md) shows shader properties, surfaces and texture maps. Before switching assets, save your changes or deliberately discard them.
- [Animation](hero-motion.md) appears when motion data is available. You can inspect a standalone item’s model even if it has no animation controller.
- [Blender](hero-blender.md) offers exchange commands for available geometry and clips.

For a grey model, read the status line and its tooltip. The viewer can substitute a neutral material for a missing texture or skip damaged triangles. Verify the asset key against the [card](hero-cards.md) before editing a material. `Esc` or `Alt+←` closes the active side panel first and then the viewer.
