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

SvS here means **Neptunia: Sisters VS Sisters**. Use [Frenodin's SVS Fix 1.0.3](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.3), file `SVS-Fix-1.0.3-Setup-x64.exe`. It includes BepInEx IL2CPP. Verify the author and full game title.

Close the game and back up your mods and configuration. Studio checks the loader and the floor module under the game directory.

```text
winhttp.dll
dotnet\coreclr.dll
BepInEx\core\BepInEx.Unity.IL2CPP.dll
BepInEx\core\BepInEx.Core.dll
BepInEx\core\Il2CppInterop.Runtime.dll
BepInEx\core\Il2CppInterop.HarmonySupport.dll
BepInEx\core\0Harmony.dll
BepInEx\core\BepInEx.Preloader.Core.dll
BepInEx\svs-native\svs_floor.dll
```

- Keep exactly one plugin at `BepInEx/plugins/SvsFix/SvsFix.dll` or `BepInEx/plugins/SvsFix.dll`. Keep backups outside `plugins`. Identify the source of any unrecognized file first.
- For an earlier version or loader mismatch, open [SVS Fix 1.0.3 Setup](install.md) and choose **Repair / update** for the same folder. This also applies to both builds of the previous release. Check for conflicts with other loaders before replacing files.
- In `doorstop_config.ini`, check that the loader is enabled, targets BepInEx Unity IL2CPP and uses `dotnet/coreclr.dll` and the `dotnet` directory. Use Fix Setup to repair the configuration and run the check again in Studio.
- The SHA-256 of `SvsFix.dll` is `750367f9da2cae488f28547f8d92181f00ec51e292f2f70d9737694c4c417bce`. If it matches and Studio expects an older version, update Studio in the folder containing `UserData`.

If the catalog works but stand preparation asks for `BepInEx/interop/Assembly-CSharp.dll`, let the correctly installed loader complete its first game launch. Then close the client and repeat [stand preparation](stand.md).

## Unknown file version for a game bundle

One example is `event_talk__platform_pc_assets_all.bundle`. Notice the double underscore between `talk` and `platform`. The filename alone cannot identify its version. Beta.1 accounts for known original Steam **11797782** files and supported versions of the Russian translation. Another translation, a mod replacing text or a new build can change the result.

1. Confirm **0.2 Beta.1** is running after the update. Select the correct [installation](settings.md) and allow the first reindex to finish.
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
