# Browse assets

One record can lead to a data table and several game models. Open **Resources** from the sidebar to find a specific variant, copy an internal path or inspect a project file.

## Choose a source

| Source | What you see | How to search |
| --- | --- | --- |
| **SvS assets** | Catalog resource paths including available model variants | Open a folder or enter a name, ID, path fragment, bundle name or PathID |
| **All records** | One row per catalog record | Useful when multiple resources lead to the same record |
| **Project files** | Folders and files of the active project | Open a folder and search by name at that level. Available when the project directory exists |

The virtual `Assets` tree represents entries inside game bundles. You may never see a folder with this name beside the game EXE. The up arrow goes to the parent folder. The cross next to search clears the query.

## Why a rifle has three results

Select **SvS assets**, return to the root and enter `200602`. Select each row in turn. On the checked build Smart Rifle has the following resources.

| Path ending | What you found |
| --- | --- |
| `Database/Data/Object/DbItem.asset` | Item record with price and parameters |
| `Model/Attach/W1101/Prefab/W1101_002.prefab` | Normal model in `attach_w1101_assets_all.bundle` |
| `Model/Attach/W1201/Prefab/W1201_001.prefab` | HDD model in `attach_w1201_assets_all.bundle` |

The same item thumbnail may appear on the right for all three rows. Check the path below it. Choose **Copy path** on the second row, then **Open record → Open in 3D**. Select the corresponding variant in the viewer. To see the weapon in hand, try [fitting it on Uni](hero-fitting.md).

## Work with project files

Choose **Project files** and open the relevant directory. Studio tries to preview standard JPG, JPEG, PNG, BMP and GIF images. If the file is too large or cannot be decoded, click **Show in folder** and inspect the original. Files and folders marked as reparse points are skipped.

The scene also has a palette for dragging records onto a map. Which objects can be placed depends on their type. See [map instances](world-instances.md) for placement and checks. To look through archives from several titles, use [Search games](global-search.md).

## Navigate with the keyboard

Press **Enter** in search or the list to open a result. Double-clicking does the same. In the list, **Backspace** goes up one level and **Esc** closes the window. Right-click for available commands. **Go to record** pins the entry in a catalog tab.

**Project files** starts at the active project or, if none is selected, the projects folder in Settings. Local file search covers only the current folder. A virtual asset search also includes subfolders. Local image previews have a 64 MiB input limit. Thumbnails decode at 96 pixels wide and previews at up to 1,024 pixels. The original file stays unchanged.
