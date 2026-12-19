# Recover after an interruption

Before recovery, close the game. Keep the error message and event time. If Studio shows an active operation, wait for the result or use its pause control. Avoid running a second manager to repair the first one.

## Choose a recovery point

| What went missing | Where to look | What it restores |
|---|---|---|
| Last input in a window | Revert edits or [draft](project-history.md) | One record, scene, appearance or encounter in a supported window |
| A saved edit | Project history or [named version](project-versions.md) | Project documents. A version can be restored as a separate copy. |
| Profile composition | [Snapshot](snapshots.md) | Version choices, order, settings and conflict decisions |
| Earlier package | [Mod versions](updates.md) | Selected release in a profile if its data is still available |
| Deployed client files | [Deployment journal](deployment.md) | Files covered by a particular operation |
| Game progress | [Save archive](profiles-data.md) | The captured set of saves |
| Studio itself | [Setup → Restore previous version](install.md) | Earlier available application version |

For example, installing a different mod set changed both the client's files and the profile composition. Roll back the active deployment through its journal first. Then restore the intended profile snapshot, check dependencies again and preview the new plan.

## A mod installation stopped

1. Make sure the same library and client used for the operation are available. Reconnect any external drive. Preserve the history directory beside the client.
2. Start the manager and wait for its journal check. After an interruption it can remove unfinished preparation data or restore original files. On failure release locked files, resolve low space on the affected drive and retry the stand check.
3. Check who owns the operation. `applied` indicates an active installation. `interrupted` needs investigation. For `foreign` locate the original library. `idle` and `rolled_back` allow a new plan. See the [CLI reference](cli-stand.md) for precise values.
4. If the rollback review opens, compare three hashes for each file — before installation, after installation and now. First preserve separate copies of changes from other tools. Decide [one path at a time](deployment.md).
5. Check the final status. If it fails again, preserve history and [collect diagnostics](reports.md). Defer history cleanup and manual file replacement until the cause is understood.

## A project or version disappeared

Check **General → Projects folder** and the active project under **Mod project**. Shared projects and a named project can contain different `Records.svsdata.json` files. Before creating another record with the same ID, check **History**, **Versions** and `.drafts`. If only a model or portrait is missing, work on a copy and [relink its assets](project-relink.md).

To practice recovery, save a project version with Polaris priced at 880. Change it to 920 and save another version. Restore the first version to a separate project. Switching between projects should show 880 and 920 respectively. Use separate export folders to keep both results.

## Before moving to a new drive

- Record the actual configured paths. Back up user data and external source files. For separately located projects, include history, templates, drafts and assets.
- Preserve package versions and the profile state. Use [library relocation](storage.md) to move the library. To transfer a set to another machine, check the [exchange format](transfer.md). A mod list alone lacks package archives.
- Back up game saves separately. Where possible, finish active deployments before moving the client. Relocating the library leaves rollback history beside the client.
- After restarting, open a project with an external asset, check the profile contents and run [preflight](project-review.md). Keep the original copy until you confirm the result.
