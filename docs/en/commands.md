# Mod manager command line

Planeptune Studio 0.1 Beta.1 ships with `svs-mod-manager.exe` version `0.10.0`. Use it to verify archives, inspect dependencies and read profile state. Start by checking the three packages from [your first mod](first-mod.md). These checks require no game or test client.

## Check the executable and paths

Open PowerShell in the active Studio version folder next to `svs-mod-manager.exe` and `SDK`. If the installer maintains multiple versions, choose the one you use. Run the commands in the same window.

```powershell
$mgr = (Resolve-Path -LiteralPath '.\svs-mod-manager.exe').ProviderPath
& $mgr --version
& $mgr --help
```

Use `-h` for the same help. The short help omits some internal editor commands. This reference covers the names and options shipped with this version. For building saved editor projects, see [build_project.py](project-cli.md).

## Verify the greeting mod

Copy the path to `local.welcome-1.0.0.svsmod` created by the wizard. Repeating the exercise may give you a different name. When prompted, enter the full path without enclosing quotes.

```powershell
$welcome = Read-Host 'Greeting .svsmod path'
$core = '.\SDK\Runtime\local.svs.extender-1.0.0.svsmod'
$lua = '.\SDK\Runtime\local.svs.studio.lua-1.5.0.svsmod'
& $mgr verify $core $lua $welcome
$LASTEXITCODE
```

The `verify PACKAGE...` command checks one or more archives. For each result, inspect `manifest.id`, `manifest.version`, `manifest.dependencies` and `archive_sha256`. Passing two versions of one ID in a single call produces `Duplicate package ID`. Use separate calls to compare them.

| Exercise package | Internal version | Files |
| --- | --- | --- |
| `local.svs.extender` | 1.0.1 | 2 |
| `local.svs.studio.lua` | 1.5.1 | 2 |
| `local.welcome` | 1.0.0 | 2 |

For both SDK archives, the internal version differs from the digits in the file name. Use the manifest for dependency checks. To inspect signature information for a single archive, run `verify-mod PACKAGE`.

```powershell
$report = & $mgr verify-mod $welcome
if ($LASTEXITCODE -eq 0) {
    $package = $report | ConvertFrom-Json
    $package.manifest.id
    $package.sha256
    $package.signature
}
```

Here the full archive hash is called `sha256`. The locally built example has `signature` set to `null`, meaning no signature. Verification checks the ZIP structure, manifest, paths, sizes and file contents. To assess compatibility with a specific profile, use [import preview](cli-import.md).

## Prepare library variables

Examples use the `Lastation` profile with the three packages above. Enter the folder containing `library.json` and substitute your own profile name. For existing data, confirm the path first. Some commands lock the library and can create internal files in an empty directory.

```powershell
$lib = Read-Host 'Library folder'
$profileName = 'Lastation'
if (-not (Test-Path -LiteralPath (Join-Path $lib 'library.json') -PathType Leaf)) {
    throw 'Check the library folder'
}
& $mgr library list --library $lib --profile $profileName
```

In the following pages, `LIB` stands for the library folder, `NAME` for the profile name and `SHA` for the full archive SHA-256 from the manager’s response. `TOKEN` represents an action-specific confirmation value. Supply the entire returned value. Tables show syntax and PowerShell blocks show commands that use the variables.

A typical successful call writes JSON to standard output and returns code `0`. An error returns code `1` with text on standard error. Check `$LASTEXITCODE` immediately after each call before parsing JSON. Help, version and binary output commands use other formats.

## Reference by task

- [Library status, profiles and order](cli-library.md)
- [Import, dependencies and the queue](cli-import.md)
- [Trust, settings and field conflicts](cli-settings.md)
- [File updates and delta packages](cli-updates.md)
- [Snapshots, mod lists and sharing](cli-exchange.md)
- [Player saves and removal impact](cli-saves.md)
- [Stand deployment, rollback and diagnosis](cli-stand.md)
- [Library cleanup and relocation](cli-storage.md)
- [Standalone plans and file-based profiles](cli-legacy.md)
- [Reading game archives](cli-archives.md)
- [Editor service commands](cli-services.md)

The meanings of `--profile`, `--profiles` and `--stand` vary by command family. Pay particular attention to `library apply` and standalone `apply`. They use different confirmation formats and store their histories separately.
