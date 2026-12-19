# The manager window

This is where you open **Game editor**, **Mods**, **Settings** and **First steps**. Choose **Mods** to use an existing `.svsmod`. To create one, open the editor or the first mod wizard.

## What appears at launch

On a fresh installation without a profile test client, the manager shows **Mod scripting** and the detected SVS Fix version. Four controls are available here.

| Button | Result |
| --- | --- |
| **First mod** | Opens the [greeting wizard](first-mod.md) |
| **Lua examples** | Opens examples from the installed version |
| **Shared SDK packages** | Opens `SDK\Runtime`, which contains packages required by other mods |
| **Scripting guide** | Opens the local guide in a text editor |

Editing samples inside the active version can complicate updates. Copy the sources into a working project first. See the [Lua guide](script-start.md) to start with a clean file.

## Two kinds of profiles

Open **Mods → Import and profiles…** for the **.svsmod library**. This is where you create package profiles such as Lastation. The library stores their contents. Deployment from this window uses the **shared test client**.

Studio looks for the `.svs-test-stand` marker on the profile client. If present, the home screen shows **Active profile** and **Select profile**. Reading profile contents also requires the `profiles.json` definitions file. Creating a library profile does not automatically add it to this list.

> If Lastation appears in one view and is missing from the home screen, check where you created it. The **Mods** view is sufficient for your first mod. You can leave the second client unconfigured.

## Review a profile switch on the profile client

1. Click **Refresh**. Check the active profile name and package versions. If reading fails, check the [test client folders](stand.md).
2. Select a different profile in the list. Wait for the current-to-selected transition and list of affected files. **Apply** is unavailable while Studio calculates the plan.
3. If planning fails, check the required dependency, installed version and overlapping paths. Refresh the state after correcting the issue.
4. To inspect changes only, stop at the plan. To switch, close the client and click **Apply**. This starts the switch immediately. The separate **Review executable files** dialog appears only if executable code is being added or replaced. Recheck the new active profile name and package list.

**Refresh** reads the current state again. To update Studio itself, use [Setup](install.md).

## Help and diagnostics

Press **F1** for commands and [guided lessons](lessons.md). The [monitor](monitor.md) is at the bottom of the window. If startup reports an interrupted installation, begin with [integrity checks and recovery](recovery.md) before applying another profile.
