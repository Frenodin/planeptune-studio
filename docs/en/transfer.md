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
