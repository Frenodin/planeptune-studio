# Build game plugins from source

Studio has separate build scripts for the SDK core, editor adapters and Lua worker. They reference local client assemblies and write output to a developer directory. Building does not install plugins or start the game.

## Check the environment

Use the [v0.1-beta.1](https://github.com/Frenodin/planeptune-studio/tree/v0.1-beta.1) source tag, Windows x64, PowerShell 7.4 or newer and a prepared PC SvS build `11797782` with BepInEx IL2CPP. You need `dotnet`, `BepInEx/core` and generated assemblies in `BepInEx/interop`. Studio source does not include client assemblies.

Open PowerShell at the source root. Replace `.\Lab\Client` with your prepared client directory. Choose a separate output directory outside both game and test client.

```powershell
$client = (Resolve-Path '.\Lab\Client').Path
$out = Join-Path (Get-Location).Path 'build/atlas'
$refs = @(
    'dotnet/System.Runtime.dll'
    'BepInEx/core/BepInEx.Unity.IL2CPP.dll'
    'BepInEx/interop/Assembly-CSharp.dll'
)
foreach ($file in $refs) {
    Get-Item -LiteralPath (Join-Path $client $file)
}
```

These are the three initial checks in `editor/Build.ps1`. A full build also needs other libraries from the same directories. If you see `Missing local reference` check the client root as well as the game executable.

## Build for the editor

```powershell
.\editor\Build.ps1 -Client $client -Output "$out/Editor"
Get-ChildItem -LiteralPath "$out/Editor" -Filter '*.dll'
```

Without `-Packages` the first outputs are `Packages/SvsExtender/SvsExtender.dll` with `supported-build.json` and `Packages/SvsHeroes/SvsHeroes.dll`. For later builds you can supply `-Packages` with a folder containing both subdirectories. The script checks for both DLLs.

| Files in the output directory | Purpose |
|---|---|
| `SvsCreatures.dll`, `SvsEditorEncounter.dll` | Enemies and encounters |
| `StudioSkillAssignments.dll`, `StudioCombatForms.dll` | Skill assignments and combat forms |
| `StudioHeroes.dll`, `StudioLooks.dll` | Playable heroes and appearance |
| `StudioFields.dll`, `StudioMapTransforms.dll`, `StudioWorld.dll` | Field edits, map transforms and world sections |
| `StudioStory.dll`, `StudioMedia.dll` | Story and media |
| `SvsDeveloperRoom.dll` | Developer room |
| `SvsRouteAudit.dll` | Test client observer |

The `Save redirector omitted` warning means a separate component for isolated saves was omitted. Other modules can compile without it.

## Include save redirection

Replace `.\Lab\Studio` with the installed version directory of Planeptune Studio 0.1 Beta. Its `Editor` directory must contain the official `SvsStandSaves.dll`.

```powershell
$runtime = (Resolve-Path '.\Lab\Studio').Path
.\editor\Build.ps1 -Client $client -Output "$out/Editor" `
    -Packages "$out/Editor/Packages" `
    -StandSaves "$runtime/Editor/SvsStandSaves.dll"
```

The script checks this file against the SHA-256 value also checked during stand preparation. On a mismatch make sure you have the correct version. The observer and save redirector belong on an isolated client. Keep them out of the main Steam directory.

## Build the Lua worker and adapter

The standalone [worker](script-worker.md) requires Rust with Cargo. The first command runs Cargo tests and builds a release using the dependencies locked in `Cargo.lock`. The second uses the resulting `svs-lua.exe` and local game libraries.

```powershell
.\lua\Build.ps1 -Output "$out/Lua"
.\lua\Build-Bridge.ps1 -Client $client -Output "$out/Lua"
```

The first command puts `svs-lua.exe` in `$out/Lua`. The second creates `SvsExtender` and `StudioLua`. Check for `StudioLua.dll` and a copy of `svs-lua.exe` under `StudioLua`. Compare the `api` reply against `lua/SDK/API.json` to check API compatibility.

Use `lua/Bundle.ps1` to build the kit. It requires `-Bin` containing the worker, `-PythonPath`, `-Client` and `-RuntimeFrom` with compatible `SDK/Runtime` files. The script checks examples and documentation, builds the adapter, creates a Lua package and copies kit files. Select a separate build directory first because existing files with matching names are replaced.

## Choose components for your project

For a small plugin the [SvsExtender core](script-plugin.md) is sufficient. For game data operations through existing components see the [separate adapters](script-adapters.md). The exact library lists are in [editor/Build.ps1](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/editor/Build.ps1) and [lua/Build-Bridge.ps1](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/Build-Bridge.ps1).
