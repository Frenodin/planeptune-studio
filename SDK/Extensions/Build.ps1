param([string]$Output = (Join-Path $PSScriptRoot 'dist'))
$ErrorActionPreference = 'Stop'
$framework = Join-Path $env:SystemRoot 'Microsoft.NET/Framework64/v4.0.30319'
$compiler = Join-Path $framework 'csc.exe'
$directory = (New-Item -ItemType Directory -Force -Path $Output).FullName
$program = Join-Path $directory 'SelectionInspector.exe'
$manifest = Join-Path $directory 'SelectionInspector.svsext.json'
$references = foreach ($lib in 'System.dll','System.Core.dll','System.Xaml.dll','System.Web.Extensions.dll',
    'WPF/WindowsBase.dll','WPF/PresentationCore.dll','WPF/PresentationFramework.dll') {
    "/reference:$(Join-Path $framework $lib)"
}
& $compiler /nologo /target:exe /codepage:65001 "/out:$program" @references (Join-Path $PSScriptRoot 'StudioExtension.cs') (Join-Path $PSScriptRoot 'SelectionInspector.cs')
if ($LASTEXITCODE) {throw 'Compilation failed'}
$previous = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $description = & $program --manifest
    if ($LASTEXITCODE) {throw 'Manifest failed'}
    $data = $description | ConvertFrom-Json
    if ($data.sha256 -ne (Get-FileHash -LiteralPath $program -Algorithm SHA256).Hash) {throw 'SHA-256 mismatch'}
    [IO.File]::WriteAllText($manifest, $description, [Text.UTF8Encoding]::new($false))
    & $program
    if ($LASTEXITCODE) {throw 'Compatibility check failed'}
} finally {
    [Console]::OutputEncoding = $previous
}
Write-Output $program
Write-Output $manifest
