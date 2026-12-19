# HDD looks and the processor library

A look stores edits for one built-in HDD model. Build a pair of luminous Polaris wings for Uni. Stats and available moves are configured separately in [battle forms](hero-transformation.md).

## Open Uni’s look

1. Activate the project that should contain the look. From Uni’s card #6 open [Try on](hero-fitting.md) in 3D.
2. Click **Switch to HDD**. If only the body is visible, click **Show HDD parts**. Wait for assembly and choose **Create or open look**.
3. At the top of the panel, check `C0610_001` and `DbAttach` #250601. For a separate variant, enter `uni-polaris` in the key field and click **Open / +**. Start with a lowercase Latin letter. Continue with lowercase letters, digits, `_` or `-`, up to 48 characters total. Avoid reserved Windows names.
4. Fill in both names, for example “Полярис” and `Polaris`. Each accepts up to 80 characters. Choose **Side by side** to see the original and the edited model at once.

If the button says **No separate HDD form**, choose a hero from #1–8. A look is tied to a specific model, attachments and skeleton. Opening another hero’s key will not automatically transfer the look.

## Replace two wings

1. Under **Part and action**, choose the right wing `LOC_T08`, then **Replace · Prism**. Keep the mount at `LOC_T08`.
2. Enter X, Y and Z offsets of `0`, `0.03` and `0` metres. Leave all rotation axes at 0 and scale axes at 1. Each axis allows an offset of −5 to 5 m, rotation of −360 to 360° and scale of 0.01–10.
3. Under **Glow mask**, choose **Lines and energy**, colour `#60CED4` and intensity `2`. Click **Apply to part**, then **Mirror to paired side**. Check the left wing `LOC_T09`.
4. Inspect the **Back** and **Side** views. Switch from **Daylight** to **Dusk** and compare with **Glow** unchecked. To save the colour, set a mask on the part itself. The display checkbox only changes the preview.
5. Click **Save**. The project gains `Looks/uni-polaris.svslook.json`. To reopen it, select the key and click **Open / +**. After setting up the transition, compare it with the [saved Polaris file](exercises.md#s8).

Intensity ranges from 0 to 8. Stock parts offer **Game mask** when the material has emission data. Prism offers **Neon lines**. Wings also offer **Wing energy** and **Lines and energy**. If a paired part lacks the required mask, remove the glow or configure that part separately.

## Other part actions

| Goal | How to do it |
| --- | --- |
| Restore one part | Choose **Keep**, set the mask to **Unchanged** and apply |
| Remove or shift a stock module | Choose **Hide** or **Adjust stock part**. Check the mount and apply before switching parts |
| Test a mount | Use **Replace · crystal**, check the position in motion and then restore or replace the marker |
| Replace the set | **Prism set** replaces compatible parts. Existing eye and hair styling is preserved. **Reset all** also removes a custom transition |
| Style the face | Choose **Face** → **Style eyes**. Set iris and symbol colour, then choose Original, None, Diamond, Star, Ring or Cross |
| Edit hair | Choose **Style hair**. Back locks accept 50–130% and fringe 75–115%. Leave the tint blank for the original colour. Check the **Portrait** view |

Body and glove slots allow a limited selection of replacements. An unavailable action disables application. For your own rigid module or glove, choose **Replace · AssetBundle** → **Import part…**. Prepare a UnityFS bundle up to 64 MiB for Unity 2021.2 Windows x64 with one unambiguous prefab, local materials and no scripts. A skinned mesh is accepted only with rigid single-bone binding and identity transforms. Import a full rigged model through the [hero wizard](hero-forms.md).

## Try another hero’s processor

**Processor library…** opens a list filtered by game, hero, part, side and mount. A processor here is an HDD module. Use **Copy ID** to record its number for reference.

- For the current hero, **Go to part** selects the corresponding module in the look.
- For another SvS hero, **Try on** checks bone chains and side, then displays the part at a compatible mount. Choose the matching part for the opposite side separately. Imported bundles and borrowed modules cannot be mirrored.
- Rows from other games may be reference-only. Check **Unavailable parts** and the explanation for the selected row. If the list is empty, click **Reset filters**.

## Review, build and roll back

Pause an [animation](hero-motion.md) at a troublesome pose, enter a note of up to 200 characters and click **Bookmark frame and view**. Keep up to 256 marks, return with **Go to frame** and remove resolved notes. Marks and camera settings stay in the project. The part counter shows the size of added bundles, textures and materials.

If the project contains a saved [NEXT hero](hero-forms.md) based on Uni, select its ID and click **Check NEXT mounts**. HDD and NEXT need distinct prefabs. Matching sockets still require a motion check.

In the project window, click **Test export**, **Build project** and **Open build**. Include one edited look per hero in a set. Notes alone cannot be exported without a part or transition change. The look requires `local.svs.extender`, `local.svs.studio.looks` and the `local.looks.…` data package. After importing, open **Mods** → **HDD looks**, select Uni’s variant in the profile and apply the profile. Select the look again after updating the package.

Use ↶ to undo the last edit and ↷ to redo it. A compatible draft is restored on opening. Undo returns to the saved look. In the profile, **Original** restores the standard appearance while retaining your project.
