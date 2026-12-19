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

1. Install [SVS Fix Setup 1.0.1](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.1) and Planeptune Studio 0.1 Beta.1. Close the game and editor.
2. Locate the installed version directory containing both `Planeptune Studio.exe` and `SHA256SUMS.txt`. Replace the example path below.
3. Build and launch the development copy.

```powershell
$runtime = 'D:\Apps\Planeptune Studio\v-85f9a70b1f5cf0b5'
./Build.ps1 -RuntimeFrom $runtime
& './build/Studio/Planeptune Studio.exe'
```

The staging script checks the beta manifest and hashes the runtime files it copies. It uses the repository's Python editor scripts and the new desktop binaries. It leaves the installed version and user profiles in place. Keep your work outside `build/`.

To compile the in-game C# plugins separately, see [runtime-sdk](../../runtime-sdk/README.md). These require a prepared local game client. The Unity helpers target Unity 2021.2.5f1. Publisher packaging, signing and some integration tests depend on separate development resources. No release signing keys are included.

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
