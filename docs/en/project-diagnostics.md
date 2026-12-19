# Project diagnostics and game verification

If a record stops opening after an update or a build fails, first locate the source of the problem. **Mod project** → **Diagnostics** gives you the Studio journal and a check of the installed game files.

## Find the relevant operation

1. Note the active project, action and approximate time of failure. **Project review** displays the result of the current operation. Keep the text you need before switching projects.
2. Open **Diagnostics** and click **Refresh journal**. Newest events appear first. Times are UTC. Check the project identifier, action and message.
3. For a build failure, look for `export-project`. A test export uses `preflight`, a comparison uses `compare` and reference search uses `references`. Review lines marked `×`.
4. Click **Log folder**. The files `studio.jsonl` and `previous.jsonl` live under `Diagnostics` in the projects root. The panel shows up to 500 recent events. They may include other projects.

Each journal line is a separate JSON object with time, action, project, error state and details. When the current journal exceeds 2 MiB, the next write rotates it over the previous file. Long details are limited to 2,048 characters. For a recurring issue, also keep the message from the editor itself.

## Verify the game files

Click **Verify game files** and wait for the summary. A full pass reads indexed containers, `GameAssembly.dll` and `global-metadata.dat`. It takes longer than the automatic check of changed files. This action does not restore or replace game files.

| What appears | What to check |
| --- | --- |
| `Steam 11797782`, container count, SHA-256 checks and errors | Confirm the target build and result. The check count includes the executable module and metadata. |
| **localized** and `✓` lines | Studio reports recognised localisation variants separately. A translation with a different checksum may need a separate check. |
| `×` and a container path | Check the game path, read permissions, file version and deployed replacements. Missing optional DLC is handled separately. |
| Module or metadata error | Check the PC installation version. Restore a compatible file set before trying again. |

The verification state is stored in `Diagnostics/compatibility.json`. Back up your changes before repairing the game. If using a profile, first review [deployment and rollback](deployment.md). Then repeat verification and [test export](project-review.md).

## Choose the next step

- For a missing hero or look asset, open [Find resources…](project-relink.md).
- For two documents writing different values to one field, resolve the [build conflict](project-build.md).
- For an issue in just one saved state, compare [project versions](project-versions.md) and open a working copy.
- To describe a reproducible problem, click **Report a problem…**. Select the area and type, review the text and choose **Copy** or **Local ZIP…**. Inspect the archive contents before saving. See the [reporting guide](reports.md).

The editor journal and the prepared issue report serve different purposes. Raw logs and command-line reports may contain local paths. Review their contents before sharing.
