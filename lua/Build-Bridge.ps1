#requires -Version 7.4
param([Parameter(Mandatory)][string]$Client,[Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
$kit=Join-Path $PSScriptRoot '../runtime-sdk/1.0.0'
& "$kit/Build.ps1" -Client $Client -Output $Output
$refs=@('System.Text.Json','System.Text.RegularExpressions','System.Memory','System.IO.FileSystem','System.Linq','System.Collections.NonGeneric','System.Diagnostics.Process','System.Threading','System.Threading.Tasks','System.ComponentModel.Primitives','System.ComponentModel','System.ObjectModel','System.Security.Cryptography.Algorithms','System.Security.Cryptography.Primitives','System.Text.Encoding.Extensions')|ForEach-Object {"$Client/dotnet/$_.dll"}
$refs+=@('Assembly-CSharp','UnityEngine.IMGUIModule','UnityEngine.AnimationModule','UnityEngine.AudioModule','UnityEngine.PhysicsModule','UnityEngine.TextRenderingModule')|ForEach-Object {"$Client/BepInEx/interop/$_.dll"}
$refs+="$Client/dotnet/System.IO.Pipes.dll"
$refs+="$Client/BepInEx/interop/Unity.InputSystem.dll"
$refs+="$Client/BepInEx/core/0Harmony.dll"
& "$kit/Build.ps1" -Client $Client -Output "$Output/StudioLua" -Name StudioLua -PackageSource "$PSScriptRoot/Bridge" -CoreDll "$Output/SvsExtender/SvsExtender.dll" -AdditionalReference $refs -AdditionalSource "$PSScriptRoot/Worker.cs","$PSScriptRoot/StandWire.cs"
Copy-Item -LiteralPath "$Output/svs-lua.exe" -Destination "$Output/StudioLua" -Force
Get-FileHash "$Output/StudioLua/StudioLua.dll","$Output/StudioLua/svs-lua.exe"|ForEach-Object {Write-Host $_.Hash (Split-Path $_.Path -Leaf)}
