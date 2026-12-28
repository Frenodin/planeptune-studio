# Build and SDK

[Planeptune Studio](../../README.md) · [User guide](https://frenodin.github.io/planeptune-studio/en/) · [Русский](Building.ru.md)

For a regular installation, use the [Windows release](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.1) and the [setup guide](https://frenodin.github.io/planeptune-studio/en/install.html). The instructions below are for developers.

## For mod authors

- [Build a Lua mod that counts visits](../../lua/SDK/Tutorial.en.md)
- [Lua API reference](../../lua/SDK/Reference.en.md) and [debugging guide](../../lua/SDK/Debug.en.md)
- [Choose between visual rules, Python and Lua](../../gui/SDK/Routes.en.md)
- [Editor extensions](../../SDK/Extensions/README.md)

## Build on Windows

Install PowerShell 7.4+, .NET Framework 4.8 with the 64-bit C# compiler, Python 3.11+, Rust with Cargo and LLVM-MinGW x64. The tested Rust toolchain is 1.100.0 targeting `x86_64-pc-windows-gnu`. Put `rustc`, `cargo`, Python and the LLVM-MinGW `bin` directory on PATH. The first Cargo build needs access to the locked crates or a populated local cache.

From PowerShell at the repository root, run

```powershell
./Build.ps1
```

This tests and builds the Rust manager and Lua worker, compiles the WPF desktop application and builds the Direct3D renderer. Output goes to `build/Studio`. Use `-Release` for optimized Rust binaries. Pass `-PythonPath` and `-Cxx` to choose a specific Python executable and LLVM-MinGW clang++.

### Run a development build

The desktop app needs a Python runtime, Unity animation player, game integration plugins and SDK packages. The current build reuses these from a local [Planeptune Studio 0.1 Beta.1](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.1) installation. Building the desktop binaries alone does not produce a standalone distribution.

1. Keep the Beta.1 version directory for its original dependencies. After an upgrade it remains alongside `UserData`. A fresh Beta.1 installation needs the [previous SVS Fix](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.1). Use Studio **Beta.2** with [SVS Fix 1.0.2 (Revised)](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.2). Close the game and editor.
2. Locate the installed version directory containing both `Planeptune Studio.exe` and `SHA256SUMS.txt`. Replace the example path below.
3. Build and launch the development copy.

```powershell
$runtime = 'D:\Apps\Planeptune Studio\v-69598817d761fb15'
$client = Read-Host 'Prepared client directory'
./tools/Build-Heroes.ps1 -RuntimeFrom $runtime -Client $client
./Build.ps1 -RuntimeFrom $runtime
& './build/Studio/Planeptune Studio.exe'
```

The staging script checks the beta manifest and hashes the runtime files it copies. It uses the repository's Python editor scripts and the new desktop binaries. It leaves the installed version and user profiles in place. Keep your work outside `build/`.

To compile the in-game C# plugins separately, see [runtime-sdk](../../runtime-sdk/README.md). These require a prepared local game client. The Unity helpers target Unity 2021.2.5f1. Publisher packaging, signing and some integration tests depend on separate development resources. No release signing keys are included.

## Build the 0.1 Beta.2 installer

Open PowerShell at the root of a clean 0.1 Beta.2 source tree on Windows x64. Install .NET Framework 4.8 and put PowerShell, Python, Rust with Cargo and LLVM-MinGW on PATH. The verification build used PowerShell 7.7.0 with Roslyn 5.9.0.0, Python 3.12.16 with zlib 1.4, Rust 1.100.0 targeting `x86_64-pc-windows-gnu` and LLVM-MinGW 20261117. Keep the line endings specified by `.gitattributes`. Cargo needs the dependencies in both Cargo.lock files.

Use the original 0.1 Beta.1 version directory containing `SHA256SUMS.txt`, typically `v-69598817d761fb15`. To compile the adapter, use your own prepared build 11797782 client with `dotnet`, `BepInEx/core` and `BepInEx/interop`. The compiler reads assembly metadata. Keep the game closed.

```powershell
$runtime = Read-Host 'Studio 0.1 Beta.1 version directory'
$client = Read-Host 'Prepared client directory'
./tools/Build-Heroes.ps1 -RuntimeFrom $runtime -Client $client
python -I -S -B tools/test_package_installer.py
./Build.ps1 -Installer -RuntimeFrom $runtime
Get-FileHash -LiteralPath 'build/Installer/Planeptune-Studio-0.1-Beta.2-Editor.zip' -Algorithm SHA256
```

If you already have the verified `StudioHeroes.dll` 1.17.1, skip the client prompt and adapter build. Pass its path to `./Build.ps1` with `-HeroesDll`. Its required SHA-256 is `d3182f7681c7f967f0abaf5a6d620de1ebea3444c0a7737860125425eb700063`. This check also applies to ordinary `-RuntimeFrom` builds.

The `-Installer` switch enables release optimizations and uses the verified Beta.1 Lua worker paired with the original SDK package. Compare the ZIP hash with a second build in a clean tree using the same tools. Distribute only the final ZIP containing the unsigned installer, instructions and checksums. Keep working directories, reference assemblies and game files private.

To test outfit editing, set `SVS_TEST_RUNTIME` to the staged Studio directory and `SVS_LOOK_GAME` to the source game directory.

## Checks

```powershell
python -B -m unittest test_copy_workspace test_audit_release
python -B -m unittest discover -s gui -p test_package_runtime.py
python -B lua/check_examples.py build/Studio
```

These checks and the default build run without launching the game. Some other tests need local game installations, asset fixtures or an isolated test client.

## Source map

| Directory | Contents |
| --- | --- |
| [src](../../src) | Rust package library, profiles, conflict resolution and recovery |
| [gui](../../gui) | WPF interface, localization and native 3D viewport |
| [editor](../../editor) | Python data tools, format readers, scene editing and game integration |
| [lua](../../lua) | Rust Lua worker, game bridge, examples and API documentation |
| [runtime-sdk](../../runtime-sdk) | C# plugin core and adapters |
| [render](../../render) | Graphics plugins and shader sources |
| [installer](../../installer) | Windows setup and launcher source |

## Reporting a beta issue

Open an [issue](https://github.com/Frenodin/planeptune-studio/issues) with your Studio version, game build, steps to reproduce, expected result and actual result. Remove personal paths and account details from logs. Please do not attach game files, personal saves or signing material.

## License and credits

Original Planeptune Studio code is available under the [MIT License](../../LICENSE). Third-party libraries and runtimes retain their own licenses. The compatibility tables describe game IDs, record fields and asset paths for the supported build. Game names, trademarks and assets belong to their respective owners.

This is an independent fan project by Frenodin. It is not affiliated with or endorsed by Idea Factory or Compile Heart. Screenshots show the software in use. The repository excludes game binaries, character mods and personal projects.
