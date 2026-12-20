#requires -Version 7.4
param(
    [Parameter(Mandatory)][string]$RuntimeFrom,
    [Parameter(Mandatory)][string]$Client
)
# Compile only StudioHeroes. Client assemblies are used as metadata references.
$ErrorActionPreference='Stop'
$Repo=Split-Path $PSScriptRoot
$Runtime=(Get-Item -LiteralPath $RuntimeFrom).FullName
$Client=(Get-Item -LiteralPath $Client).FullName
$out=Join-Path $Repo 'build/Heroes'
$refs=Join-Path $out 'References'
$source=Join-Path $Repo 'editor/Heroes'
$build=Join-Path $Repo 'build'
if((Test-Path -LiteralPath $build) -and ((Get-Item -LiteralPath $build -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)){
    throw 'Use an unlinked build directory.'
}
foreach($dir in $Runtime,$Client){
    if([IO.Path]::GetRelativePath($dir,$out) -notmatch '^\.\.([\\/]|$)|^[a-zA-Z]:[\\/]|^\\\\'){
        throw 'Use a separate source tree outside the runtime and game directories.'
    }
}
if(Test-Path -LiteralPath $out){throw 'Use a clean build/Heroes directory.'}
if(Test-Path -LiteralPath "$source/Resources"){throw 'Unexpected Heroes resources.'}
$manifest=Join-Path $Runtime 'SHA256SUMS.txt'
if((Get-FileHash -LiteralPath $manifest).Hash -ne 'C238F0AD37555872598793B559F5713ABA77C5FDE91B5D68CFED2A950D814434'){
    throw 'Expected the original 0.1 Beta.1 runtime inventory.'
}
$sums=@{}
foreach($line in [IO.File]::ReadAllLines($manifest)){
    $sums.Add($line.Substring(66),$line.Substring(0,64))
}
function Get-VerifiedDependency([string]$relative){
    $file=Join-Path $Runtime $relative
    if((Get-FileHash -LiteralPath $file).Hash -ne $sums[$relative]){throw "Modified reference: $relative"}
    return $file
}
function Copy-ReferenceAssembly([string]$archive,[string]$name){
    $zip=[IO.Compression.ZipFile]::OpenRead((Get-VerifiedDependency "SDK/Runtime/$archive"))
    try {
        $target=Join-Path $refs "$name.dll"
        $entry=$zip.GetEntry("payload/BepInEx/plugins/$name/$name.dll")
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry,$target,$false)
        return $target
    } finally {$zip.Dispose()}
}
[void][IO.Directory]::CreateDirectory($refs)
$extender=Copy-ReferenceAssembly 'local.svs.extender-1.0.0.svsmod' 'SvsExtender'
$heroes=Copy-ReferenceAssembly 'local.svs.heroes-1.2.0.svsmod' 'SvsHeroes'
$libraries=@((Get-VerifiedDependency 'Editor/SvsCreatures.dll'))
$libraries+=@('BepInEx/core/0Harmony.dll','BepInEx/interop/Assembly-CSharp.dll','BepInEx/interop/UnityEngine.PhysicsModule.dll',
    'dotnet/System.Text.Json.dll','dotnet/System.Memory.dll','dotnet/System.IO.FileSystem.dll','BepInEx/interop/UnityEngine.IMGUIModule.dll',
    'BepInEx/interop/CriMw.CriWare.Runtime.dll','BepInEx/interop/UnityEngine.ImageConversionModule.dll','dotnet/System.Security.Cryptography.Algorithms.dll',
    'dotnet/System.Security.Cryptography.Primitives.dll','BepInEx/interop/Unity.InputSystem.dll','BepInEx/interop/UnityEngine.AudioModule.dll',
    'BepInEx/interop/UnityEngine.AssetBundleModule.dll','BepInEx/interop/UnityEngine.AnimationModule.dll')|ForEach-Object {Join-Path $Client $_}
$libraries+=@($heroes,"$Client/BepInEx/interop/UnityEngine.TextRenderingModule.dll")
$extra=@("$Repo/runtime-sdk/Runtime/HeroAssets.cs","$Repo/editor/FormMenu.cs")
$target=Join-Path $out 'StudioHeroes.dll'
& "$Repo/runtime-sdk/1.0.0/Build.ps1" -Client $Client -Output $out -PackageSource $source -Name StudioHeroes -CoreDll $extender -AdditionalReference $libraries -AdditionalSource $extra
if((Get-FileHash -LiteralPath $target).Hash -ne 'D3182F7681C7F967F0ABAF5A6D620DE1EBEA3444C0A7737860125425EB700063'){
    throw 'StudioHeroes.dll differs from the verified 1.17.1 build. Check the compiler, sources and local references.'
}
Write-Output $target
