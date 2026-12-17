#requires -Version 7.4
param([Parameter(Mandatory)][string]$Client,[Parameter(Mandatory)][string]$Packages,
      [Parameter(Mandatory)][string]$Output,[string]$CoreKit=(Join-Path $PSScriptRoot '../../1.0.0'))
$ErrorActionPreference='Stop'
$refs=foreach($file in 'BepInEx/interop/Assembly-CSharp.dll','BepInEx/interop/UnityEngine.IMGUIModule.dll','BepInEx/core/0Harmony.dll',
    'dotnet/System.Text.Json.dll','dotnet/System.Memory.dll','dotnet/System.Reflection.Emit.ILGeneration.dll',
    'dotnet/System.Reflection.Primitives.dll'){Join-Path $Client $file}
& "$CoreKit/Build.ps1" -Client $Client -PackageSource "$PSScriptRoot/Adapter" -Output $Output -Name SvsSkills -CoreDll "$Packages/SvsExtender/SvsExtender.dll" -AdditionalReference $refs
