# Deployment plan and installation rollback

Applying a profile copies selected files to the shared test client. Rolling back removes that installation and keeps the profile in the library. Keep the game closed for both operations. To see which files would reach the stand, stop at the plan.

## 1. Choose a profile and folder

1. Open **Mods**. Under **Mod profile** choose `Armory` from the [two rifle prices](conflicts.md) example.
2. Set **Installation target** to **Shared test stand**. Hover over the list to see the path. **Game folder · view only** shows files with deployment disabled for that target.
3. Check **Conflicts** and **Effective fields**. For this exercise select **690** for buying and **360** for selling. Both edit packages and the `local.svs.studio.fields` adapter version 1.1.0 are enabled.
4. Click **Verify profile**. After a successful check open the **Deployment plan** tab or the button with the same name and a count.

If the path is missing or the client is unavailable, check [shared stand setup](stand.md). To return to a previous selection of versions and profile decisions, take a [snapshot](snapshots.md) first.

## 2. Read the file tree

The summary shows enabled and unsigned packages. When a plan is available, **Create** and **Present** count files separately. Expand the package rows. The order starts at `00`. For each package check its ID, version, card author and signer. A `+` next to a path means a new file will be created. A `✓` means a file with matching contents is already present.

Our test preview with an empty plugin directory gave the following result. We inspected the plan without installing or starting the game.

| Armory participant | Files in the plan with 690 selected |
| --- | --- |
| Shared adapter | `StudioFields.dll` |
| Package B | `0.svsfield.json` for the buy price of 690 and `1.svsfield.json` for the sell price of 360 |
| Package A | No files. Its only proposed value, 640, lost to the selected price |

That gives three enabled packages and three new files. When the test directory already contained the matching sell price edit, the plan showed two new files and one present. Choosing 640 shifts the buy price to A while B still supplies the sell price. Each package has its own file path. Check the ID and **Effective fields** even if a package appears as **Partial** in the table.

## 3. Apply the reviewed set

1. Close the game and finish character, route and battle tests. In the plan click **Apply and roll back…**. The library opens at the **Shared test stand** section. You can also reach it through **Mods → Import and profiles…**.
2. Click **Refresh stand status**. If a different set is installed, roll it back first. Check the profile and folder shown in the section.
3. Click **Check disk space**. If space is short, review the [per-drive estimates](storage.md). The manager checks space again before writing.
4. Click **Apply to stand**. If **Review executable files** opens, check the [code source](trust.md) and paths. Expect the StudioFields adapter in this example. Click **Cancel** for unfamiliar files.
5. Wait for the installed profile, added file count and history size. Refresh the status again. Reapplying the same set may reuse an already verified installation without creating a new history entry.

Planning, verification and deployment answer different questions. Successful deployment confirms the file state. Check in-game behavior separately when your task requires it.

## 4. Roll back the installation

Open the stand section in the library and check the installed profile name. **Roll back installation** targets the operation recorded in the journal even if you have selected another profile in the list above. If the files have remained unchanged since installation, rollback may complete immediately. Wait for **Rollback complete**.

If external changes are present, **Rollback review** opens. Compare size and SHA-256 for each path under **Installed**, **Current** and **Before installation**. **Replaced with identical content** means a different file instance now contains the same bytes.

| Choice | When to use it |
| --- | --- |
| **Keep current file** or **Keep deleted** | You want to retain an edit or deletion on the stand |
| **Restore original file** | The file existed before installation and you want that version back |
| **Remove from test client** | The file was absent before installation and you no longer need its current copy on the stand |

**Open folder** takes you to the report. Copies are stored next to it with names like `SHA-256.bin`. If unsure, click **Cancel**. The **Roll back** button becomes available once you have chosen an action for every row. Files kept manually can affect the next plan.

## If an action is unavailable

- **Apply and roll back…** is disabled. Check the target, enabled packages and the message above the tree. Resolve conflicts and directory scan errors.
- **Apply to stand** is unavailable. Check [trust](trust.md), space and installation state. Changes to package selection, settings or conflict decisions require rolling back the previous installation.
- **Another installation profile owns the stand**. Return to the library and history used for deployment. Selecting another row does not transfer ownership.
- After an interruption the manager checks the journal at startup and may restore original files or remove unfinished preparation. If the check fails, free the stand and click **Retry stand check**. Keep the [logs](reports.md) before further [recovery](recovery.md).

For automation see the [stand command reference](cli-stand.md).
