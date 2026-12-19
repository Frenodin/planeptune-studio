# Start a mod project with multiple resources

Build “Northern Patrol” in its own folder, with shared edit history and two documents. The first holds Vega, a scout. The second holds a new rifle for Uni and a shop listing. Use this example to see what goes into a build and how to return to an earlier version.

## Create the project

1. Click **Mod project** in the editor. Save any pending encounter edits first. The separate **Open project…** command, bound to `Ctrl+O` by default, opens encounter files.
2. Enter `Northern Patrol` under **New project name** and click **Create**. You need a unique name of 1–70 characters and a writable projects folder.
3. Check the window title. **Contents** has no documents yet. Click **Open folder**. Inside `Studio/<project ID>` you should see `Project.svsstudio.json`. Studio keeps the document list and history here.
4. Click **Back** and wait for the editor to reload the newly selected project. New documents will now be saved in its folder.

**Shared projects** opens the common directory that holds earlier standalone documents. To return to it, choose it under **Select project**, click **Open** and return to the editor. Changing the selection alone leaves the current project active. History, named versions, templates and asset relinking require a named project.

## Add a hero and an item

1. Open Uni #6 → **New hero**. Create [Vega](hero-wizard.md) with ID `46` if free. Keep the built-in models for this first check. Click **Save** and verify the path `Heroes/46.svshero.json`.
2. Open the [record editor](project-records.md), find Smart Rifle #200602 and [make a copy named Polaris](hero-gear.md). Use `603106` if available. Set the buy price to `880`, sell price to `390` and TEC to `5`. Save the record.
3. Switch to [shops](hero-shops.md). Copy listing #91034 to a free ID such as `95606`. Choose #603106 as the new item, **Immediately** for the condition and **Yes** under **For sale**. Save.
4. Return to **Mod project** → **Contents**. Look for `Heroes/46.svshero.json` and `Records.svsdata.json`. The rifle and shop listing share one document. If your installation assigned different IDs, use those numbers throughout.

Polaris retains Uni’s equipment binding. Creating Vega from Uni does not automatically give her this rifle. Check the new hero, item stats and shop reference to the item ID separately.

## Save a recovery point

Open [Versions](project-versions.md), enter `Before trials` and click **Save version**. In [Project review](project-review.md), click **Compare with game** and **Test export**. Resolve any errors, then click [Build project](project-build.md) and **Open build**. No game launch is needed for these steps.

Saving in an individual editor writes its document. A project build collects the saved documents. Packages are enabled separately in a [mod profile](profiles.md). If your goal is to prepare files, finish by checking the build.

## Where to continue

| Task | Where to go |
| --- | --- |
| Edit the hero | **New hero** → hero project list |
| Locate the changed item or listing | **Record editor** → **Modified** |
| Create a similar document | [Templates](project-templates.md) |
| Check occupied numbers and linked references | [Remap IDs](project-ids.md) |
| Undo a recent save | [History](project-history.md) |
| Recover assets after moving | [Search and relink](project-relink.md) |

If Vega is missing after a restart, check the active project, the folder in settings and the file under **Contents**. If Studio reports the project is unavailable, open another project or the shared section and inspect the original folder. Back up the entire folder before recovery. Renaming its ID directory manually breaks the link with the project description.
