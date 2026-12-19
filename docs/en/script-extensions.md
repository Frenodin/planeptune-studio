# Install and test a catalog extension

An API 2 program works with one selected record. It can calculate a result, show its own window or ask Studio to pin the record. To select a list of matching records use a [JSON filter](script-filters.md).

## Connect a module

1. In the game editor select a catalog record such as **Chiki Bug** `#121`. Open **Catalog extensions** and copy the path at the top.
2. Close the dialog with **Back**. Place two files from the same extension release there — the `*.svsext.json` file and the `.exe` it names. Subfolders are not scanned.
3. Open **Catalog extensions → Windows and commands**. Check the selected record at the top. Choose a module on the left. The right side displays the API version, requested capabilities, executable path and SHA-256.
4. Review the author and purpose. Run only trusted software. Checking **I trust this program** enables available buttons without launching a command. An extension runs with your Windows account permissions. Its declared capabilities describe its communication with Studio.
5. Click an action and wait for a reply or close its window. Window actions have an ellipsis after their labels. **Stop** interrupts execution. You cannot change the selection while the program runs.

The SHA-256 check compares the executable against the manifest. Consider the origin of **both** files when deciding whether to trust them. See [code trust](trust.md) for the broader process.

## Compare two records

The [HpMargin practice module](script-extension-api.md) provides three actions. Compare results with a threshold of 1,650 HP.

| Selection | **Measure** | **View…** | **Pin** |
|---|---|---|---|
| Chiki Bug `#121` | 1,920 HP, margin 270 | A window with the same data | Asks Studio to pin record `#121` |
| Rabii `#130` | 1,680 HP, margin 30 | A window with the same data | Asks to pin `#130` |
| Hero | Disabled | Disabled | Disabled |

To switch records, leave the extensions window, select the next record and reopen it. The `pin` action uses the current catalog selection. If selection changed or the editor is busy, pinning fails. Each action starts a separate process.

## Check the supplied developer kit

The `SDK/Extensions` folder contains the shared contract, inspector source and build script. Copy this folder into your workspace. On Windows with the .NET Framework 4 compiler and libraries, open PowerShell there.

```powershell
.\Build.ps1 -Output .\dist
.\dist\SelectionInspector.exe 2 selection.read,panel.show,record.pin
```

The script compiles the example, requests a description with `--manifest` and checks consistency. A successful build puts `SelectionInspector.exe` and `SelectionInspector.svsext.json` in `dist`. The second command checks compatibility with a capability list and prints `Compatible`. This diagnostic mode belongs to the bundled inspector.

The inspector offers **Statistics…** for heroes and enemies. **Pin record** accepts any selected record. Try it with `#130` without launching the game. For a new module use [your own ID and the API 2 contract](script-extension-api.md).

## Disabling and troubleshooting

- A `!` indicates a manifest or file issue. Check API version, adjacent program, checksum and duplicate module IDs. With a duplicate ID, both otherwise valid copies are excluded.
- If the description looks correct but an action is disabled, check you selected a supported record type and confirmed trust.
- **Disable** removes the actions. A pause symbol also appears after a crash, incorrect response or timeout. The reason is shown on the right. After correcting the cause click **Enable again**.
- State lives in the neighboring `ExtensionState` folder under `module-<id>.disabled`. A regular stop through the button clears this marker. You can retest a disabled module without removing it.
