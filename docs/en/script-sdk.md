# Choosing an SDK

The task determines where code runs. In the editor you can filter the catalog and open custom windows. Python prepares battle rules before export. Lua and C# game plugins receive events in the game. Each approach has its own testing workflow.

## Start with the goal

| Goal | Tool | First check |
|---|---|---|
| Find enemies with a specific HP range | [API 1 catalog filter](script-filters.md) | Two matches out of four records |
| Calculate a value for a selected record | [API 2 commands and windows](script-extensions.md) | [HpMargin](script-extension-api.md) returns a margin of 30 for Rabii |
| Prepare reproducible battle rules | [Python Scenario API v1](world-rules.md) | Save `.svslogic.json` and compare simulator output |
| React to a spawn or a click | [Lua editor](script-start.md) | `F5` prints `Scout #110 / 288 HP` |
| Run a sequence of repeatable checks | [svs-lua.exe process](script-worker.md) | Supply one handler and different world snapshots |
| Receive field entry notifications in a plugin | [SvsExtender for C#](script-plugin.md) | Compile `RouteWatch.dll` and check `Resources` |
| Add a record over game tables | [runtime-sdk adapters](script-adapters.md) | Check prototypes and compile the required DLL |
| Prepare a signed release | [Signing scripts](script-signing.md) | Compare author fingerprint and file hash during package review |

## Installed SDK contents

The active Studio version directory contains `SDK` beside the executable. The shared packages button in the [manager](manager.md) opens its `Runtime` subfolder.

- `Lua` includes `API.json` with events and operations, `Guide.json` for built-in help, documents and examples. Use the [signatures](script-api.md) alongside the [event descriptions](script-events.md).
- `Scenarios` contains `planeptune.py`. The source tag keeps this file in `editor`. Python 3.9 or newer with its standard library is sufficient. To turn nodes into handlers use [Lua export](script-graph.md).
- `Extensions` includes the `StudioExtension.cs` contract and inspector build script. Installed catalog extensions use a separate folder shown in the **Catalog extensions** window.
- `Signing` provides PowerShell tools for authors. The `1.0.0/Core` directory contains build and resource check data. The C# sources and [game plugin build scripts](script-runtime.md) are in the repository.
- `Runtime` contains shared module packages. Lua needs the core and Lua module. Hero dependencies may require the Heroes package. Check each mod manifest.

## Versions in 0.1 Beta

In the checked distribution the three filenames differ from the versions in `manifest.json`. [Dependencies](dependency.md) use the internal versions.

| File | Package ID | Manifest version |
|---|---|---|
| `local.svs.extender-1.0.0.svsmod` | `local.svs.extender` | `1.0.1` |
| `local.svs.heroes-1.2.0.svsmod` | `local.svs.heroes` | `1.2.1` |
| `local.svs.studio.lua-1.5.0.svsmod` | `local.svs.studio.lua` | `1.5.1` |

For example, the installed `1.5.1` meets the [Lua export](script-packages.md) requirement `>=1.5.0 <2.0.0`. Lua language version `5.4`, module API `1.5.0`, worker protocol `1` and the package version serve different checks. Editor extension API `2` is also independent of `sdk_api = 1` in a game mod manifest.

For installation and profile testing follow [the first mod](first-mod.md). For code review before installation open [package trust](trust.md).
