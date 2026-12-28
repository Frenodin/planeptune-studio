# When Studio or the catalog will not open

First identify where the message appears. Setup checks the game folder and loader. The catalog checks versions of game files. Reinstalling one component rarely solves an error in the other.

> If the catalog opens but your mod doesn’t work, [check the project, build, profile and deployment](mod-help.md#s2).

## Match the symptom

| Message or symptom | First step |
|---|---|
| Missing `neptunia-sisters-vs-sisters.exe` | Browse local files for **Neptunia: Sisters VS Sisters** in Steam. In Studio, select the directory containing the EXE, one level above `neptunia-sisters-vs-sisters_Data`. |
| `The existing loader installation is incomplete` or `Incomplete loader` | Check the four loader files in the next section. |
| `SvsFix.dll is missing`, `Unrecognized SvS Fix` or `Two copies` | Check the plugin's origin and both supported locations. |
| `Unknown file version` with a `.bundle` path | Record the full relative path and SHA-256. Continue to the catalog section below. |
| `The system cannot find the file specified` | Note which action fails. If all records fail, check the Studio installation. For a single project, check its source references. |
| The catalog opens but a character is missing | Clear the category and query, then choose the record type. For another title use [import](import-browser.md). |
| Only one donor, texture or motion fails | [Check the source format and edition](import-issues.md). |

## Incomplete loader installation

SvS here means **Neptunia: Sisters VS Sisters**. Use [Frenodin's SVS Fix 1.0.2](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.2), file `SVS-Fix-1.0.2-Setup-x64.exe`. It includes BepInEx IL2CPP. Verify the author and full game title.

Close the game. Back up your mods and configuration. The following four paths under the game directory must each point to a nonempty file.

```text
winhttp.dll
doorstop_config.ini
dotnet/coreclr.dll
BepInEx/core/BepInEx.Unity.IL2CPP.dll
```

- If all four are missing, check the game root again and follow [installation](install.md).
- If only some are missing, run Frenodin's installer for that same root. If another loader conflicts, identify what installed it first and restore a matching set through that tool or your own backup. Avoid replacing individual DLLs from unrelated archives.
- If all four exist, check the plugin itself. Studio 0.2 Beta expects exactly one active copy at `BepInEx/plugins/SvsFix.dll` or `BepInEx/plugins/SvsFix/SvsFix.dll`. Keep backup copies outside `plugins`. If the origin is unknown, check the file against a trusted release first.
- **Earlier build of SVS Fix 1.0.2** or **Outdated SVS Fix**. Download the [revised installer](install.md) and choose **Repair / update**. Two builds share version 1.0.2. Studio accepts only Revised. The expected `SvsFix.dll` SHA-256 is `8d7e0956984020f5a26e1fd9fe8bc2d623465fb015e580575afc17ea737cecdd`.
- **Loader mismatch**. Studio checks the three DLLs above against the Revised package. Close the game and run the fix installer to repair the loader. Custom settings in a nonempty `doorstop_config.ini` are fine. Click **Check again** after repair.
- If Studio still reports an unknown DLL, check the Studio installer itself for **Revised**. Update Studio in the folder containing `UserData`.

If the catalog works but stand preparation asks for `BepInEx/interop/Assembly-CSharp.dll`, let the correctly installed loader complete its first game launch. Then close the client and repeat [stand preparation](stand.md).

## Unknown file version for a game bundle

One example is `event_talk__platform_pc_assets_all.bundle`. Notice the double underscore between `talk` and `platform`. The filename alone cannot identify its version. Beta.1 accounts for known original Steam **11797782** files and supported versions of the Russian translation. Another translation, a mod replacing text or a new build can change the result.

1. Confirm **0.2 Beta** is running after the update. Select the correct [installation](settings.md) and allow the first reindex to finish.
2. Record the bundle name and digest from the message. If the SHA-256 is missing, open PowerShell in the game root. The following commands only read the file.

```powershell
$dir = 'neptunia-sisters-vs-sisters_Data/StreamingAssets/aa/StandaloneWindows64'
$file = Join-Path $dir 'event_talk__platform_pc_assets_all.bundle'
(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
```

3. If you deployed a library profile, check its [history](deployment.md) first. Preserve local changes and translations separately. Steam file verification can replace modified game files.
4. After restoring a known version, reopen the catalog. If the error returns, include the build number, game-relative path and SHA-256 in an [issue report](reports.md). You do not need to upload the game bundle.

## A file is missing, access is denied or the list is empty

Open Studio from its shortcut or installation root. Use the installer’s **Verify files** action for the existing installation. In particular, check for `svs-mod-manager.exe` and `EditorRuntime/python.exe` in the active version. Keep the executable with the rest of the distribution. Use the original release archive to restore it.

Revisit **General → Folders**. Make sure the drive is connected and the project folder is writable. If only a relocated project fails, [relink a copy](project-relink.md) first. If Studio shows zero matches, clear the filters. For a recurring failure, record the message before clicking **Retry**.
