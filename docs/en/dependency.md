# Dependencies, the graph and loaded plugins

Even a short Lua greeting needs a runtime to read it. Studio packages declare dependencies. Each one specifies an ID and a supported range of versions.

## Build a chain from one package

Complete the [first mod](first-mod.md) and keep both SDK packages and the greeting in the library. Create an empty `Radio` profile. Select the previously imported `local.welcome` 1.0.0 and click **Add to profile**.

Our test library had a single compatible set. After reviewing the code we had three packages. Read their order from top to bottom under **Mods → Graph**.

| Index | Package | Role |
| --- | --- | --- |
| 00 | `local.svs.extender` 1.0.1 | Provides extension support to Studio modules |
| 01 | `local.svs.studio.lua` 1.5.1 | Provides Lua support and depends on the extender |
| 02 | `local.welcome` 1.0.0 | Adds our field entry handler and requires Lua from 1.5.0 up to the next major version |

Blue arrows lead from requirements to their consumers. Red marks a conflict, green a saved decision. Before disabling the extender, check the impact on the two rows below it. Read the dependent package report before confirming.

## When Studio asks you to choose versions

The **Dependencies** dialog opens if the requested set requires a choice. Check the current and proposed order, version ranges, disabled packages being enabled and any replacements. Look for settings and conflict decisions that would be reset.

- For an existing library package, **Apply to profile** updates the selected profile.
- For external files, **Preview import** returns to the estimate. Finish the import in the library.
- If there is no compatible set, identify the missing ID and acceptable version. Add it to the library or select the missing archives together during import. The manager searches available packages.
- If the search is limited, try fewer simultaneous replacements. A single list of proposed plans may not cover every combination.

The archive name does not determine the version. In this example the file with `1.5.0` in its name declares `1.5.1` in its manifest. If membership changes, recalculate. [Verify the profile](profiles.md) before deploying.

## Compare the plan, disk and log

1. **Deployment plan** shows the proposed package order and destination paths. Expand a package to inspect its files.
2. **Plugins** in file view lists modules found in the selected folder. The manager matches ownership using path and hash. Files ending in `.disabled` have a separate status. Investigate files that cannot be matched to a package.
3. Switch the source to the load log. Events come from `BepInEx/LogOutput.log` in startup order. Owners are displayed for known modules with a matching version and verified DLL. Search by module name or owner ID.

This example has three archives. There is no separate DLL for `local.welcome`. The Lua module loads that handler. If the log is empty, check the target folder and file date. A newly created profile that has never been deployed has no runtime evidence yet. Continue with [mod diagnosis](diagnosis.md).
