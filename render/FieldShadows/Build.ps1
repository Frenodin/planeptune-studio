#requires -Version 7.4
param([Parameter(Mandatory)][string]$Client,[string]$PythonPath="python.exe",[Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
$root=(Get-Item "$PSScriptRoot/../..").FullName
$client=(Get-Item -LiteralPath $Client).FullName
$deps=@('Assembly-CSharp','Unity.RenderPipelines.Universal.Runtime','Unity.RenderPipelines.Core.Runtime')|
    ForEach-Object {"$client/BepInEx/interop/$_.dll"}
$dir=[IO.Directory]::CreateDirectory([IO.Path]::GetFullPath($Output,(Get-Location).Path)).FullName
& "$root/runtime-sdk/1.0.0/Build.ps1" -Client $client -Output $dir
& "$root/runtime-sdk/1.0.0/Build.ps1" -Client $client -Output "$dir/build" -Name SvsFieldShadows -PackageSource $PSScriptRoot -CoreDll "$dir/SvsExtender/SvsExtender.dll" -AdditionalReference $deps
& $PythonPath -B -X utf8 "$PSScriptRoot/pack.py" $dir
if($LASTEXITCODE){throw 'Package build failed'}

