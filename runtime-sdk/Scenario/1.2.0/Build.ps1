#requires -Version 7.4
param([Parameter(Mandatory)][string]$Client,[Parameter(Mandatory)][string]$Output,
      [string]$CoreKit=(Join-Path $PSScriptRoot '../../1.0.0'))
$ErrorActionPreference='Stop'
$out=[IO.Path]::GetFullPath($Output,(Get-Location).Path)
& "$CoreKit/Build.ps1" -Client $Client -Output $out
$refs=@('dotnet/System.Text.Json.dll','dotnet/System.Memory.dll','dotnet/System.IO.FileSystem.dll',
    'dotnet/System.Security.Cryptography.Algorithms.dll','dotnet/System.Security.Cryptography.Primitives.dll',
    'BepInEx/core/0Harmony.dll','BepInEx/interop/Assembly-CSharp.dll','BepInEx/interop/Unity.ResourceManager.dll',
    'BepInEx/interop/UnityEngine.AssetBundleModule.dll') | ForEach-Object {Join-Path $Client $_}
& "$CoreKit/Build.ps1" -Client $Client -PackageSource "$PSScriptRoot/Adapter" -Name SvsScenario -Output "$out/SvsScenario" -CoreDll "$out/SvsExtender/SvsExtender.dll" -AdditionalReference $refs
