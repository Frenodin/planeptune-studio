# Share a mod list, packages or a collection

A list answers “what am I missing?” A collection can reproduce the load order and conflict choices. Check which files you have permission to share before sending them.

| Goal | Action | Result |
| --- | --- | --- |
| Compare setups with a friend | **Snapshots… → Share mod lists…** | One `.svslist.json` without assets |
| Send enabled archives | **Import and profiles… → Export profile** | `.svsmod` files and `profile.svschoices.json` if choices exist |
| Reproduce order and selected values | **Mods → Collections…** | Enabled archives and `profile.svscollection.json` |
| Move all your profiles to another drive | [Relocate the library](storage.md) | A storage location for continued use on your PC |

## Compare lists without installing anything

1. Create a [snapshot](snapshots.md). Open **Share mod lists…**, select the snapshot and click **Save list…**. The file records IDs, versions, SHA-256, order and enabled state. It leaves out settings, local paths and game files.
2. In another profile choose **Open…**, then **Check list**. Select **Only missing** for a shorter list. Click any row for details and the expected hash.
3. Distinguish **In library** from **Matches**. In the first case the exact archive is available locally, but its position or state in the selected profile may differ. Other results indicate a different version, damage, missing content or an ID or SHA-256 mismatch.

We checked the `Shelf A` list from Armory against a library containing only the modules used for Radio. All three packages were missing. The `Radio 8s` snapshot matched its own profile **4 out of 4**, with no missing packages. Comparison leaves profile membership unchanged.

## Export archives from the library

1. Verify the profile and resolve conflicts. At the bottom of the library, enter a **new** folder outside the storage location. Choose another name if the destination already exists.
2. Click **Export profile**. Compare the number of `.svsmod` files with the enabled package count. Armory produced three archives and `profile.svschoices.json`.
3. To import into an empty profile, select the archives and the choices file **together**. Decisions require the exact same set of archives. If any of them has been updated, create a fresh export or select values again.

A regular export omits the load order. If order matters, use the next option.

## Share a collection with load order

1. Open **Mods → Collections… → Export collection…**. Choose a parent folder. Studio creates a timestamped `Studio-…` directory. Look for `profile.svscollection.json` next to the archives.
2. Transfer the whole directory and keep the filenames intact. An extra `.svsmod`, a missing package or a hash mismatch will stop verification. The descriptor supports up to 4,096 packages and 4 MiB.
3. On the receiving side open **Collections…** and enter a **new** name such as `Armory copy`. Use **Choose and check collection…** and select just `profile.svscollection.json`. The manager finds the adjacent archives.
4. Review the versions and disk space. Click **Import into new profile**. Review the code list. Compare the order and [both rifle prices](conflicts.md) with the source profile at export time.

Check [trust](trust.md), [settings, saves](profiles-data.md) and disabled entries separately in the new profile. Your project sources are also [stored separately](project-relink.md). For terminal checks, see [exchange commands](cli-exchange.md).

## Send the saber discount to a friend

Suppose you finished [the no-code lesson](make-mod.md) and want to share the **600** version. The project may already contain the next price of 650. Open **Mods → Effective fields** for `Saber` and check the **In profile** column for weapon `200502`. A profile export uses the enabled packages.

1. Check the **Mods** tab. This example needs only the price data and StudioFields. If other mods are enabled, use a separate profile for sharing. Leave your regular setup intact.
2. Open **Import and profiles…**. At the bottom of the library, enter a new folder outside the storage location and click **Export profile**. Open the resulting folder. Our profile had no conflicts and produced two files.

| File in our example | What the other player receives |
| --- | --- |
| `local.svs.records.a86acf1362ec99aa-1.0.0.svsmod` | One price edit. The letters and digits in the name can change with the edit. |
| `local.svs.studio.fields-1.1.0.svsmod` | A shared component containing `StudioFields.dll`. Tell the recipient that this package includes executable code. |

If you can redistribute both files, send them together. Include the versions and instructions for removing the mod. If your friend already uses the shared component, have them check its version and source before importing. Keep your project for future edits. Your friend can play without your game folder, logs or saves.

> Beam Saber MK-2 discount, item #200502. Studio 0.1 Beta.1, Steam build 11797782. Buy for 600 instead of 750. Sell for 375. Includes price data and the unsigned StudioFields 1.1.0 component. Check the source before installation. To remove the discount, disable the price data package. If the profile was deployed to a test client, roll it back first.

**How to check the handoff.** We created a profile called `Reader` in a separate empty library and [imported both packages](install-mod.md#s2). Both files matched the original checksums, and the manager reported zero conflicts. **Effective fields** showed one change, a buy price of 750 → 600. This check required neither the author’s project nor a running game.

If you see 650, compare the data package ID with the one enabled by the author. If you see both offers, [check for a conflict](mod-help.md#s5). To include a decision already made across several mods, [share a collection with load order](transfer.md#s3).
