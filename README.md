# Planeptune Studio

**0.1 Beta** · Windows x64 · English and Russian · [Русский](README.ru.md)

Planeptune Studio is an unofficial game editor and mod manager for *Neptunia: Sisters VS Sisters*. It targets the Steam PC release, build `11797782`.

Use the 3D viewport to place an enemy, edit an encounter and export a small `.svsmod` package. In the manager, switch profiles, review conflicting changes and roll back deployments. The editor also includes tools for skills and EXE attacks, quests, dialogue, materials and animation previews. Import support for other Neptunia titles is experimental and requires local copies of the source games.

This repository contains source code. GitHub's **Download ZIP** gives you the source tree. Players should use the Planeptune Studio 0.1 Beta installer on Nexus Mods. Back up your saves before testing a beta mod.

## For mod authors

- [Build a Lua mod that counts visits](lua/SDK/Tutorial.en.md)
- [Lua API reference](lua/SDK/Reference.en.md) and [debugging guide](lua/SDK/Debug.en.md)
- [Choose between visual rules, Python and Lua](gui/SDK/Routes.en.md)
- [Editor extensions](SDK/Extensions/README.md)

## Build on Windows

Install PowerShell 7.4+, .NET Framework 4.8 with the 64-bit C# compiler, Python 3.11+, Rust with Cargo and LLVM-MinGW x64. The tested Rust toolchain is 1.100.0 targeting `x86_64-pc-windows-gnu`. Put `rustc`, `cargo`, Python and the LLVM-MinGW `bin` directory on PATH. The first Cargo build needs access to the locked crates or a populated local cache.

From PowerShell at the repository root, run

```powershell
./Build.ps1
```

This tests and builds the Rust manager and Lua worker, compiles the WPF desktop application and builds the Direct3D renderer. Output goes to `build/Studio`. Use `-Release` for optimized Rust binaries. Pass `-PythonPath` and `-Cxx` to choose a specific Python executable and LLVM-MinGW clang++.

### Run a development build

The desktop app needs a Python runtime, Unity animation player, game integration plugins and SDK packages. The current build reuses these from a local **Nexus 0.1 Beta** installation. Building the desktop binaries alone does not produce a standalone distribution.

1. Install [SVS Fix 1.0.0](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.0) and Planeptune Studio 0.1 Beta. Close the game and editor.
2. Locate the installed version directory containing both `Planeptune Studio.exe` and `SHA256SUMS.txt`. Replace the example path below.
3. Build and launch the development copy.

```powershell
$runtime = 'D:\Apps\Planeptune Studio\v-85f9a70b1f5cf0b5'
./Build.ps1 -RuntimeFrom $runtime
& './build/Studio/Planeptune Studio.exe'
```

The staging script checks the beta manifest and hashes the runtime files it copies. It uses the repository's Python editor scripts and the new desktop binaries. It leaves the installed version and user profiles in place. Keep your work outside `build/`.

To compile the in-game C# plugins separately, see [runtime-sdk](runtime-sdk/README.md). These require a prepared local game client. The Unity helpers target Unity 2021.2.5f1. Publisher packaging, signing and some integration tests depend on separate development resources. No release signing keys are included.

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
| [src](src) | Rust package library, profiles, conflict resolution and recovery |
| [gui](gui) | WPF interface, localization and native 3D viewport |
| [editor](editor) | Python data tools, format readers, scene editing and game integration |
| [lua](lua) | Rust Lua worker, game bridge, examples and API documentation |
| [runtime-sdk](runtime-sdk) | C# plugin core and adapters |
| [render](render) | Graphics plugins and shader sources |
| [installer](installer) | Windows setup and launcher source |

## Reporting a beta issue

Open an [issue](https://github.com/Frenodin/planeptune-studio/issues) with your Studio version, game build, steps to reproduce, expected result and actual result. Remove personal paths and account details from logs. Please do not attach game files, personal saves or signing material.

## License and credits

Original Planeptune Studio code is available under the [MIT License](LICENSE). Third-party libraries and runtimes retain their own licenses. The compatibility tables describe game IDs, record fields and asset paths for the supported build. Game names, trademarks and assets belong to their respective owners.

This is an independent fan project by Frenodin. It is not affiliated with or endorsed by Idea Factory or Compile Heart. The repository excludes game binaries, character mods, extracted artwork and personal projects.
