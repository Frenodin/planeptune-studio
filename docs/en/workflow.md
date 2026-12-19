# Where changes go

Trying on gear, changing a record, building a package and enabling it in a profile each leave a different result. If an edit seems to be missing, first identify the last step you completed.

## Follow one encounter from the editor to the game

Suppose you placed Lookout on map `#103002`. You can see the new position in the placement window, but the game still shows its original group. Check the sequence in order.

| Action | Where to look | Ready to proceed when |
| --- | --- | --- |
| Select the copy, place it and rotate | [Encounter placement](world-formation.md) | You clicked **Apply positions** and saw the new local coordinates |
| Save the project | A `.svsproject.json` document in the active project | Reopening preserves the map, encounter ID, coordinates and angle |
| Validate and build | Build or export output folder | The expected packages exist and no blocking errors remain |
| Import | [Library](library.md) | The ID and version of each package are visible |
| Enable and order | [Profile](profiles.md) | Dependencies are satisfied and you have reviewed conflicts |
| Apply | [Selected client](deployment.md) | The manager confirms deployment to the intended folder |
| Check behavior | [Battle test](world-battle.md) | You are running that same client and selected the right encounter |

Formats vary. Map documents use `.svsmap.json` and Lua source uses `.lua`. Some specialized tools export a separate `.bundle` or a set of files. Check the action label and the output path at the bottom of the window.

## What to keep

**Authors** need the whole project folder, source models, textures, records, scripts, linked files and backups. Copy these before moving your work. A mod list alone cannot reconstruct an editable scene.

**Players** need compatible packages, their load order and game requirements. Try the output in a second empty profile before sharing it. Leave out personal saves, logs and unrelated files.

## Undo the right change

- While editing, use undo or restore the original values in the active window. Check which field or document the control affects.
- For saved documents, use project history and versions. For enabled mods, restore a [profile snapshot](snapshots.md).
- If files have already been written into a client, [roll back deployment](deployment.md). Clearing a checkbox changes the profile plan. Check the files on the client separately.
- To restore game progress, use a [save backup](profiles-data.md). Rolling back mod files cannot reverse events already recorded in a save.
