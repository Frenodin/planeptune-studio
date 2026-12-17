#requires -Version 7.4
[CmdletBinding(DefaultParameterSetName='Kit')]
param(
    [Parameter(Mandatory)][string]$Client,
    [Parameter(Mandatory)][string]$Output,
    [Parameter(Mandatory,ParameterSetName='Package')][string]$PackageSource,
    [Parameter(Mandatory,ParameterSetName='Package')][ValidatePattern('^[A-Za-z][A-Za-z0-9.]*$')][string]$Name,
    [Parameter(Mandatory,ParameterSetName='Package')][string]$CoreDll,
    [Parameter(ParameterSetName='Package')][string[]]$AdditionalReference = @(),
    [Parameter(ParameterSetName='Package')][string[]]$AdditionalSource = @()
)
$ErrorActionPreference = 'Stop'
Add-Type -Path "$PSHOME/Microsoft.CodeAnalysis.dll","$PSHOME/Microsoft.CodeAnalysis.CSharp.dll"
$clientDir = (Get-Item -LiteralPath $Client).FullName
$outDir = [IO.Path]::GetFullPath($Output, (Get-Location).Path)
$shared = @('dotnet/mscorlib.dll','dotnet/netstandard.dll','dotnet/System.Private.CoreLib.dll',
    'dotnet/System.Runtime.dll','dotnet/System.Collections.dll',
    'BepInEx/core/BepInEx.Core.dll','BepInEx/core/BepInEx.Unity.IL2CPP.dll',
    'BepInEx/core/SemanticVersioning.dll','BepInEx/core/Il2CppInterop.Runtime.dll',
    'BepInEx/interop/Il2Cppmscorlib.dll','BepInEx/interop/UnityEngine.CoreModule.dll')
$coreOnly = @('dotnet/System.Text.Json.dll','dotnet/System.Memory.dll','dotnet/System.IO.FileSystem.dll',
    'dotnet/System.Runtime.InteropServices.RuntimeInformation.dll',
    'dotnet/System.Security.Cryptography.Algorithms.dll','dotnet/System.Security.Cryptography.Primitives.dll',
    'BepInEx/interop/Assembly-CSharp.dll')
$options = [Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions]::new('DynamicallyLinkedLibrary').
    WithDeterministic($true).WithOptimizationLevel('Release').WithNullableContextOptions('Enable')
$parse = [Microsoft.CodeAnalysis.CSharp.CSharpParseOptions]::Default.WithLanguageVersion('CSharp10')

function Compile([string]$assembly, [string]$src, [string]$dest, [string[]]$extra) {
    $trees = [Collections.Generic.List[Microsoft.CodeAnalysis.SyntaxTree]]::new()
    foreach ($f in Get-ChildItem -LiteralPath $src -Filter '*.cs' -File | Sort-Object Name) {
        $trees.Add([Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText([IO.File]::ReadAllText($f.FullName),$parse,$f.Name))
    }
    foreach ($file in $AdditionalSource) {
        $f=Get-Item -LiteralPath $file
        $trees.Add([Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText([IO.File]::ReadAllText($f.FullName),$parse,$f.Name))
    }
    if (!$trees.Count) { throw "В каталоге нет исходников C#: $src" }
    $refs = [Collections.Generic.List[Microsoft.CodeAnalysis.MetadataReference]]::new()
    foreach ($path in @($shared | ForEach-Object {Join-Path $clientDir $_}) + $extra) {
        $refs.Add([Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile($path))
    }
    $comp = [Microsoft.CodeAnalysis.CSharp.CSharpCompilation]::Create($assembly,$trees,$refs,$options)
    $stream = [IO.MemoryStream]::new()
    try {
        $result = $comp.Emit($stream)
        if (!$result.Success) { throw ($result.Diagnostics -join [Environment]::NewLine) }
        [void][IO.Directory]::CreateDirectory($dest)
        [IO.File]::WriteAllBytes((Join-Path $dest "$assembly.dll"),$stream.ToArray())
    } finally { $stream.Dispose() }
    $resources = Join-Path $src 'Resources'
    if (Test-Path -LiteralPath $resources) {
        foreach ($file in Get-ChildItem -LiteralPath $resources -Recurse -File) {
            $target = Join-Path $dest 'Resources' ([IO.Path]::GetRelativePath($resources,$file.FullName))
            [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))
            [IO.File]::Copy($file.FullName,$target,$true)
        }
    }
}

if ($PSCmdlet.ParameterSetName -eq 'Package') {
    $libraries = @((Get-Item -LiteralPath $CoreDll).FullName) + @($AdditionalReference | ForEach-Object { (Get-Item -LiteralPath $_).FullName })
    Compile $Name (Get-Item -LiteralPath $PackageSource).FullName $outDir $libraries
} else {
    $core = Join-Path $outDir 'SvsExtender'
    Compile 'SvsExtender' "$PSScriptRoot/Core" $core @($coreOnly | ForEach-Object {Join-Path $clientDir $_})
    Copy-Item -LiteralPath "$PSScriptRoot/Core/supported-build.json" -Destination $core -Force
}
