# Lua projects, package import and export

An editable script has two files, `main.lua` and `script.json`. Installation through the manager uses a `.svsmod` package. Saving the project, updating code on the stand and publishing a package use separate controls.

## Save a project

1. Enter the mod ID and version at the top. Press `Ctrl+S`. The [first exercise](script-start.md) uses `Scripts/studio.scout/main.lua` under the projects folder.
2. Check that the dot beside the path disappears. The log shows the full code path. When opening `main.lua` the editor reads a neighboring `script.json`. A standalone file with a different name starts with ID `local.script`.
3. Select a saved project from **In project** to continue. To make a copy, enter an unused ID and save. To update an existing directory, open its `main.lua` first.

An ID has up to 80 characters, begins with a lowercase Latin letter or digit and includes at least one dot. Valid characters are `a–z`, `0–9`, `_`, `-` and dots between nonempty segments. Avoid Windows device names and the reserved IDs `local.svs.extender` and `local.svs.studio.lua`. A version has three groups of 1–6 digits, such as `1.0.1`. Use UTF-8. Limits for code and metadata are 128 KiB and 16 KiB respectively.

### What script.json contains

```json
{
  "format": 1,
  "id": "studio.scout",
  "version": "1.0.0",
  "enabled": true,
  "order": 0,
  "events": ["enemy.spawn"]
}
```

The `enabled` flag controls script loading. `order` is a signed 32-bit integer. The game processes lower values first, then orders ties by ID. For [object bindings](script-graph.md#s2), include `target` in the `script.json` next to `main.lua`. Studio preserves this information and adds `enemy` when [converting a battle graph](script-graph.md#s3).

When saving, Studio searches for direct registrations such as `svs.on("enemy.spawn", handler)`. Use a literal event name. A function alias or event variable can leave the subscription out of `events`. A commented call can remain in the list. Check that the list is nonempty after editing subscriptions. A package with an unknown event is rejected.

## Work in an external editor

Open a saved file and enable **Watch file**. On the active tab Studio checks the modification time about every 850 ms while idle. Valid text loads without execution. If a syntax error is found, the window keeps the last working version.

If both copies changed, save your version under another ID and reopen the desired file. After external edits click **Save** to refresh `events`. Watching a file alone does not apply changes [on the stand](script-console.md).

## Export and reopen a package

1. Run local tests for the subscribed events. Click **Export**. The editor saves the project, checks metadata, syntax and event names, then builds and verifies the archive.
2. Look for `studio.scout-1.0.0.svsmod` under `Lua` in the export directory. The default is `Exports/Lua` under projects. If different content already exists at the same version, increase the version. An identical package can be reused.
3. For SvS `11797782`, export declares a dependency on `local.svs.studio.lua` version `>=1.5.0 <2.0.0`. The Lua module itself depends on `local.svs.extender` version `>=1.0.0 <2.0.0`. Enable the dependencies with the package.
4. To inspect an older or third-party package, click **Import…** on the Scripts tab. Verification opens a draft without execution. If the ID is taken, Studio chooses an unused name ending in `.copy1` or a higher number. Check [message addresses](script-state.md) and save.

Import accepts a verifiable Lua package up to 512 KiB with two script files under `BepInEx/plugins/StudioLua/Mods/<id>/` and matching IDs and versions. Earlier Lua requirements with lower bounds from 1.1.0 through 1.4.0 at minor version boundaries are also supported. Re-export applies the current dependency. [Package format checks](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/lua_package.py) run before the draft opens.

Before sharing a new version, review the [SDK package versions](script-sdk.md) and [sign your archive](script-signing.md) if needed. To install it through the manager follow [the first mod](first-mod.md).
