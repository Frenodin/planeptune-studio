# Settings, language and folders

Open **Settings** from the manager or the editor. Start with **General** if Studio cannot find the game, opens the previous library or suggests the wrong project folder.

## Find a setting and save it

1. With Settings open, press **Ctrl+F**, type `FFmpeg` and go to the matching row. Clear the query before the next search.
2. In **General**, choose an interface language and a light or dark theme. This changes Studio's labels. The game's language, dialogue text and filenames stay the same.
3. **Apply** checks the paths you entered and saves changes across tabs. After changing game, stand or profile folders, close and restart the manager. If the editor was launched from the manager, close both windows.
4. **Cancel** or **Back** discards unsaved form edits. **Reset** loads the current tab's defaults into the form. On **General**, this affects language, theme and all editable paths together. Review them before applying.

To reset one folder, use the curved arrow on that row. The check mark validates the path. An automatic path and a manually entered path may resolve to the same location. A path supplied on the command line is locked until you restart without that argument.

## SVS Fix 1.0.3 in the manager and editor

Open **Settings → General → SVS Fix 1.0.3 · F11 menu, camera and graphics…**. Check the path in the dialog. Studio edits `BepInEx/config/local.svsfix.cfg` in the selected game installation. Existing stands have separate copies. If the file is missing, [install the Fix](install.md), start the game once, wait for the main menu and exit.

1. To enlarge the text, select **English** and **125%**. Studio has its own language selector. The F11 menu supports eight sizes from 60 to 150%.
2. Enable **Smooth character movement** to unlock follow camera smoothing and physics step sampling. Compare motion along a familiar route during exploration.
3. To check hair movement, enable outfit and HDD part adjustments. Compare movement in the same outfit before and after the change.
4. Turn on floor reflections to enable the GPU projection switch. Compare the same reflective floor with the switch on and off.
5. Close the game and choose **Save to SVS Fix**. This saves independently of **Apply** in General settings. Next time you launch the game, press **F11** to check the scale.

For a disabled control, check its parent switch and Fix version. Studio edits only recognized entries. If another program changed the file, reopen the dialog. Saving changes leaves a `.bak` backup next to the configuration file. To revert, close the game and Studio, keep a separate copy of the current file and restore the backup as `local.svsfix.cfg`.

## Give an installation a name

Suppose you have two PC installations of SvS to compare. Call them **Main** and **Translation check**.

1. Under **Game folder**, choose **Browse…** and select the folder containing `neptunia-sisters-vs-sisters.exe` and the `neptunia-sisters-vs-sisters_Data` directory. Validate it.
2. Enter `Main` in **Installation name** and click **Add path**. Repeat with the second folder and a different name. The list stores references to folders without making extra copies of the game.
3. Select **Translation check** under **SvS installations**. Watch the folder field change. Apply and restart.
4. Reopen Settings and verify the name and folder. Check the [deployment target](deployment.md) separately before applying mods. The stand and the library have their own paths.

Names are limited to 60 characters. If the name or folder already exists, select its saved entry. **Forget path** removes the alias and leaves the installation on disk. Before you save any names, the list shows the current folder or a hint about where to choose one.

## What each field expects

Choose an existing directory. A single workspace root with a different subfolder for each purpose keeps projects easy to find.

| Field | What Studio looks for |
|---|---|
| Game folder | The Windows executable and, in builds requiring Fix, the [loader components](install.md). |
| Shared editor stand | A client for map, battle and project tests. [Prepare a stand](stand.md). |
| Profile stand | An existing test client for configuration profiles. It has its own field. |
| Profiles folder | A format 1 `profiles.json` with a `profiles` collection. Library packages have a separate index. |
| Projects folder | Editable documents, for example `Workspace/Projects`. Save the source here before exporting. |
| .svsmod library | An empty directory for a new library or an existing folder containing `library.json`. To relocate files, use the [library tool](storage.md). |
| Default export folder | The output folder for built packages. Keep it outside the game, stand and library. |
| FFmpeg and FFprobe folder | One local directory containing both `ffmpeg.exe` and `ffprobe.exe` for [media processing](story-movies.md). Leave it blank if you do not need these tools. |
| Import from other games | Each of the 22 sources has its own root and validation rules. Choose the [edition](import-start.md) and its directory. |

If changing the path opens an empty library, select the directory containing the previous `library.json` and restart. Changing a path alone does not move files. Preferences live in `manager-settings.json`. If Studio cannot read it, [back up the file](recovery.md) first.

## Related settings

- [Profile](graphics.md) sets the frame limit for an individual stand configuration.
- [Graphics and performance](graphics.md) controls rendering during tests.
- [Monitor](monitor.md) controls metrics and reports.
- [Shortcuts](keys.md) lets you assign key combinations and resolve conflicts.
