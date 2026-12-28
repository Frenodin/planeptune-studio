# Install and update Studio

The packaged release needs **64-bit Windows 10 or 11**, **.NET Framework 4.8**, the Steam edition of **Neptunia: Sisters VS Sisters** build `11797782` and Frenodin’s SVS Fix. You can get started without other games in the series, Python, Rust or a separate development kit.

> Already installed Studio? [Make your first mod without code](make-mod.md) or [add a downloaded file](install-mod.md).

## Download SVS Fix and Planeptune Studio

| File | Purpose |
| --- | --- |
| [SVS-Fix-1.0.2-Setup-x64.exe](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.2) | Prepares the game folder. Includes BepInEx Unity IL2CPP and the SVS Fix plugin |
| [Planeptune-Studio-0.1-Beta.2-Editor.zip](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.2) | Contains the Studio installer. Choose the editor ZIP under Assets on the release page |

**SvS** stands for *Sisters VS Sisters*. If you installed the first build of 1.0.2 or Beta.2, download both files again. The filenames are unchanged. Look for **Revised** in the fix release title and **0.1 Beta.2 · Revised** in the Studio installer header.

SVS Fix installer SHA-256 — `5b609a6df98af8856ea831280cde623e1997288a1b1b3b04089741ef2e5222ca`. The Studio release page lists separate checksums for its installer and ZIP.

## Use two separate folders

1. Close the game and Studio. [Back up](recovery.md) mods, projects and saves. Use Steam’s option to browse the game’s local files.
2. Select the folder containing `neptunia-sisters-vs-sisters.exe` in SVS Fix Setup. Choose **Install** for a new copy or **Repair / update** for an existing installation, including the first 1.0.2 build. If setup reports a conflicting file, [resolve it](errors.md) first.
3. Extract the editor ZIP to a separate directory. Run `Planeptune Studio Setup 0.1 Beta.2.exe`.
4. Select the same game folder as in step 2. For a first installation, choose a new or empty local folder you can write to, such as `D:\Tools\Planeptune Studio`. The full path must be at most 155 characters. A drive root is invalid. The game and Studio folders must be separate, with neither inside the other.
5. Check the version below the game path. If needed, click **Open Frenodin’s SVS Fix on GitHub**, install it separately, then click **Check again**. Use the sidebar to jump to either path or open the guide and the fix release. Narrow windows hide the sidebar.
6. Click **Install**, wait for verification and select **Open**. For later launches, use `Planeptune Studio.exe` in the installation root or its shortcut.

## What you should see

On first launch, confirm the game path in [First mod](first-mod.md). Choose **Check SvS Fix**. Complete or skip the greeting exercise to reach the [manager](manager.md). Select **Game editor**, wait for the list to populate and look up `#200602` under weapons.

Building the catalog for the first time may take a while. If you see `Unknown file version`, record the relative path. The [startup guide](errors.md) helps distinguish a modified game bundle from a loader problem.

## Update, verify or restore

Run Setup from the new archive. Choose the existing **Studio root** containing `Planeptune Studio.exe` and `active-version.txt`. Setup chooses the `v-…` subfolder itself.

Check the game folder before **Verify files**, **Update** and **Restore previous version**. Select the same SvS installation you intend to use. Setup checks the fix there and can save that game path to `UserData/manager-settings.json`, even during verification or rollback.

| Button | When to use it |
| --- | --- |
| **Update** | Another build is active in this folder |
| **Verify files** | The same build is installed. Setup checks Studio’s components |
| **Resume** | The last installation was interrupted |
| **Restore previous version** | Setup found an earlier version it can switch back to |

After an update, verify your language, library location and active project. Switching Studio versions and [rolling back a deployed profile](deployment.md) affect different files. Keep copies of your user data before doing either.

## Optional components

- For [audio and video](settings.md), point Studio to a folder containing `ffmpeg.exe` and `ffprobe.exe` if automatic detection fails.
- For [imports](import-start.md), supply your local files for the title you want to open. You can leave these paths empty when working only with SvS.
- For battle tests, prepare the [shared test client](stand.md) first. You can browse the catalog and build mods with the game closed.

## Data was found in a version folder

After an update, Studio may ask “Data found in a version folder. Use this folder?” It compares locations for projects, the library, exports and the shared test client. Check the path, directory contents, current project ID or library fingerprint in the dialog.

- **Yes** selects the detected version folder for that setting. If it contains the only working copy of a project, back it up before cleaning up the disk.
- **No** skips this candidate. Another folder may be offered for the same setting.
- **Cancel** exits without saving a selection. Compare the folders in Explorer and start again.

The choice changes paths. Files stay where they were. After opening Studio, check your [project location](settings.md) and [library contents](library.md). For settings read errors, see [recovery](recovery.md).
