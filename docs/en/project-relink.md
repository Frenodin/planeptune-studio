# Move a project and recover assets

After a move, a project may open with a missing portrait or model. The document refers to prepared assets. **Find resources…** checks files against those references and restores exact matches to the project folders.

## Move the whole project

1. Save the documents, capture a [named version](project-versions.md) if possible and [test export](project-review.md). In **Mod project**, click **Open folder** and record the name and path.
2. Close the editor. Copy the entire project ID folder into `Studio` under the new projects directory. Keep its name, structure and internal folders. Include `Project.svsstudio.json`, documents, assets, `Templates`, `.history` and `.versions` where present.
3. If the destination already contains a project with that ID, avoid merging the folders manually. Create a separate project from a version first to obtain a different ID.
4. Set the desired projects root in settings. In **Mod project**, select the project and click **Open**. Compare its contents, versions and export results with the original. Keep the old folder until the checks finish.

For a full portable installation upgrade, see [workspace transfer](recovery.md). Mod profiles, the game installation and player saves live separately. If your project creates records, also check the selected library and [ID reservations](project-ids.md).

## Restore Vega’s missing portrait

Suppose you assigned a [portrait](hero-media.md) earlier and only part of `Heroes/Assets` made it across. If the project never had a portrait, assign one in the wizard first.

1. In **Mod project**, click **Find resources…** → **Folder…**. Select a regular directory containing a backup of the original project or its prepared assets. Manual entry requires an absolute path.
2. Click **Search**. Studio checks files in subfolders by SHA-256. The file name can differ. On a large drive, start with a small folder. **Stop** interrupts the search.
3. Find the missing PNG, select the row and verify the full path and owning documents. For Vega this could be `Heroes/46.svshero.json`. A single match is selected automatically. For multiple matches, select one copy or choose **Skip**.
4. Resolve all ambiguous rows and select at least one file. Click **Restore**. Studio rechecks the data and copies the selected files into the project. Original files stay in place.
5. Search again. The missing count should fall. Open Vega and check the image, then repeat the export test.

To undo the latest restoration, click **Undo restoration** in the same window or go back one step in [History](project-history.md). After undo, the restored files will again be missing from the working folders.

## Read the summary

| Message | What to do |
| --- | --- |
| No matches | Check backups of the prepared asset. A resaved picture can look identical while containing different bytes. For a new version, use normal import. |
| Content differs | That path already holds different data. Studio keeps it in place. Preserve both copies separately and check history or recover the project from a good version. |
| Skipped | Check file and folder permissions. Studio skips symbolic links and Windows reparse points. |
| Refresh the project and search again | The inventory, files or active project changed between search and application. Reopen the intended project and start again. |

This tool locates hero and hero template assets, look parts and media replacements. For a missing document, original Blender scene or game container, use a backup of those data. Asset search cannot regenerate missing content.
