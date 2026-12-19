# Planeptune Studio

**[Open the Wiki](https://frenodin.github.io/planeptune-studio/en/)** · [First mod](https://frenodin.github.io/planeptune-studio/en/first-mod.html) · [Supported games](https://frenodin.github.io/planeptune-studio/en/import-support.html) · [Practice files](https://frenodin.github.io/planeptune-studio/en/exercises.html) · [Русская Wiki](https://frenodin.github.io/planeptune-studio/ru/)

**[Download 0.1 Beta.1 for Windows x64 · ZIP](https://github.com/Frenodin/planeptune-studio/releases/download/v0.1-beta.1/Planeptune-Studio-0.1-Beta.1-Editor.zip)** · [Installation and release notes](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.1) · [Русский](README.ru.md)

**Required for a fresh installation** · [SVS Fix Setup 1.0.1 by Frenodin](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.1) includes BepInEx Unity IL2CPP. Skip this step if Setup already recognizes your working plug-in.

An unofficial game editor and mod manager for *Neptunia: Sisters VS Sisters* on Steam, build `11797782`. Available in English and Russian.

[![Moving a Dark Unicorn in the 3D map editor](docs/screenshots/02-Dark-Unicorn.png)](docs/screenshots/02-Dark-Unicorn.png)

| Weapon fitting | Dialogue storyboard | Mod profiles |
| :---: | :---: | :---: |
| [![Neptune trying on a sword in the animation viewer](docs/screenshots/01-Neptune.png)](docs/screenshots/01-Neptune.png) | [![A branching conversation about a suspicious save point](docs/screenshots/05-Pudding-Quest.png)](docs/screenshots/05-Pudding-Quest.png) | [![Load order and package contents for an example mod profile](docs/screenshots/18-Mod-Manager.png)](docs/screenshots/18-Mod-Manager.png) |

<details>
<summary>12 more screenshots · Maps, characters, quests, imports and Lua</summary>

| Virtua Forest | Enemy groups | Quest conditions |
| :---: | :---: | :---: |
| [![Bridges, doors and spawn markers in Virtua Forest](docs/screenshots/06-Virtua-Forest.png)](docs/screenshots/06-Virtua-Forest.png) | [![Placing enemy groups on a map](docs/screenshots/11-Enemy-Groups.png)](docs/screenshots/11-Enemy-Groups.png) | [![Quest 1230 with its prerequisite and completion scene](docs/screenshots/15-Quest-Conditions.png)](docs/screenshots/15-Quest-Conditions.png) |

| Hero catalog | Character wizard | EXE skills |
| :---: | :---: | :---: |
| [![Neptune’s base stats and starting equipment](docs/screenshots/10-Hero-Catalog.png)](docs/screenshots/10-Hero-Catalog.png) | [![Creating a playable character from a template](docs/screenshots/13-Hero-Wizard.png)](docs/screenshots/13-Hero-Wizard.png) | [![Neptune learning Rampage Shot at level 32](docs/screenshots/14-EXE.png)](docs/screenshots/14-EXE.png) |

| Weapons | HDD materials | Texture viewer |
| :---: | :---: | :---: |
| [![Beam Katana B and its stat modifiers](docs/screenshots/12-Weapons.png)](docs/screenshots/12-Weapons.png) | [![Adjusting the weapon material on an HDD model](docs/screenshots/09-Materials.png)](docs/screenshots/09-Materials.png) | [![Previewing a night skyline from a TID texture](docs/screenshots/16-Textures.png)](docs/screenshots/16-Textures.png) |

| Megadimension VII | Re;Birth2 | Lua debugger |
| :---: | :---: | :---: |
| [![Browsing Neptune’s forms in Megadimension Neptunia VII](docs/screenshots/03-Megadimension-VII.png)](docs/screenshots/03-Megadimension-VII.png) | [![Browsing Noire’s equipment from Re;Birth2](docs/screenshots/07-ReBirth2.png)](docs/screenshots/07-ReBirth2.png) | [![Testing a Lua script that counts map visits](docs/screenshots/17-Lua.png)](docs/screenshots/17-Lua.png) |

</details>

Click a screenshot to open it at full size. The example profile shows Rouge and Shinku. Neither character mod is included in the editor.

## Getting started

1. Close the game and Studio. Back up your saves, mods and projects.
2. Use **SVS-Fix-1.0.1-Setup-x64.exe** from [Frenodin's release](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.1). Select the folder containing `neptunia-sisters-vs-sisters.exe`. No separate BepInEx download is needed. The plug-in still reports 1.0.0.
3. Extract the Studio ZIP outside the game folder. Run `Planeptune Studio Setup 0.1 Beta.exe`. Select the same game and a separate Studio folder. For an update, choose the existing Studio folder. Click **Check again** if you just installed the Fix.

**Incomplete loader** · Run the new SVS Fix installer. If it identifies a conflicting file, back up your mods and use the original loader's installer to repair or remove it. Keep your BepInEx folder intact.

**Unknown file version** · Beta.1 recognizes the stock Steam files and the supported Russian translation. Allow time for the first catalog rebuild. If an unknown file remains, report its relative path, SHA-256 and Steam build.

Open a map, select an enemy and move it in the 3D viewport. Save the encounter and export your changes as a `.svsmod` package. In the manager, switch profiles, review conflicts and roll back deployments. Experimental imports from other Neptunia games require local copies of those titles.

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

This is an independent fan project by Frenodin. It is not affiliated with or endorsed by Idea Factory or Compile Heart. Screenshots show the software in use. The repository excludes game binaries, character mods and personal projects.
