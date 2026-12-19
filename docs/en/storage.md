# Disk space and library transfer

Archive size, library growth and free space for installation answer different questions. Transferring a library needs room for a verified copy. The original folder remains in place after transfer.

## Choose an estimate

Open **Mods → Import and profiles…**. Three related buttons appear in this window.

| Button | Location | What it tells you |
| --- | --- | --- |
| **Preview size** | In the import section after selecting archives | Packages in the resulting set, new data file count and size, library growth including the index |
| **Check disk space** | In **Shared test stand** | Whether there is enough room to [apply the profile](deployment.md), stage temporary files and restore the original data |
| **Calculate space** | Inside **Library and stand cleanup** | How much can be removed in the selected areas and which releases or older transactions would be affected |

### Read per-drive estimates

Check which drive contains the library, stand and history. Each drive shows **estimated peak** and **free** space. If space is insufficient, **Short by** shows the deficit. Hover over the estimate for sizes in bytes.

Peak usage includes the space needed at the same time while the manager prepares files, stores original data for rollback and writes metadata. It accounts for filesystem allocation units. Space that may be freed later receives no advance credit. **Reused** shows existing data that can be used again.

For example, previewing the same three [greeting archives](first-mod.md) in `Lastation` required no new data files. Previewing a replacement of `main.lua` with the English version required one new 84-byte object. Library growth also includes information about the new release. Compare object count, growth and peak space separately.

If space is short, free it on the indicated drive and repeat the calculation. If the profile is empty, conflicts remain unresolved or a different installation is active, check [stand status](deployment.md) first. Free space can change after the estimate.

## Review a cleanup list

Finish testing and roll back the active installation. Shared cleanup needs an available stand that is ready or has completed rollback. The manager considers all profiles in the library.

1. Expand **Library and stand cleanup**. The first three areas in the table are checked by default.
2. For the first preview leave only **Map geometry cache** checked and click **Calculate space**. Review the total and the cache row. Files remain in place at this stage.
3. To review other areas, change the selection and recalculate. Changing a checkbox hides the previous list. Scroll through the entire report, including release and transaction IDs.
4. If there is anything to delete, **Permanently delete listed items** appears. This button starts deletion. Leave it untouched when estimating space only. Keep a separate [backup](recovery.md) of releases you need first.

| Area | Effect of deletion |
| --- | --- |
| **Map geometry cache** | Removes verified `GeometryCache` data. Opening maps again rebuilds the cache |
| **Unreferenced files** | Removes objects outside the index when the contents match the file name by SHA-256 |
| **Old rollback points** | Removes eligible older history owned by this library and unused shared backup data. Keeps the latest transaction |
| **Versions outside profiles** | Removes unused releases and data files no longer needed. Bringing a release back may require importing its exact archive again |

Disabled mods, matching dependencies, [snapshots](snapshots.md), [save archives](profiles-data.md) and journal entries may retain a release. In the tutorial library, `Radio` uses `local.welcome` 1.0.1 while `Lastation` retains 1.0.0. The earlier version is still needed. Compare both profiles before assuming the estimate is wrong.

After cleanup run **Mods → Audit library**. If the manager says the list has changed, recalculate and review the new result.

## Transfer the library to a different drive

1. Confirm that the source library passes an [audit](diagnosis.md). Close other windows using the library. Roll back the active installation on the stand. Record the original path.
2. Open **Settings → General → Folders → Mod manager and projects**. On the **.svsmod library** row click **Transfer…**. The path field must match the saved value. If a startup argument sets the path, the transfer button is absent from this row.
3. In **Transfer library**, check **Source**. Click **Choose drive or folder…** and choose a parent directory. The manager proposes the name `Studio Library`. Check the full path, for example `D:\Mods\Studio Library` if `D:\Mods` already exists and the final folder does not. Choose a separate location outside the source, client and history.
4. Click **Transfer or resume**. To stop before the path switch, click **Pause** and wait for confirmation that the source path was retained. To resume, enter the same destination and keep the source files unchanged. If the copy differs, inspect the source and choose a new name.
5. Wait for **Path verified and saved. Original folder retained.** Check the copied and reused sizes, file, profile and snapshot counts, and SHA-256. If a stand is configured, the number of verified history files appears separately.
6. Click **Back**. The new path is already saved. Open **Mods**, check the selected profile and snapshot list, then repeat the audit. In the example `Radio` and `Lastation` together with the empty `default` give three profiles and two snapshots — `Radio 8s` and `Relay A`.

Rollback history stays alongside the stand. Library transfer leaves project and export directories in place. Before going back, check for new data that exists only in the copy. You can point [folder settings](settings.md) back to the original library. This switches working folders without merging changes from both copies.

For command-line use see [library maintenance](cli-storage.md).
