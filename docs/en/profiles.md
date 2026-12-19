# Profiles, load order and mod details

A working profile defines what the next installation should contain. Keep two profiles, for example `Lastation` for a greeting and `Armory` for price changes. This leaves your greeting profile intact while you experiment with the other one.

## Enable, disable or remove

Open **Mods** and check the profile and installation target selectors at the top. Select the game folder to inspect installed files. The manager deploys packages to a shared stand.

| Action | Result in the library |
| --- | --- |
| Check a package | This version is enabled in the profile. A dependency selection dialog may open |
| Clear the check mark | The profile remembers this version as disabled. It can be enabled again |
| **Remove from profile** | The package remains in the library outside this profile. You can add it back |
| Choose another version | Only one version per ID can be enabled. Check which settings, decisions and trust rules carry over |

Profile edits are saved immediately. The stand retains its previous files until [deployment](deployment.md). If other packages depend on the one you disable, review the impact list. Save a [snapshot](snapshots.md) before experimenting.

## Change load order

In the [two rifle edits profile](conflicts.md), `local.svs.studio.fields` comes first. Both edits depend on it. The two edits can swap places.

1. Clear the search field. Show all packages and click **Reset sort** if you previously sorted by a column.
2. Select the edit with index `02`. Click **↑** or drag it to the row with index `01`. Watch the **Index** column.
3. Open **Graph** and check that the arrows still run from the adapter to both edits. An edit cannot move above a required dependency.
4. Click **Refresh**. Check the order again and read the buy price under **Effective fields**. Press **↓** to restore the previous sequence.

Clicking a column heading changes the view. To confirm the installation order, open **Deployment plan**. The package index, local number and order of events in the [plugin log](dependency.md) can all differ.

## Find a specific version

Filter the list by all, enabled, disabled, installed or outside the profile. Installation status refers to the selected folder. Enter an ID, package number, name or author details. If the results are empty, clear the category and group filter. Check the selected version’s name, signature, paths, files and dependencies beside or below the table. Copy the ID for a report.

**Verify profile** checks the current set. **Verify library** is useful if you suspect damage to other versions. Avoid removing files from the shared object store manually.

## Add a local details card

Select `local.welcome` and open **Details**. Set the author to `Lastation Workshop`, category to `Examples`, tags to `lua, field.enter` and groups to `Training`. Save, search for the author and filter by group.

- Details are keyed by ID. Versions of one package share the same card. Its description and icon have no effect on the signature or publisher in the manifest.
- Enter up to 120 characters for the author, 6,000 for the description and 64 for the category. Tags and groups each allow up to 24 different values of 64 characters. Separate them with commas.
- A gallery holds up to 12 images, each up to 16 MB. Select one and click **Remove** to take it out of the card. The mod icon appears when the gallery is empty.
