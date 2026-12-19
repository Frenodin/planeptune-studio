# Logs and issue reports

A useful report lets someone else reproduce the failure. Start with a short sequence of actions, the Studio version and your Steam build. Then choose the technical details that help explain this particular problem.

## Create a short report

1. Before restarting, open **Mod project → Diagnostics → Report a problem…**. If Studio recorded a failure, it suggests the area and type of the last issue in this session. Check them.
2. For an unknown bundle version, choose **Catalog → Invalid data**. When the file is actually absent, use **Missing file**. Distinguish a timeout, a frozen window and a crash.
3. Review **Full report** and click **Copy**. The `planeptune.issue.v1` format includes the Studio build ID, language, area and problem type. Add your steps, expected result and error text separately.

Areas cover the manager, profiles, catalog, import, 3D preview, projects, export, scripts and battle tests. For a display issue, attach a screenshot with personal paths removed.

## When to use a local ZIP

Click **Local ZIP…**. Select each file on the left and preview its contents on the right. Clear the active package versions option if you do not need it. `packages.json` will disappear from the list.

| File | Contents |
|---|---|
| `failure.json` | The selected area and problem, plus information on the last recorded failure if available. Schema `planeptune.diagnostics.v1`. |
| `build.json` | Build code, runtime, process bitness, language and hashes of available Studio components. |
| `events.jsonl` | Up to 64 recent stages and result codes from the current session. Each line has a sequence number. |
| `packages.json` | Optional active package versions and SHA-256 hashes in load order. Check the status inside if the list is unavailable. |
| `checksums.sha256` | Hashes of the included files for integrity checks. |

Click **Location…**, choose a new `.zip` filename and click **Save ZIP**. Existing archives are preserved. Including package information makes it possible to match particular versions by hash. Our test with the box cleared produced four files. Studio saves the report locally. You choose whether to send it.

## Where to find details

- [Project diagnostics](project-diagnostics.md) covers the operation log, UTC timestamps, game file checks and the logs folder.
- [Profile deployment](deployment.md) covers installation state, conflicting paths, archives and rollback decisions.
- [Performance](monitor.md) covers the relevant session CSV, game phase and target.
- For a [script failure](script-debug.md), include the event, line and a minimal reproducer. For [import](import-issues.md), give the edition, ID, relative path and asset type.

Raw logs, save files and projects may contain a username, Steam ID or local paths. Inspect attachments. The text and a reviewed diagnostic report are enough for most issues. Leave out game archives and signing keys.

## Example report

> **Catalog. Retry stops at the same bundle**
>
> Version 0.1 Beta.1, Windows x64, Steam 11797782, English UI. I open Game editor from the manager, wait for the catalog to build and click Retry. Both attempts show Unknown file version. I expected the record list. I copied the relative path and SHA-256 from the message. I have included my translation status and the result of rolling back the profile.

Substitute the actual details of your session. Check [existing issues](https://github.com/Frenodin/planeptune-studio/issues), then file one report per reproducible problem. If the behavior changed between versions, include the last version that worked.
