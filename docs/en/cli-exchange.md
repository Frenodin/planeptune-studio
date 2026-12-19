# Profile snapshots, mod lists and collections

Use a snapshot to return to a previous configuration in your library. A list without archives is enough to check a setup on another computer. To transfer mods and their load order together, export a collection.

## Compare the current profile with a snapshot

Use the [PowerShell variables](commands.md). Our Lastation profile already has a snapshot called `Relay A`. Substitute a name from your own list. Pass names containing spaces as one argument.

```powershell
& $mgr library snapshot --library $lib --profile $profileName list
$raw = & $mgr library snapshot --library $lib --profile $profileName diff 'Relay A'
if ($LASTEXITCODE -eq 0) {
    $diff = $raw | ConvertFrom-Json
    $diff.equal
    $diff.before.order
    $diff.after.order
}
```

We received `equal = true`. On both sides the order began with the extender and ended with the greeting. For differences, compare the versions, hashes and `enabled` flags in `releases`, then `order`, `slots`, `choices`, `parameters` and `unresolved`. Snapshots include disabled releases and user overrides. Game slot contents are backed up [separately](cli-saves.md).

Append one of the following actions to `library snapshot --library LIB --profile NAME`.

| Action | Purpose |
| --- | --- |
| `list` | List names in this profile. |
| `save SNAPSHOT` | Verify releases and create a snapshot under a unique name. The response includes `digest` and the index size increase in `bytes`. |
| `diff SNAPSHOT` | Compare the current profile with a snapshot and get separate `restore` and `delete` confirmations. |
| `diff FROM TO` | Compare two snapshots with each other. This supplies no confirmations. |
| `restore SNAPSHOT --expect TOKEN` | Restore profile membership and decisions using the `restore` value. Checks exact archives and whether the saved state can be reproduced. |
| `delete SNAPSHOT --expect TOKEN` | Delete the snapshot using the `delete` value. This may make referenced archives eligible for subsequent [cleanup](cli-storage.md). |

Before restoring, save the current state under a new name and request `diff SNAPSHOT` again. Afterwards check `equal`, [profile integrity](cli-library.md) and release trust. The client on disk changes only during a [separate deployment](cli-stand.md).

## Compare lists without sending archives

Use `library mod-list --library LIB --profile NAME` followed by one of two actions.

- `export SNAPSHOT --output NEW.svslist.json` creates a new file outside the library from a saved snapshot. It includes the game build, checksum, IDs, versions, hashes, enabled flags and positions. It omits user settings, conflict decisions and mod files. The file limit is 8 MiB.
- `check FILE.svslist.json` compares the list against the library and profile. `found` counts exact archives available. `matched` also checks profile state and order. If `found = count` but `equal = false`, look for differences in `rows` and additional entries in `extra`.

In the rows, `missing` means the mod is absent, `other` means other versions are available, `mismatch` indicates a version or hash discrepancy and `damaged` means local archive verification failed. The comparison downloads no packages. All three releases matched in the full Lastation test list. A second list containing just the two dependencies returned `found = 2`, `matched = 2` and `equal = false`. The greeting `local.welcome` appeared in `extra`.

## Transfer active archives

Choose a new folder outside the library for either method. The profile must be nonempty and all conflicts resolved. The manager checks the hash of each reconstructed archive.

| Syntax | Folder contents |
| --- | --- |
| `library export --library LIB --profile NAME --output NEW_DIR` | Active `.svsmod` files. If there are conflict decisions, the folder also includes `profile.svschoices.json`. Inspect the folder because `exports` lists archive paths. |
| `library export-set --library LIB --profile NAME --output NEW_DIR` | Active archives and `profile.svscollection.json` with exact hashes, order and decisions. Up to 4096 packages and a description up to 4 MiB. |

Keep a received collection in one folder without unrelated `.svsmod` files. For [preview and import](cli-import.md), supply only `profile.svscollection.json` and a new profile name. A successful import selects that profile. Check author settings, trust and save binding separately. For a regular export, import the archives and the choices file if present.
