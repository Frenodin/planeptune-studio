# Standalone plans and file-based profiles

These commands run without the `library` prefix. They target a prepared test stand, saved plans and a `profiles.json` catalog. For a user library with `library.json` see [profiles](cli-library.md) and the [shared client](cli-stand.md).

## Prepare a plan from archives

The stand must pass checks for the `.svs-audit-clone` and `.svs-test-stand` markers, build `11797782` and the hashes of `GameAssembly.dll` and `global-metadata.dat`. Use an existing test copy and its absolute path. If validation fails, stop and check which client you selected. Keep your Steam installation separate from these commands.

After [verifying the packages](commands.md), request the greeting mod and offer the extender and Lua as available dependencies.

```powershell
$testRoot = Read-Host 'STAND'
& $mgr plan --stand $testRoot --available $core --available $lua $welcome
```

| Command | Purpose |
| --- | --- |
| `plan --stand STAND [--available PACKAGE]... PACKAGE...` | Check files and resolve dependencies. Positional archives are explicitly requested. Repeat `--available` for each additional candidate. |
| `stage --stand STAND --output NEW_DIR [--available PACKAGE]... PACKAGE...` | Calculate the same plan and lay out files of selected packages in a new directory outside the stand. Supply an existing parent folder. |
| `apply --stand STAND --profile HISTORY --plan PLAN.json PACKAGE...` | Apply a reviewed plan to the stand using the exact archives, including dependencies. `HISTORY` is a separate transaction directory outside the stand. |
| `rollback --stand STAND --profile HISTORY` | Roll back the installation using the same transaction history. This command rejects archive arguments. |

Expect `local.welcome` under `requested`. Check `steps`, the selection `reason`, `dependencies`, versions, `archive_sha256` and paths in `files`. Duplicate package IDs in these input archives are invalid. For `verify`, `plan`, `stage` and `apply` the `--` separator ends option parsing before positional file names.

A saved plan is the exact JSON response from `plan` with the absolute stand path, encoded as UTF-8 without a BOM. Keep log text out of this file. During application, the manager recomputes the plan using current stand contents and the supplied archives and compares it with the approved plan. If you see `saved plan differs`, check for changes and review a new plan. Keep the history directory until rollback is confirmed.

## Use an existing profile catalog

A separate command family takes `--profiles DIR` containing a format 1 `profiles.json` file. The catalog lists archives with paths and hashes, named profiles, requested IDs and pinned plans. Exactly one profile must be empty with no plan. A `candidate_archives` set allows candidate checks without an approved plan. Activating a populated profile requires a plan.

| Syntax | Effect |
| --- | --- |
| `preview --stand STAND --profiles DIR --name NAME` | Compare current and proposed files. Inspect `source`, `target`, `changes`, `applicable`, `blocked_reason`, `conflicts`, `dependency_issues` and `space`. |
| `switch --stand STAND --profiles DIR --name NAME --expect-preview TOKEN` | Switch the stand using the preview’s `token`. Omitting the optional flag skips comparison with the reviewed plan. Switching sets may roll back the previous one. |
| `status --stand STAND --profiles DIR` | Verify the selected profile and observed `active_packages`. After an interruption it may synchronize selection and settings to verified client state. |
| `remove --stand STAND --profiles DIR --id ID --version VERSION` | Withdraw the release and related profiles requesting only this ID. If another configuration requires it, removal is rejected. Withdrawing the active profile rolls it back to the empty one. |

`status` expects an existing selection. Keep an independent catalog backup before `remove`. This operation changes `profiles.json` and differs from `library remove`.

## Read the SvsFix frame limit

One key is supported, `FramePacing.LimitFps` from `BepInEx/config/local.svsfix.cfg`.

- `config-get --stand STAND --profiles DIR --key FramePacing.LimitFps` returns the current value. Append `--all` for the base value and profile settings.
- `config-set --stand STAND --profiles DIR --name NAME --key FramePacing.LimitFps --value INTEGER` takes an integer from 0 to 1000. Record the previous value so you can restore it the same way. An inactive profile’s value takes effect when selected.

## Check file ownership

`owners --stand STAND --svsfix-receipt FILE --translation-state FILE` compares stand files with the SvsFix installation receipt and translation state. Check `counts` and `files` for each group. SvsFix distinguishes `matched` from a `pending` replacement. Translation files can be `original` or `patched`. In both groups, `missing` and `modified` call for checking the path and file source. Overlapping ownership claims stop the audit.
