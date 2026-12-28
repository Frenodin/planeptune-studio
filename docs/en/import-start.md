# Import from other games

Planeptune Studio can browse assets from 21 Neptunia releases and use selected assets in mods for **Sisters VS Sisters on PC**. Start with one installed game. You can inspect a model or listen to a clip without starting SvS or installing a mod.

In 0.2 Beta, source 22 lets you check the edition and add-ons for [Producing Perfection on PS Vita](import-pp.md). Version 0.1 Beta.2 added [Super Neptunia RPG](import-super-rpg.md) and [Megadimension VIIR](import-viir.md).

## Connect a source

1. In the manager, open **Settings → General → Folders**. Press `Ctrl+F` and search for part of the title.
2. Find the edition under **Import from other games**. The main **Game folder** above it points to SvS on PC. SvS on Switch has a separate entry.
3. Click **Browse…** and choose the root folder. For Re;Birth2, you should see `Steam_appid.txt` and the `data` directory at that level. Other editions have [different folder requirements](import-support.md).
4. Click **✓** and look for **Path verified**. This checks the initial set of files. Studio also validates model and media data when it reads them.
5. Click **Apply**. Restart the manager if you changed the path to SvS itself, a test client or the profiles.
6. In **Game editor**, open **Import from other games** on the left. Choose the title at the top or in the **Sources** tree. Wait for the record count to appear.

To correct a path, **↺** restores automatic selection for one row. **Reset** affects the entire current tab.

## First exercise with Uni from Re;Birth2

1. Choose **Re;Birth2 → Base and DLC → All categories**. Enter `351710/data/GAME200000.pac#2694`. If your copy has different numbering, search for `model/chara/051/002.ism2`.
2. Check the path on the right and click **View in 3D**. Compare the assembled outfit with **File only** in the **Show** list. Return to the browser.
3. Click **Select character…** and pick **#8 · Uni**. Switch from **Base** to **HDD**. The main file for this form is under `model/chara/310/`.
4. Click **Model · 3D**. You can stop here if you only want to check the appearance. To create a separate character, continue to the [hero wizard](import-heroes.md).

The selected file and the character at the top of the window are independent. Until you select a different character, the quick preview button opens Neptune or her transformed form, even with Uni’s model highlighted.

## Choose a workflow

| Goal | Action | Result |
|---|---|---|
| Identify an asset | [Search and copy the full ID](import-browser.md), then inspect [Related files](import-links.md) | Archive, path and evidence for each link |
| Examine an outfit or one part | [Inspect models and textures](import-models.md) | A temporary view in the editor |
| Compare captions and thumbnails | [Galleries](import-gallery.md) | Table and image paths across editions |
| Look up a game record by number | [Re;Birth items](import-items.md) or [data viewer](import-data.md) | Item card, table row or command |
| Assemble a character with equipment | [Fitting](import-sets.md) and [hero wizard](import-heroes.md) | A hero project, then `.svsmod` packages |
| Transfer a motion | [Clip and expressions](import-motion.md), [bone mapping](import-bones.md), [combat assignments](import-combat.md) | Settings for the selected form in a project |
| Use a section of a world | [Import a map](import-maps.md) | A `.svsworld` project or a standalone `.glb` where available |
| Save a voice line or a movie | [Import media](import-media.md) | A local file to assign in a project |

## If the list is empty

Check that the folder points to the selected edition. Then select the game root in the tree, choose **All categories** and clear the search box. See [import troubleshooting](import-issues.md) for the next checks.
