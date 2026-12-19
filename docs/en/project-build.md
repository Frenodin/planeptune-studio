# Build a project and resolve file conflicts

**Build project** creates one checked folder from saved documents. It can contain `.svsmod` packages, modified game bundles and additional resources. Start by identifying what each editor produced.

## Build the saved documents

1. Save your changes, close child windows and check the project title. Capture a [version](project-versions.md) if needed.
2. Open **Mod project** → [Project review](project-review.md). Click **Test export** and resolve any errors. The test exposes conflicts before a permanent build is written.
3. Click **Build project**. Leave the source documents unchanged until it finishes. Studio repeats export, checks outputs and verifies the source inventory.
4. On success, click **Open build**. In a named project look under `Exports/Build-…`. For shared projects, check the export directory in settings. Record the path of this particular build.

## Identify the output

| Path in the build | Purpose |
| --- | --- |
| `project-output.json` | Build manifest, format version, game build number and checksums for sources and outputs |
| `Packages` | `.svsmod` packages. For [library import](library.md), include the full set of packages needed by your mod and its dependencies |
| `Files` | A tree of files relative to the game installation, for example `neptunia-sisters-vs-sisters_Data` or `BepInEx`. Test on a separate game copy and retain originals for rollback |
| `Resources` | Other files grouped by document. Check the relevant editor’s instructions for their intended use |

Only directories that are needed appear. In [Northern Patrol](project-start.md), Vega produces hero packages while the new item and shop listing require modified table files. Importing `Packages` alone does not include the edits from `Files`. For supported field edits, a separate `.svsmod` option is available in the [record editor](project-records.md).

In `project-output.json`, `sources` maps documents to their SHA-256 checksums. Each entry in `files` has a `path`, `sha256` and `documents`. The last field identifies the documents that produced this output. If both documents appear for `local.svs.extender` in the Vega and Lookout example, the shared package only needs to be included once. Build a fresh folder after changing source data.

## Why some edits merge and others conflict

For two variants of the same game bundle, Studio checks their structure against the original game. Identical outputs are reused. Compatible `MonoBehaviour` tables can accept independent edits to different fields when the structure stays intact.

For example, built-in [skill #6043](hero-skills.md) has power 150 and break 120. One document changes `skill_power_` to 165 and another changes `break_power_` to 125. With the rows and all other data unchanged, a combined result can keep both values. If the second document also sets power to 155, the same field has two different outcomes. Look for `DbSkill.datas_ #6043.skill_power_` and the values 165 and 155 in the report.

1. Find both document names in the error. Decide which value to keep.
2. Clear the competing field edit in its source editor, save and repeat the export test.
3. For **Conflicting output**, compare package IDs and target paths. Keep one compatible dependency version. Renaming an archive alone leaves its internal ID and paths unchanged.
4. If documents make incompatible changes to table length, row ID order, bundle members or a non-table object, consolidate the edits in one source or build the variants separately. Verify each build.

If an error occurs, this command produces no new final build folder. Previous successful builds stay on disk. To undo a deployed file, restore the previous set on the stand or use [profile rollback](deployment.md). Undoing a document edit in Studio leaves deployed files in place.

## Repeatable verification

To verify every checksum and obtain a separate report with paths and an exit code, use the [command-line build](project-cli.md). Checking export alone requires no game launch.
