# Mod settings and player saves

A profile can store custom mod settings and a link to a separate save backup for testing. Use them together to reproduce a situation with a specific set of mods.

## Change settings for one profile

1. Select the profile in **Mods**. Find a package with settings such as the [guide.radio exercise](profile-schema.md). Select the release that belongs to the profile.
2. Open **Mod settings…**. The author defines labels, fields, defaults and valid ranges. The button is disabled for packages without a settings schema.
3. Check the duration. This example accepts 1–15 seconds. Change 20 to **8**, choose **right** and click **Save**. Reopen the form to confirm.
4. **Defaults** fills in the original values. Confirm with **Save** to reset the settings. Click **Cancel** to keep the previous values.

These changes take effect the next time you deploy the profile. Watch for reset warnings when updating. A [snapshot](snapshots.md) lets you recover the previous combination of versions and settings.

## Archive a slot

Close the game. If you want to work on a copy, duplicate the chosen slot and its companion files to a separate folder. The illustration uses a synthetic `Radio.sav` file. We tested archive and restore fidelity without loading it into the game.

1. In **Mods**, select the profile you used for the save. Click **Saves… → Browse…** and select the appropriate `.sav`.
2. Choose **Back up**. Check the date, filename, file count and identifier in the archive list. Repeating the operation with identical data and profile state may indicate that the backup already exists.
3. Check the files. For `Radio.sav`, the manager looks for `Radio.sav.svsworldstate` and `Radio.sav.svsquests.json` beside it as well as `PlaneptuneLua/Radio.sav/<id>.json` state files. They can be absent if the corresponding features were never used.
4. Choose **Use for tests**. Check that the selected backup is shown at the top. Each battle test receives a fresh copy. **Use default slot** clears the link and keeps the archive available.

A set holds at most 1,027 files. It contains a save slot up to 64 MiB, optional world state up to 16 MiB and quest data up to 8 MiB, plus Lua states of up to 32 KiB each. With both companion files there is space for 1,024 Lua files. Without either there is space for 1,026. Empty files and invalid metadata can interrupt the operation. Confirm that the game finished saving and that all files belong to the same generation.

## Restore to a separate location

Select the backup. Use **Location…** to select an existing parent folder. Studio proposes a new folder under it named `SvS-` followed by the first 12 characters of the backup key. Click **Restore** and inspect the resulting name and companion files. For older single-file backups Studio asks for a new `.sav` filename. In our test, the original SHA-256 matched both restored copies.

If you see **Profile differs**, click **Add profile to Snapshots**. [Compare snapshots](snapshots.md) and decide separately whether to restore the recorded set of mods. This leaves the installed files unchanged. Before playing, check the [stand](stand.md) and [deployment plan](deployment.md).

## When to check references

Before disabling a hero or another dependency, use [Save impact](project-saves.md). A successful archive check establishes copy integrity. Compatibility with another set of mods depends on the records in that save.
