# Replacing one file and creating a .svsdelta update

To change the greeting in your own `local.welcome` release, start from the existing package and replace just `main.lua`. A separate `delta` command can package the differences between two complete releases. Try the first step without writing to the profile.

## Prepare new text

Open a copy of the wizard’s `Scripts/local.welcome/main.lua` in a separate folder. Keep the `field.enter` handler and change just the notification text. For example, starting from the Russian version, use `Lastation relay online!`. Save the copy as UTF-8. Keep the original `.svsmod` active in the profile and available on disk for the hash check.

In the window with the [PowerShell variables](commands.md), enter the full path to the edited copy at the `main.lua` prompt.

```powershell
$raw = & $mgr verify-mod $welcome
if ($LASTEXITCODE -eq 0) {
    $base = ($raw | ConvertFrom-Json).sha256
    $inside = 'BepInEx/plugins/StudioLua/Mods/local.welcome/main.lua'
    $replacement = Read-Host 'main.lua'
    & $mgr library preview-file --library $lib --profile $profileName $base 1.0.1 $inside $replacement
}
```

| Argument | Value |
| --- | --- |
| `ACTIVE_SHA256` | Hash of the entire active archive. You can also obtain it from `library list`. |
| `NEW_VERSION` | A higher three-part numeric version without leading zeros. We used 1.0.1 after 1.0.0. The version for this ID must be free across the whole library. |
| `PACKAGE_PATH` | Manifest path with forward slashes and no extra `payload/` prefix. The file must already be listed in the package. |
| `REPLACEMENT_FILE` | A regular file on disk with changed contents. |

On a copy of Lastation, switching from the Russian greeting to the English one resulted in a single new object and `payload_bytes = 84`. The number depends on the text, encoding and line endings. In the preview 1.0.1 became active and 1.0.0 stayed in the library. Using the original file returned `The replacement is identical to the original file`. Both calls left the original profile unchanged.

## Commit after review

1. Check `packages`, `space`, `unresolved` and `token`. The manager builds a new archive from the manifest and payload. The old signature does not carry over. Check [trust](cli-settings.md) for the new archive.
2. Take a [profile snapshot](cli-exchange.md). If the library changed, repeat the preview.
3. The commit syntax is `library update-file --library LIB --profile NAME --expect PREVIEW ACTIVE_SHA256 NEW_VERSION PACKAGE_PATH REPLACEMENT_FILE`. Use the `token` from the most recent `preview-file` with the same arguments as `PREVIEW`.
4. Run `library verify` for the profile. To return to the earlier release, restore the snapshot or use `library add` with its hash. To obtain a standalone archive, use [export](cli-exchange.md).

## Prepare the difference between two releases

Both versions must already be in the author’s library. The syntax is `library delta --library LIB --output NEW.svsdelta BASE_SHA TARGET_SHA`. Choose a new path outside the library. The ID, game build and SDK must match and the target must have a higher version number. The format supports up to 8192 files in the target archive and an archive size up to one byte below 4 GiB.

Inspect `update.changed_paths`, `removed_paths`, `changed_objects`, `patch_bytes` and `archive_bytes`. If most of the package has changed, distributing the full release may be simpler. The delta contains the target archive description and missing objects. Recipients need the exact base.

## Check the update as a recipient

1. Compare `base_sha256` with the active release. Even with the same version number, a different build of the archive produces `Wrong active base`.
2. Request `library preview --library LIB --profile NAME FILE.svsdelta`. Supply the update on its own. Check `update.target_sha256`, versions, changed paths and conflicts.
3. To commit use `library import --library LIB --profile NAME --expect PREVIEW FILE.svsdelta`. Use the confirmation from the previous response. If another archive already occupies that version, ask the author which release to use. Avoid replacing files manually inside the library.
