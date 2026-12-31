# One shared client for tests

The shared editor stand is a separate copy of the SvS client with a starting save for repeatable runs. Allow roughly one game's worth of storage. You can browse the catalog, author projects and scripts and build packages before preparing a stand. Prepare one when you are ready for a client test.

**After upgrading to SVS Fix 1.0.3**, use a new empty directory if the existing stand has a different Fix version. Studio verifies the plugin and copies `BepInEx/svs-native/svs_floor.dll` with the loader. Keep your previous stand until you have tested its replacement. [Fix settings](settings.md) target the main game directory.

## Which folder to use

| Task | Path |
|---|---|
| Browse the catalog or read PC assets | **Game folder**. Start with [installation](install.md). |
| Test a map, hero, encounter or library profile on the stand | **Shared editor stand**. Select the client directory, for example `D:\StudioLab\Shared\client`. |
| Test a configuration from `profiles.json` | **Profile stand** and **Profiles folder**. These belong to a separate [configuration system](cli-legacy.md). |
| See which files would change | Choose the correct target and open the [deployment preview](deployment.md). Stop before confirmation. |

Use an empty folder. Keep the game and stand outside each other's directory trees. Reuse the prepared shared client for additional projects. Give projects, archives and the library their own folders.

## Prepare a client

1. Close the game. Check that [SVS Fix and BepInEx IL2CPP](errors.md) are installed and that `BepInEx/interop` contains `Assembly-CSharp.dll`. This file appears after the loader initializes in the game.
2. In **Settings → General**, set the source and **Shared editor stand**. Click **Prepare…**. Studio checks the files first. Allow the estimated size, at least 256 MiB of headroom and space for future logs and rollback.
3. For a new client, choose a manual save made during free exploration. One example would be `SAVELIST/SAVE004.sav` after leaving a shop. Choose the original file under the account directory. The `SYSTEMSAVE` folder next to `SAVELIST` must contain `SAVE000.sav`.
4. Review the slot, destination and size in GiB. Confirm, wait for the copy to finish, **Apply** settings and reopen the editor.
5. Click **Prepare…** on the same client again. The expected message is **Existing client verified**. There is no need to make another copy.

**Prepare…** is a separate write operation. Canceling the settings form after the copy completes leaves the client on disk.

## How the starting save works

In the 17-digit account folder, Studio expects a nonempty `SAVELIST/SAVE###.sav`. A copy of the selected slot becomes `SAVE001.sav` inside `.studio-fixture/Seed`. A test can then start at the same point each time. Studio always needs `SYSTEMSAVE/SAVE000.sav`. The local autosave `SAVELISTAUTO/SAVE000.sav` is optional and is copied if present. The original manual slot keeps its name.

`SvsStandSaves.dll` helps redirect saves on the stand. The file `.studio-fixture/Sources/stock-slot.json` includes local paths. Keep it out of public reports. The stand uses a defined list of game data, loader components and support files. Do not assume it copies every plugin in your game. Choose the exact [library profile](profiles.md) to test your code.

## If preparation stops

| Symptom | What to check |
|---|---|
| `Steam 11797782` | Check `GameAssembly.dll` and `global-metadata.dat` against the supported build. Defer the test if the game version changed. |
| `doorstop_config.ini` or a DLL name | Check that BepInEx IL2CPP is enabled and has completed its first initialization. |
| Directory is in use | Unrelated nonempty folders are rejected. After an interruption, try the same source and destination again. Studio recognizes an unfinished copy by `.studio-installing`. |
| “No test save” | Choose another empty folder and prepare it with a slot. An empty hand-made save will fail validation. |
| Stand is busy | Finish the character or battle session and check the [operation status](recovery.md). |

Studio checks `.svs-editor-client`, `.svs-audit-clone` and `.svs-test-stand` on a prepared client. Leave these files intact. Continue with an [encounter test](world-battle.md) or [project preflight](project-review.md).
