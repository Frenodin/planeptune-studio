#requires -Version 7.4
param([Parameter(Mandatory)][string]$Client,[Parameter(Mandatory)][string]$Packages,
      [Parameter(Mandatory)][string]$Output,[string]$CoreKit=(Join-Path $PSScriptRoot '../../1.0.0'))
$ErrorActionPreference='Stop'
$refs=foreach($name in 'interop/Assembly-CSharp.dll','core/0Harmony.dll','interop/UnityEngine.ImageConversionModule.dll'){
    Join-Path "$Client/BepInEx" $name
}
$refs+=@('System.Text.Json','System.Memory','System.Reflection.Emit.ILGeneration','System.Reflection.Primitives') | ForEach-Object {Join-Path "$Client/dotnet" "$_.dll"}
& "$CoreKit/Build.ps1" -Client $Client -PackageSource "$PSScriptRoot/Adapter" -Output $Output -Name SvsHeroes -CoreDll "$Packages/SvsExtender/SvsExtender.dll" -AdditionalReference $refs
