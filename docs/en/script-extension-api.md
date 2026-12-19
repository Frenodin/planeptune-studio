# Write a C# extension for API 2

Build `HpMargin` to read a selected enemy's HP and calculate its margin over 1,650. Return the result to Studio, show it in a separate window or include it with a request to pin the record. Compilation requires neither game source nor a reference to Studio.exe.

## Request handler

[Download the HpMargin.cs source](../wiki/examples/HpMargin.cs) to compare it with your code.

Create a separate folder. Copy [StudioExtension.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/SDK/Extensions/StudioExtension.cs) from `SDK/Extensions` into it and save `HpMargin.cs` beside it as UTF-8.

```csharp
using System;
using System.Windows.Forms;
using Planeptune.Extensions;

public static class HpMargin
{
    [STAThread]
    public static int Main(string[] args)
    {
        if (args.Length != 1 || args[0] != "--studio-extension") return 2;
        return Api.Run(Handle);
    }

    static Reply Handle(Request request)
    {
        var row = request.selection;
        bool en = request.language == "en";
        int hp;
        if (row.kind != "enemy" || row.stats == null ||
            !row.stats.TryGetValue("hp", out hp))
            return Reply.Note(en ? "No enemy HP" : "Нет HP противника");
        string label = "#" + row.id + " " + row.name;
        string text = label + " | HP " + hp + " | " +
            (en ? "Margin " : "Разница ") + (hp - 1650);
        if (request.action == "pin") return Reply.Pin(text);
        if (request.action == "view")
            MessageBox.Show(text, en ? "HP margin" : "Запас HP");
        else if (request.action != "measure")
            throw new ArgumentException("action");
        return Reply.Note(text);
    }
}
```

The `Api.Run` helper checks the version, reads the request and owns standard output. Keep debug strings out of that stream. Use `Reply.Note` to show a message in Studio. Use `Reply.Pin` to ask Studio to pin the original selection. The handler checks the category and presence of `hp` before calculating.

## Build and manifest

Open PowerShell in the folder with both files on Windows with the .NET Framework 4 compiler and Windows Forms. These commands create or replace the build files `HpMargin.exe` and `HpMargin.svsext.json`.

```powershell
$fx = Join-Path $env:SystemRoot 'Microsoft.NET/Framework64/v4.0.30319'
$csc = Join-Path $fx 'csc.exe'
& $csc /nologo /target:exe /codepage:65001 /out:HpMargin.exe `
    "/reference:$fx/System.Web.Extensions.dll" `
    "/reference:$fx/System.Windows.Forms.dll" `
    .\StudioExtension.cs .\HpMargin.cs
if ($LASTEXITCODE) { throw 'Compilation failed' }

$hash = (Get-FileHash -LiteralPath .\HpMargin.exe -Algorithm SHA256).Hash
$manifest = [ordered]@{
    api = 2
    id = 'studio.hpmargin'
    ru = 'Запас HP'
    en = 'HP margin'
    entry = 'HpMargin.exe'
    sha256 = $hash.ToLowerInvariant()
    capabilities = @('selection.read', 'panel.show', 'record.pin')
    actions = @(
        @{id='measure'; kind='command'; ru='Рассчитать'; en='Measure'; categories=@('enemy')}
        @{id='view'; kind='panel'; ru='Показать'; en='View'; categories=@('enemy')}
        @{id='pin'; kind='command'; ru='Закрепить'; en='Pin'; categories=@('enemy')}
    )
}
$json = ConvertTo-Json -InputObject $manifest -Depth 6
$path = Join-Path (Get-Location).Path 'HpMargin.svsext.json'
[IO.File]::WriteAllText($path, $json, [Text.UTF8Encoding]::new($false))
```

Regenerate the manifest after every build. Install both files using the [extension instructions](script-extensions.md). Expect a margin of 30 for `#130`. All three actions should be disabled for heroes.

## Manifest contract

| Field | Constraints |
|---|---|
| `api` | Number `2` |
| `id` | Unique module ID starting with a lowercase ASCII letter. The rest may use lowercase ASCII letters, digits, `.`, `_` and `-`. Total length 1–63 |
| `ru`, `en` | Both labels required without control characters and up to 100 UTF-16 units. The same applies to actions |
| `entry` | Name of a neighboring `.exe` file. The stem is 1–64 characters and starts with an ASCII letter or digit. Later characters may also include `_` and `-` |
| `sha256` | 64 lowercase hexadecimal digits. Executable size from 1 byte to 32 MiB |
| `capabilities` | Up to 12 unique supported names. Three are currently available. `selection.read` is required, `panel.show` enables a window and `record.pin` enables pinning |
| `actions` | 1–12 entries. Each has an `id` unique within the module under the same syntax rules, two labels and a `kind` of `command` or `panel` |
| `categories` | Optional list within an action of 1–64 category codes following the key rules. Omit to accept any selected record |

The executable and its directory cannot be filesystem reparse points. The manifest must also fit the [common extension file limits](script-filters.md).

## Communication with Studio

Studio starts the program with `--studio-extension` in its own directory. Input is one UTF-8 JSON line. This reduced test record includes just one stat.

```json
{"api":2,"language":"en","action":"measure","selection":{"kind":"enemy","id":130,"level":9,"name":"Rabii","modelKey":null,"stats":{"hp":1680}}}
```

The `language` is `ru` or `en` and `action` is an operation ID. The `selection` fields hold category, ID, level, display name, model key and an integer stat dictionary. Some records lack model or stat data. The request contains neither the complete catalog nor game paths.

An example response to this request consists of two lines.

```text
STUDIO-READY-2
{"command":"message","message":"#130 Rabii | HP 1680 | Margin 30"}
```

To pin the selection change `command` to `pin`. The message must be nonblank, up to 1,000 UTF-16 units and free of control characters. Exit with code 0 after replying. Errors can include a short line on standard error.

## Timeouts

Studio allows up to 8 seconds to send a request, 10 seconds for acknowledgement and 10 seconds for a command response. A `panel` can take up to 30 minutes to reply. After sending a response the process must exit within 2.5 seconds. Line limits are 100 characters for acknowledgement, 8,192 for a reply and 1,024 for the error line. Interruptions and failures are handled in [EditorModules.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/gui/EditorModules.cs).
