# Runtime plugins

The editor uses separate C# assemblies to test encounters, world edits, skills,
story changes and character data. Compilation reads local references and writes
to a build directory. It does not launch the game or install the plugins.

## Requirements

- Windows x64 with PowerShell 7.4 or newer. The build uses the Roslyn libraries
  shipped with PowerShell.
- A local PC client for Steam build 11797782, prepared with BepInEx IL2CPP.
  The client root must contain `dotnet`, `BepInEx/core` and the generated
  `BepInEx/interop` assemblies, including `Assembly-CSharp.dll`. These files
  are not distributed in this repository.

From the repository root, set `$client` to that directory, then run

```powershell
./editor/Build.ps1 -Client $client -Output ./build/plugins
```

By default, the script builds the extender and hero adapter under
`build/plugins/Packages`. To compile against existing SDK binaries, use
`-Packages` with a directory containing `SvsExtender/SvsExtender.dll` and
`SvsHeroes/SvsHeroes.dll`. Choose an output directory outside your game.

## Test client

The isolated test client also needs the save redirector. If you have the
official 0.1 Beta installation, set `$runtime` to the version directory
containing `Planeptune Studio.exe` and run

```powershell
./editor/Build.ps1 -Client $client -Output ./build/plugins -StandSaves "$runtime/Editor/SvsStandSaves.dll"
```

The redirector is an external binary. The script checks its SHA-256 against
the same value as `editor/stand_setup.py`. Without it, you can still compile
the plugins, but the editor cannot prepare the isolated save environment.
Keep the observer and save redirector on a dedicated test client. Do not copy
them into the original Steam installation.

## Optional adapters

After building the default SDK packages, you can compile additional adapters
independently.

```powershell
foreach ($kit in 'Dialogues/1.0.0','Items/1.3.0','Quests/1.0.0','Skills/1.1.0') {
    & "./runtime-sdk/$kit/Build.ps1" -Client $client -Output ./build/adapters -Packages ./build/plugins/Packages
}
./runtime-sdk/Scenario/1.2.0/Build.ps1 -Client $client -Output ./build/adapters
```
