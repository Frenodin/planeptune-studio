#requires -Version 7.4
param([Parameter(Mandatory)][string]$Client,[Parameter(Mandatory)][string]$Packages,
      [Parameter(Mandatory)][string]$Output,[string]$CoreKit=(Join-Path $PSScriptRoot '../../1.0.0'))
$ErrorActionPreference='Stop'
$refs=@('Assembly-CSharp','Unity.InputSystem','UnityEngine.UI','UnityEngine.UIModule','UnityEngine.TextRenderingModule') |
    ForEach-Object {Join-Path "$Client/BepInEx/interop" "$_.dll"}
$refs+="$Client/BepInEx/core/0Harmony.dll"
$refs+=@('System.Text.Json','System.Memory','System.IO.FileSystem','System.Reflection.Emit.ILGeneration','System.Reflection.Primitives') | ForEach-Object {Join-Path "$Client/dotnet" "$_.dll"}
& "$CoreKit/Build.ps1" -Client $Client -PackageSource "$PSScriptRoot/Adapter" -Output $Output -Name SvsDialogues -CoreDll "$Packages/SvsExtender/SvsExtender.dll" -AdditionalReference $refs
