# The .svsmod library

The library stores package versions. A profile picks the versions that should work together. Multiple profiles can use the same package and share its stored files.

> Adding a file for the first time? [Follow the installation and rollback walkthrough](install-mod.md).

## Create an empty profile

1. In the manager, open **Mods → Import and profiles…**. The editor also has a shortcut to the **Mod library**.
2. Choose **New profile…**, enter `Armory` and click **Create profile**. Pick a unique name of 1–80 printable characters without leading or trailing spaces.
3. Check the name in the top selector and the package count for that profile. Rows marked **In library** can be visible even when the profile is empty.

## Import a set

For this exercise, prepare [two rifle price edits](conflicts.md) and one copy of their shared `local.svs.studio.fields` package. If both exports include an identical copy, select it once.

1. Click **Choose packages…** and select the three `.svsmod` files. You can also paste one full path per line. Remove quotes and comments.
2. Choose **Preview size**. The first count is the number of packages in the resulting profile. The next one counts new payload files. The growth estimate includes the index. Hover over the estimate for disk space details.
3. If prompted to [resolve dependencies](dependency.md), check the proposed additions and replacements. Preview again after editing the list or changing an archive.
4. Click **Import into profile**. If a [code warning](trust.md) appears, check each path against the files you expect. This example uses a fresh export from your own editor.
5. Return to **Mods → Conflicts**, select 640 and check the resulting prices. In the library, click **Verify profile** to check dependencies and the SHA-256 hashes of the selected profile’s packages.

A second preview of these three unchanged files in the same profile reported **0 new files and 0 B of growth**. A change to membership, versions or metadata can still require an index update even if the payload is identical.

## Read the table

| Column | How to use it |
| --- | --- |
| Number such as `#004-01` | A shortcut within your library. Share the package ID and version with other people |
| Name and icon | Hover for the ID. Choose a local picture or reset it to show the initial |
| Version and files | Check the package manifest. One archive can contain several resources |
| Signature | Inspect the key and the policy of the selected profile |
| State | **Add to profile** reuses stored data. **Remove from profile** keeps the files in the library |

## Import a batch

Open **Import queue…**. Choose **Add files…** or **Use library paths**, then **Start import**. The queue accepts `.svsmod` files only. For a [delta update](updates.md), select one `.svsdelta` in the main window.

- **Pause current** suspends the job being processed. **Stop queue** stops the batch. Wait until the queue has been saved.
- After restarting, return to the same profile and resume. Check the imported, duplicate, paused and error counts.
- If an archive moved, changed or became unreadable, inspect its path and hash in the details. Restore the correct file and click **Requeue**. Add a new row for a different file.
- **Remove row** and **Clear finished** affect the job list. They leave the source files and imported packages in place.

For packages that depend on each other, preview the set together. The queue checks each archive separately.

## Next steps

For installation, review the [deployment plan](deployment.md). To give the files to another person, [export the profile](transfer.md). To reclaim space, review the [cleanup report](storage.md) first.
