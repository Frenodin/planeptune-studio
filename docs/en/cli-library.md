# Profiles, load order and library checks

If a package appears in the library but the game cannot see it, check the archive, its membership in the profile and the target files in turn. These examples use the [PowerShell variables](commands.md) and the Lastation profile.

## Read the load order

```powershell
$raw = & $mgr library list --library $lib --profile $profileName
if ($LASTEXITCODE -eq 0) {
    $view = $raw | ConvertFrom-Json
    $view.order
    $view.packages | Select-Object id,version,active,disabled,sha256
}
```

Our `order` array contains `local.svs.extender` → `local.svs.studio.lua` → `local.welcome`. Lua requires the extender and the greeting requires Lua. The `packages` array may appear in a different order. It includes every archive in the library, including other versions and packages used by other profiles.

- `active` identifies the selected version in the specified profile. A temporarily disabled version has `disabled` set to `true`.
- `bytes` is the archive size. `unique_bytes` counts only contents that no other archive in the library uses. Actual space reclaimed during cleanup may differ.
- `dependencies` and `conflicts` describe manifest requirements. `fields`, `file_conflicts` and `unresolved` show the results of checking overlaps in the profile.

To compare files against a client, append `--target DIRECTORY` to `library list --library LIB --profile NAME`. Supply a prepared client root with a `BepInEx` directory. Read `modules`, `preview`, `error` and `conflict` even if the exit code is `0`. When we tested a directory without `BepInEx`, the successful response contained a scan error. Without an inventory, `state` is `unknown`. Other states reflect matches on disk — `installed`, `disabled` for disabled DLLs, `partial` and `absent`.

## Choose a check

```powershell
& $mgr library status --library $lib --profile $profileName
& $mgr library verify --library $lib --profile $profileName
& $mgr library audit --library $lib
& $mgr library support --library $lib
```

| Action | How to read the response |
| --- | --- |
| `status` | Lastation has three active archives and zero `unresolved` conflicts. This response also includes the profile confirmation value `approval` and settings revision `settings_revision`. |
| `verify` | Checks dependencies, conflict decisions and active archive contents for the profile. Use `audit` to cover disabled archives as well. |
| `audit` | Checks the entire library, including all archive contents, the build, SDK, profile order and conflicts. The example returned `archives = 3`, `profiles = 2`, `build = 11797782` and `sdk = 1`. |
| `support` | Short summary for a report. Lists versions and archive hashes for active packages in the currently selected library profile without names. Check `library.status`. It may read `unavailable` if the data cannot be retrieved. |

Neither `audit` nor `support` accepts `--profile`. Review any response before sharing it, including a short summary.

## Change profile membership

The following operations modify the library. Replace `ACTION` in `library ACTION --library LIB --profile NAME` with the action name and append the arguments in the table. For existing profiles, omitting `--profile` uses the selected profile. Take a [snapshot](cli-exchange.md) before making changes.

| Action | Arguments | Result |
| --- | --- | --- |
| `create` | — | Create an empty profile and select it. Use 1 to 80 characters without control characters or leading or trailing spaces. |
| `select` | — | Make an existing profile current in the library. |
| `preserve` | `SHA...` | Record an exact set from the library under a separate name while keeping the current selection. Include all dependencies and one version per ID. An existing name with different contents stops the operation. |
| `add` | `SHA` | Enable or restore a cached release. Preview alternatives with [`--explain`](cli-import.md). |
| `move` | `SOURCE_SHA TARGET_SHA` | Move the first enabled package to the second package’s former position. Breaking dependency order produces `Dependency order`. |
| `disable` | `SHA` | Disable an active release and remember its position. |
| `remove` | `SHA` | Remove an enabled or disabled release from this profile. The archive stays in the library until [cleanup](cli-storage.md). |

Before either of the last two actions, check [save and dependency impact](cli-saves.md). Repeat `list` and `verify` afterwards. Updating the test client requires [a separate deployment](cli-stand.md).
