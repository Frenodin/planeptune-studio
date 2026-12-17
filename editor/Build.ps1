#requires -Version 7.4
param(
    [Parameter(Mandatory)][string]$Client,
    [string]$Output = (Join-Path $PSScriptRoot '../gui/bin/Editor'),
    [string]$Packages,
    [string]$StandSaves
)
$ErrorActionPreference = 'Stop'
$client = (Get-Item -LiteralPath $Client).FullName
$sdk = Join-Path $PSScriptRoot '../runtime-sdk'
foreach ($file in 'BepInEx/core/BepInEx.Unity.IL2CPP.dll','BepInEx/interop/Assembly-CSharp.dll','dotnet/System.Runtime.dll') {
    if (!(Test-Path -LiteralPath (Join-Path $client $file) -PathType Leaf)) { throw "Missing local reference: $file" }
}
$outDir = [IO.Path]::GetFullPath($Output, (Get-Location).Path)
if ([IO.Path]::GetRelativePath($client,$outDir) -notmatch '^\.\.([\\/]|$)|^[a-zA-Z]:[\\/]|^\\\\') {
    throw 'Build outside the game or test client.'
}
[void][IO.Directory]::CreateDirectory($outDir)
if ($StandSaves) {
    # The redirector is an external, version-pinned component, see stand_setup.py.
    if ((Get-FileHash -LiteralPath $StandSaves -Algorithm SHA256).Hash -ne '7289802385AA957004885E135AEC0CE2AFF0090E5E5729135E7A7F5E33E760BD') {
        throw 'Use Editor/SvsStandSaves.dll from the official Planeptune Studio 0.1 Beta installation.'
    }
    $target = Join-Path $outDir 'SvsStandSaves.dll'
    if ((Get-Item -LiteralPath $StandSaves).FullName -ne $target) {
        Copy-Item -LiteralPath $StandSaves -Destination $target -Force
    }
} else {
    Write-Warning 'Save redirector omitted. Supply -StandSaves to prepare the test client.'
}
if (!$Packages) {
    $Packages = Join-Path $outDir 'Packages'
    & "$sdk/1.0.0/Build.ps1" -Client $client -Output $Packages
    & "$sdk/Heroes/1.2.0/Build.ps1" -Client $client -Packages $Packages -Output "$Packages/SvsHeroes"
} else {
    $Packages = (Get-Item -LiteralPath $Packages).FullName
    foreach ($dll in 'SvsExtender','SvsHeroes') {
        if (!(Test-Path -LiteralPath "$Packages/$dll/$dll.dll" -PathType Leaf)) { throw "Missing SDK assembly: $dll" }
    }
}
& "$sdk/Creatures/1.3.0/Build.ps1" -Client $client -Packages $packages -Output $outDir
$references = @("$outDir/SvsCreatures.dll","$client/BepInEx/core/0Harmony.dll","$client/BepInEx/interop/Assembly-CSharp.dll",
    "$client/BepInEx/interop/UnityEngine.PhysicsModule.dll","$client/dotnet/System.Text.Json.dll","$client/dotnet/System.Memory.dll")
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/Package" -Name SvsEditorEncounter -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $references
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/SkillAssignments" -Name StudioSkillAssignments -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $references
$mapRefs = $references + @("$client/dotnet/System.IO.FileSystem.dll")
$menuRefs=$mapRefs+@("$client/BepInEx/interop/UnityEngine.IMGUIModule.dll","$client/BepInEx/interop/Unity.InputSystem.dll","$client/BepInEx/interop/UnityEngine.TextRenderingModule.dll")
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/CombatForms" -Name StudioCombatForms -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $menuRefs -AdditionalSource "$PSScriptRoot/FormMenu.cs"
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/Fields" -Name StudioFields -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $mapRefs
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/Story" -Name StudioStory -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $mapRefs
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/Media" -Name StudioMedia -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $mapRefs
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/MapTransforms" -Name StudioMapTransforms -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $mapRefs
$heroRefs=$mapRefs+@("$client/BepInEx/interop/UnityEngine.IMGUIModule.dll","$client/BepInEx/interop/CriMw.CriWare.Runtime.dll","$client/BepInEx/interop/UnityEngine.ImageConversionModule.dll","$client/dotnet/System.Security.Cryptography.Algorithms.dll","$client/dotnet/System.Security.Cryptography.Primitives.dll","$client/BepInEx/interop/Unity.InputSystem.dll","$client/BepInEx/interop/UnityEngine.AudioModule.dll","$client/BepInEx/interop/UnityEngine.AssetBundleModule.dll","$client/BepInEx/interop/UnityEngine.AnimationModule.dll","$packages/SvsHeroes/SvsHeroes.dll")
$heroRefs+="$client/BepInEx/interop/UnityEngine.TextRenderingModule.dll"
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/Heroes" -Name StudioHeroes -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $heroRefs -AdditionalSource @("$sdk/Runtime/HeroAssets.cs","$PSScriptRoot/FormMenu.cs")
$worldRefs=$mapRefs+@("$client/dotnet/System.Security.Cryptography.Algorithms.dll","$client/dotnet/System.Security.Cryptography.Primitives.dll","$client/BepInEx/interop/Unity.Addressables.dll","$client/BepInEx/interop/Unity.ResourceManager.dll","$client/BepInEx/interop/UnityEngine.AnimationModule.dll","$client/BepInEx/interop/UnityEngine.IMGUIModule.dll","$client/BepInEx/interop/Unity.InputSystem.dll","$client/BepInEx/interop/UnityEngine.ImageConversionModule.dll")
$lookRefs=@("BepInEx/core/0Harmony.dll","BepInEx/interop/Assembly-CSharp.dll","BepInEx/interop/UnityEngine.PhysicsModule.dll","BepInEx/interop/UnityEngine.AnimationModule.dll","dotnet/System.Text.Json.dll","dotnet/System.Memory.dll")|ForEach-Object {Join-Path $client $_}
$lookRefs+=@("$client/BepInEx/interop/UnityEngine.AssetBundleModule.dll","$client/dotnet/System.Security.Cryptography.Algorithms.dll","$client/dotnet/System.Security.Cryptography.Primitives.dll")
$lookRefs+=@("$client/BepInEx/interop/Unity.Addressables.dll","$client/BepInEx/interop/Unity.ResourceManager.dll")
$lookRefs+=@("$client/dotnet/System.Runtime.InteropServices.dll")
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/Looks" -Name StudioLooks -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $lookRefs
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/World" -Name StudioWorld -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $worldRefs
$roomReferences = @('BepInEx/core/0Harmony.dll','BepInEx/interop/Assembly-CSharp.dll','BepInEx/interop/UnityEngine.PhysicsModule.dll',
    'BepInEx/interop/UnityEngine.IMGUIModule.dll','BepInEx/interop/UnityEngine.InputLegacyModule.dll','BepInEx/interop/Unity.InputSystem.dll',
    'BepInEx/interop/Unity.Addressables.dll','BepInEx/interop/Unity.ResourceManager.dll',
    'BepInEx/interop/Unity.RenderPipelines.Universal.Runtime.dll','BepInEx/interop/Unity.RenderPipelines.Core.Runtime.dll',
    'dotnet/System.Linq.dll','dotnet/System.Text.Json.dll','dotnet/System.Memory.dll') | ForEach-Object {Join-Path $client $_}
& "$sdk/1.0.0/Build.ps1" -Client $client -Output $outDir -PackageSource "$PSScriptRoot/RoomPackage" -Name SvsDeveloperRoom -CoreDll "$packages/SvsExtender/SvsExtender.dll" -AdditionalReference $roomReferences
& "$sdk/Build-RouteAudit.ps1" -Client $client -AuditOutput "$outDir/SvsRouteAudit.dll"
