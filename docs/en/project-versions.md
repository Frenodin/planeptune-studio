# Named versions and recovery copies

A named version captures a project milestone. Try two prices for the Polaris rifle, compare them in the report and restore the earlier price to a separate project while retaining the later one.

## Capture two states

1. In [Northern Patrol](project-start.md), confirm that #603106 has a saved buy price of 880. Open **Mod project** → **Versions**.
2. If **Before trials** already exists, use it. Otherwise enter that name and click **Save version**. A version name must be unique within the project and contain 1–70 characters. Save some content first if the project is empty.
3. Return to the editor. Change the price to 920, save the record and capture **After trials**. Both lists now contain both versions. Check their UTC timestamps, file counts and asset counts.

Studio captures saved documents, templates and the assets referenced by supported documents. These can include models, portraits, voice, animations, hero effects, look parts and media replacements. Pending input and files under `.drafts` stay outside the version.

## Compare A with B

Choose **Before trials** for A and **After trials** for B. Click **Compare A → B**. If the button is disabled, make sure you selected two different versions.

Find `Δ Records.svsdata.json` in the report. For this example look for `/changes/item/603106/fields/buy` and the change `"880" → "920"`. A `+` marks a file added in B and `−` a file missing in B. Swap A and B to reverse the comparison.

Changed files show the first digits of their checksums. For JSON, the report lists up to 200 field differences per file. Lists are compared by index, so reordering them may produce many lines. Binary assets are compared by content. For a visual check of models and textures, use [3D viewer comparison](hero-viewer.md).

## Create a project from A

1. Select **Before trials** for A. This operation only needs A.
2. Enter `Patrol — original price` under **New project name**. Click **Create project from A**.
3. The original project stays active. Click **Open copy**, then **Back**.
4. In the copy, verify the price of 880 and the link from #95606 to #603106. The original project keeps the price of 920.

The new project gets its own ID and starts with an empty history. Character, item and other record IDs stay the same. Before enabling both variants together, check [ID collisions](project-ids.md) and build targets. Two versions of Vega may claim the same package.

## If a version cannot be saved or opened

- Click **Refresh** if the project changed during reading. Wait for other saves to finish.
- When damaged versions are reported, hover over the hint and record the file names. Select another verified version or restore the project from a full backup.
- For a missing asset, check [relinking](project-relink.md). Restoring a version also requires the assets retained with that version.
- When moving, copy the entire folder including `.history` and `.versions`. Internal objects may share hard links. Edit documents through Studio and replace source assets by importing them again.
