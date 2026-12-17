#requires -Version 7.4
param([Parameter(Mandatory)][string]$Client,[string]$PythonPath="python.exe",[Parameter(Mandatory)][string]$Output,[switch]$RebuildShader)
$ErrorActionPreference='Stop'
$root=(Get-Item "$PSScriptRoot/../..").FullName
$client=(Get-Item -LiteralPath $Client).FullName
$deps=@('Assembly-CSharp','Unity.RenderPipelines.Universal.Runtime','Unity.RenderPipelines.Core.Runtime','UnityEngine.AssetBundleModule','UnityEngine.UIModule','UnityEngine.UI','UnityEngine.TextRenderingModule','Unity.InputSystem')|
    ForEach-Object {"$client/BepInEx/interop/$_.dll"}
$deps+=@('System.IO.FileSystem','System.Text.Json','System.Memory','System.Diagnostics.Process','System.Diagnostics.TraceSource','System.Runtime.InteropServices','System.Threading','System.Threading.Thread','System.ComponentModel.Primitives')|ForEach-Object {"$client/dotnet/$_.dll"}
$dir=[IO.Directory]::CreateDirectory([IO.Path]::GetFullPath($Output,(Get-Location).Path)).FullName
if($RebuildShader -or !(Test-Path "$dir/Shader/studio-fsr.bundle")){& "$PSScriptRoot/BuildShader.ps1" -Output $dir}
& "$root/runtime-sdk/1.0.0/Build.ps1" -Client $client -Output $dir
& "$root/runtime-sdk/1.0.0/Build.ps1" -Client $client -Output "$dir/build" -Name StudioGraphics -PackageSource "$PSScriptRoot/Plugin" -CoreDll "$dir/SvsExtender/SvsExtender.dll" -AdditionalReference $deps -AdditionalSource "$PSScriptRoot/../../fixtures/GraphicsCounters.cs"
& $PythonPath -B -X utf8 "$PSScriptRoot/pack.py" $dir
if($LASTEXITCODE){throw 'Package build failed'}
