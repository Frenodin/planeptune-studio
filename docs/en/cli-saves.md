# Dependencies, saves and a test slot

Before removing a mod, find out what depends on it and whether its heroes appear in the intended save. The `impact` command checks one package at a time. The `saves` commands work on separate slot copies and record the precise mod configuration.

## Check the impact of disabling a package

Use the [PowerShell variables](commands.md). This example requests a report without disabling anything or reading player saves.

```powershell
$raw = & $mgr verify-mod $core
if ($LASTEXITCODE -eq 0) {
    $coreSha = ($raw | ConvertFrom-Json).sha256
    & $mgr library impact --library $lib --profile $profileName disable $coreSha
}
& $mgr library saves --library $lib --profile $profileName list
```

For the extender in Lastation the manager returned `blocked = true`. The `dependents` array contains the direct Lua dependency and the chain `local.svs.extender` → `local.svs.studio.lua` → `local.welcome`. Checking `remove` on the greeting itself returned `blocked = false`. Active dependencies determine this flag. Save references require a separate assessment.

To check a specific slot, use `library impact --library LIB --profile NAME --slot FILE.sav disable SHA`. For removal from the profile replace `disable` with `remove`.

- Without a file, `slot_hash` is `null` and `recognized` is `false`. If a file was supplied and `recognized` is still false, the manager could not recognize its structure.
- The party parser supports two known 7 MiB PC slot layouts. Under `heroes` check `owner` and `hits`. The locations `leader`, `battle`, `support` and `roster` identify where a custom hero appears. Position numbers start at one.
- `unreadable` warns about unreadable hero descriptions. The `inventory`, `quests`, `world`, `lua` and `custom` sections remain in `unknown_sections`. An empty hit list does not guarantee compatibility.

If there are references or uncertainties, preserve the original profile and a copy of the slot. The reviewed action syntax is `library disable --library LIB --profile NAME --slot FILE.sav --expect TOKEN SHA` or the corresponding `library remove`. Use the report’s `token` for the same file, action and package. Repeat the check if the slot or profile changes. If `blocked = true`, deal with the dependent packages first.

## Back up a separate copy

All rows in this table start with `library saves --library LIB --profile NAME`.

| Action | Result |
| --- | --- |
| `list` | Returns `entries`, current `revision`, binding key `test_key` and confirmation `approval`. The clean Lastation example has an empty list and no binding. |
| `backup --slot FILE.sav` | Creates a verifiable backup of the slot and companion files. Record the `key`, `revision` and `files` count. `reused` is true when the same backup was reused. |
| `backup APPROVAL --slot FILE.sav --expect SLOT_SHA` | Additionally checks the profile and slot. Supply `approval` from `saves list` after `backup` and `slot_hash` from `impact` on that file after `--expect`. |
| `restore KEY --output NEW_DIR` | Verifies the backup and extracts it to a new directory outside the library. Its parent folder must exist. Game files remain untouched. |
| `pin KEY SNAPSHOT` | Saves the mod configuration from the backup as a named [snapshot](cli-exchange.md) for later comparison and restoration. |

Besides the `.sav` up to 64 MiB, the manager looks for adjacent files with appended `.svsworldstate` and `.svsquests.json` suffixes and state files under `PlaneptuneLua/SLOT_NAME.sav/*.json`. World and quest files have 16 and 8 MiB limits respectively. A single Lua state may be up to 32 KiB. If `entries` contains an error, investigate the integrity of the affected copy first.

## Bind a backup for testing

The following operations apply to the currently selected profile. First check `entries[].matches` against the intended configuration. If versions differ, compare snapshots or prepare a different slot.

1. `bind KEY --expect APPROVAL` binds a verified backup. Take `KEY` from an `entries` row and `APPROVAL` from a fresh `saves list`.
2. `test-seed --output NEW_DIR` prepares a separate folder outside the library. The manual slot and its companions use the name `SAVE001.sav`. System and autosave slots remain outside this operation. With no binding, the response contains `isolated = false`. On success compare `revision` and `saved_revision`.
3. `unbind --expect APPROVAL` removes the binding. Request `list` again and check `test_key`.

Preparing a test folder does not start the game. For client files see [stand checks](cli-stand.md).
