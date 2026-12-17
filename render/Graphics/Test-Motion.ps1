#requires -Version 7.4
param([Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
$root=[IO.Directory]::CreateDirectory([IO.Path]::GetFullPath($Output,(Get-Location).Path)).FullName
$module="$PSScriptRoot/Release/local.svs.graphics-1.1.0.svsmod"
$manager=(Get-Item "$PSScriptRoot/../..").FullName
$py=Join-Path (Get-Item $PSHOME).Parent.Parent.FullName 'python/python.exe'
foreach($mode in 'rcas','native','easu'){
    $prefs=@{format='1';language='ru';GraphicsShadow='60';GraphicsMsaa='1';GraphicsAA='2';GraphicsFps='240';GraphicsScale='67';GraphicsFsr='1'}
    if($mode -eq 'native'){$prefs.GraphicsScale='100';$prefs.GraphicsFsr='0'}
    if($mode -eq 'rcas'){$prefs.GraphicsRcas='50'}
    $file=Join-Path $root "$mode-settings.json"
    $prefs|ConvertTo-Json|Set-Content -LiteralPath $file -Encoding utf8NoBOM
    & "$manager/Measure-Startup.ps1" -UseReleases -Cases pair -Repeat 1 -Label $mode -CameraPan -Output "$root/Bench" -GraphicsModule $module -GraphicsPreferences $file -FsrProof:($mode -eq 'rcas')
}
$envBefore=$env:PYTHONPATH
try {
    $env:PYTHONPATH=(Resolve-Path "$manager/../../../Мод SVS/build/unlimited-tools").Path
    & $py -B -X utf8 "$PSScriptRoot/compare.py" $root
    if($LASTEXITCODE){throw 'Motion comparison failed'}
} finally { $env:PYTHONPATH=$envBefore }
Write-Output "$root/comparison.html"
