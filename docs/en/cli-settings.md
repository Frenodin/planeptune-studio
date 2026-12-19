# Trust, settings and conflict choices

A trust decision belongs to a profile and package, a setting applies to a particular release, and a winner applies to one group of overlapping contributions. Each operation has its own confirmation. Prepare the [PowerShell variables](commands.md) and check the same greeting archive you added to Lastation.

## Inspect an archive without running it

```powershell
$raw = & $mgr verify-mod $welcome
if ($LASTEXITCODE -eq 0) {
    $sha = ($raw | ConvertFrom-Json).sha256
    & $mgr library trust --library $lib --profile $profileName $sha show
}
```

In our example `policy.classes` included `data` and `lua`. The `files` list included `main.lua` and `script.json`, with a text `sample` for the first file. All Lua samples share a 64 KiB budget. Missing text alone says nothing about safety. Check whether you can share the code before sending the output to anyone.

Compare `sha256`, `signature`, the previous signer `policy.previous`, the previous archive `policy.previous_release`, the dependency list and `policy.state`.

| State | Meaning |
| --- | --- |
| `default` | No explicit allow or block decision. The initial signer or lack of a signature may already be recorded. |
| `allowed` | Permission matches this release. |
| `blocked` | The profile blocks this package. |
| `signer_changed` | The signer differs from the original, including a signature appearing or disappearing. |
| `release_changed` | A different archive release was previously allowed. |

The last three states prevent deployment. If the source changed, establish where the new version came from and check it with the author. The decision syntax is `library trust --library LIB --profile NAME SHA allow --expect TOKEN` or the same call with `block`. Use the `token` from a fresh `show` for the chosen archive. If `selected = false`, this profile has a different release selected. Read `show` again afterwards. Blocking prevents future deployment. An already modified client needs a [rollback](cli-stand.md).

## Author settings

The call `library mod-settings --library LIB --profile NAME SHA show` works for an enabled or disabled release with a `BepInEx/plugins/StudioSettings/ID.svssettings.json` file. All three tutorial archives returned `No settings schema` as expected. For a package with a schema inspect `fields`, `defaults`, `values` and `token`.

- Replace `show` with `set KEY=VALUE ... --expect TOKEN`. Pass every schema key exactly once, including unchanged values. Use `true` or `false` for `bool`, an integer from `min` through `max` for `int` and one code from `choices` for `choice`.
- Replacing `show` with `reset --expect TOKEN` restores the author’s defaults.
- After receiving `changed`, read `show` again. Overrides are stored in the profile for that hash and take effect at deployment. The original archive remains intact. Recheck settings after switching releases.

### Example using all three types

In the [Radio profile](profiles-data.md), `show` for `guide.radio` returned the defaults `captions = true`, `duration = 4` and `corner = left`. In `values`, captions remained enabled, duration became 8 and position changed to `right`. The arguments after the archive hash for this set are `set captions=true duration=8 corner=right --expect TOKEN`. Omitting `captions=true` leaves the set incomplete. On error, check the exact schema keys and duration range of 1 through 15.

## Choose a single contribution

1. Read `library status --library LIB --profile NAME`. Locate the relevant group in `fields`, `file_conflicts` or `looks`. Compare its `offers`. For a field, check `original` against each proposed `value`.
2. Choose with `library resolve-field --library LIB --profile NAME CONFLICT_TOKEN WINNER_SHA`. Supply the group’s own `token` and the desired contributor’s `sha` from its `offers`. Each call resolves a single overlap.
3. To undo a choice use `reset` in place of `WINNER_SHA`. If the group changed, refresh the status. Previous decisions cannot always carry over automatically.
4. Check `unresolved`, `merged_records` and `effective` in the new response and [verify the profile](cli-library.md). A record with multiple fields may combine contributions from several packages.
