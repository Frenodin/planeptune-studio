# Library stand, rollback and diagnosis

These commands target the editor’s prepared shared test client for build `11797782`. Pass the client folder itself in `--stand`. Keep it separate from the Steam installation and library. History is stored alongside the client in a directory with the `.library-history` suffix.

## Read the journal and estimate space

Close the game and finish character and battle tests. Set up the [PowerShell variables](commands.md). The following two stand requests inspect its state and a proposed deployment. The manager checks the `.svs-editor-client` marker and client files. Do not create the marker manually.

```powershell
$stand = Read-Host 'EDITOR_CLIENT'
& $mgr library stand-status --library $lib --stand $stand
$raw = & $mgr library status --library $lib --profile $profileName
if ($LASTEXITCODE -eq 0) {
    $approval = ($raw | ConvertFrom-Json).approval
    & $mgr library apply-preview --library $lib --stand $stand --profile $profileName --expect $approval
}
```

| Field | What to check |
| --- | --- |
| `journal.state` | `idle` and `rolled_back` permit a new installation. `applied` indicates an active installation. `interrupted` needs a recovery review. For `foreign` identify the owning operation first. |
| `same_library`, `journal.selection` | Which library and profile own an active installation. Empty history may have no owner. |
| `journal.transaction` | Confirmation of the specific operation for rollback. |
| `history_bytes`, `total_history_bytes`, `shared_backup_bytes` | Size of the current operation, all history and shared backup data. The total includes the last figure. |
| `would_change`, `changed`, `space` | Proposed changes, actual changes and free space by drive. In `apply-preview` the `changed` field is false. |

To deploy use `library apply --library LIB --stand EDITOR_CLIENT --profile NAME --expect APPROVAL`. Obtain `approval` from `library status` for the reviewed profile. You can also pass it to `apply-preview`. Before deploying check [trust and decisions](cli-settings.md). The profile must be nonempty and have no unresolved conflicts. Reapplying the same deployed set may return `changed = false`. Roll back before switching installations. Read `stand-status` again afterwards.

## Restore the stand

1. Check the profile, library and `journal.transaction`. Preview with `library rollback-preview --library LIB --stand EDITOR_CLIENT --profile NAME --expect TRANSACTION`. Take `TRANSACTION` from the journal. This preview may save an archive of external changes.
2. If `changes` is empty, the rollback syntax is the same as the preview with `rollback` in place of `rollback-preview`. Expect `rolled_back` afterwards.
3. If there are changes, review `path`, `kind`, `before`, `installed` and `current` in every row, plus the `archive` field. Files may have been added, gone missing, changed or been replaced. If unsure, keep a separate copy and use the editor dialog.
4. For a reviewed list, append `--decision TOKEN:FLAGS` to `rollback`. This `TOKEN` identifies the change list. `FLAGS` contains exactly one uppercase letter per row in the returned order. `K` keeps the current state of that path and `R` restores the state before installation. Repeat the preview if a file or the list changes. Avoid generating these choices automatically.

## Recover an interrupted operation

The service command `library recover --library LIB --stand EDITOR_CLIENT` uses the journal without `--profile`. It can roll back an interrupted deployment owned by this library or a leftover temporary diagnostic set and clean up unfinished preparation. A normal completed installation remains active. Check `restored`, `cleaned` and `journal`, then repeat `stand-status`. If another operation owns the stand, keep its journal and locks intact.

## Isolate a problem in a mod set

`library diagnose --library LIB --stand EDITOR_CLIENT --profile NAME --expect APPROVAL MODE` runs diagnostics on a free stand using a reviewed nonempty profile. During each trial the manager may deploy a combination of mods to the client and roll it back. For checking just the archives use [`library verify`](cli-library.md).

- `auto` looks for a reproducible merge blocker in the profile. A successful result does not guarantee error-free gameplay.
- `steps` prints events as lines beginning with `@` followed by JSON. The controlling process responds `next` at each step.
- `guided` requires resolved conflicts. When `observe = true`, reply `problem` if the issue appeared or `ok` if it did not. When `observe = false` use `next`. Any other response or end of input stops the session.

The process checks a baseline, the full set, smaller dependency-aware sets and a repeat trial. The limit is 160 trials. Inspect `restored`, `trials`, `subset`, `roots` and `dependencies`. `confirmed` means the problem repeated, `partial` indicates a search with skipped alternatives, and `unstable` indicates a difference on repeat. `baseline` points to the base client and `clear` means the symptom was absent with the full set. With `limit` or `stopped`, avoid drawing conclusions about the cause.
