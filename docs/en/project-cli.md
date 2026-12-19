# Build from the command line

Portable Studio includes `build_project.py`. It builds a saved named project, checks the outputs against the build manifest and verifies packages through the manager. Each run produces a separate folder and JSON report. The game stays closed.

## Prepare the paths

1. In **Mod project**, select the project, save the documents you need and click **Open folder**. Copy the path from Explorer. It must contain `Project.svsstudio.json`. An individual hero or encounter file cannot serve as this command’s project input.
2. Locate the PC game folder containing `GameAssembly.dll`. The executable module and metadata must match Steam build 11797782.
3. Choose an output folder outside both the game and project. Avoid the project’s own `Exports` folder for this script.
4. Open PowerShell in the extracted Studio root next to `Planeptune Studio.exe`. Check the help output.

```powershell
& '.\EditorRuntime\python.exe' -I -B '.\Tools\ModManager\editor\build_project.py' --help
```

Help should list `--project`, `--game`, `--output` and optional `--lang`. If the files are missing, check extraction and confirm that you are in the application folder.

## Build the project

The command below asks for three absolute paths. Paste each without surrounding quotes. For `--project`, supply either the project directory or `Project.svsstudio.json` itself.

```powershell
$project = Read-Host 'Project folder'
$game = Read-Host 'Game folder'
$output = Read-Host 'Output folder'
$builder = '.\Tools\ModManager\editor\build_project.py'
& '.\EditorRuntime\python.exe' -I -B $builder --project $project --game $game --output $output --lang en
$buildExit = $LASTEXITCODE
Write-Output $buildExit
```

Use `--lang ru` for a Russian report. Russian is the default. Leave documents unchanged during the build. If the project needs recovery from an interrupted operation, open it in Studio first and check [History](project-history.md).

## Read the result

The program’s final JSON includes `exit_code`, `report`, `output` and `errors`. On success, `output` points to `Run-…/Build`. The run folder contains `report.json`, while `Build` contains [project-output.json and the results](project-build.md).

| Code | What to check |
| --- | --- |
| `0` | Confirm `stage` is `complete` and check the `packages` count and `files` list. |
| `1` | Check documents and export or verification failures. In `errors`, look for `path` and `message`. A JSON error may include `line` and `column`. |
| `2` | Check arguments, path permissions, missing inputs and the ability to write the result. An early failure may leave no report on disk. |

Verification matches files, SHA-256 checksums and source document lists against the manifest, checks for unexpected files and runs `verify` on `.svsmod` packages. The report includes `checks`, `sources`, `manifest_sha256` and `elapsed_ms`. A normal build failure leaves a report in the run directory without a completed build. If there is no report path, read the console error.

Keep the report locally for diagnosis. It can contain full paths. Review the data before sharing. For commands that work with finished packages, see the [manager CLI reference](commands.md). The [script source](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/editor/build_project.py) documents the report format in detail.
