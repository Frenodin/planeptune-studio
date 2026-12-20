#requires -Version 7.4
param([Parameter(Mandatory)][string[]]$ArgumentsCsc,[Parameter(Mandatory)][string[]]$Sources)
# Keep framework references and resources from the Studio build definition.
$ErrorActionPreference='Stop'
Add-Type -Path "$PSHOME/Microsoft.CodeAnalysis.dll","$PSHOME/Microsoft.CodeAnalysis.CSharp.dll"
$framework=Join-Path $env:SystemRoot 'Microsoft.NET/Framework64/v4.0.30319'
$trees=[Collections.Generic.List[Microsoft.CodeAnalysis.SyntaxTree]]::new()
$refs=[Collections.Generic.List[Microsoft.CodeAnalysis.MetadataReference]]::new()
$resources=[Collections.Generic.List[Microsoft.CodeAnalysis.ResourceDescription]]::new()
$refs.Add([Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile("$framework/mscorlib.dll"))
$parse=[Microsoft.CodeAnalysis.CSharp.CSharpParseOptions]::Default.WithLanguageVersion('CSharp10')
$manifestPath=$null
$iconPath=$null
$output=$null
foreach($arg in $ArgumentsCsc){
    switch -Regex ($arg) {
        '^/(nologo|target:winexe|platform:x64|optimize\+|codepage:65001)$' {break}
        '^/out:(.+)$' {$output=$Matches[1];break}
        '^/reference:(.+)$' {$refs.Add([Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile($Matches[1]));break}
        '^/win32manifest:(.+)$' {$manifestPath=$Matches[1];break}
        '^/win32icon:(.+)$' {$iconPath=$Matches[1];break}
        '^/define:STUDIO_PREVIEW$' {$parse=$parse.WithPreprocessorSymbols([string[]]@('STUDIO_PREVIEW'));break}
        '^/resource:(.+),([^,]+)$' {
            $resourcePath=$Matches[1]
            $key=$Matches[2]
            $read={return [IO.File]::OpenRead($resourcePath)}.GetNewClosure()
            $resources.Add([Microsoft.CodeAnalysis.ResourceDescription]::new($key,[Func[IO.Stream]]$read,$true))
            break
        }
        default {throw "Review compiler option $arg"}
    }
}
if(!$iconPath -or !$output){throw 'Missing Windows icon or compiler output.'}
foreach($file in $Sources){
    $trees.Add([Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText([IO.File]::ReadAllText($file),$parse,[IO.Path]::GetFileName($file)))
}
$options=[Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions]::new('WindowsApplication').
    WithDeterministic($true).WithOptimizationLevel('Release').WithPlatform('X64').WithConcurrentBuild($false)
$assembly=[IO.Path]::GetFileNameWithoutExtension($output)
$compilation=[Microsoft.CodeAnalysis.CSharp.CSharpCompilation]::Create($assembly,$trees,$refs,$options)
$icon=[IO.File]::OpenRead($iconPath)
$manifest=$null
$win32=$null
$dest=$null
try{
    if($manifestPath){$manifest=[IO.File]::OpenRead($manifestPath)}
    $win32=$compilation.CreateDefaultWin32Resources($true,$false,$manifest,$icon)
    $dest=[IO.File]::Open($output,'CreateNew','Write','None')
    $result=$compilation.Emit($dest,$null,$null,$win32,$resources,$null,[Threading.CancellationToken]::None)
    if(!$result.Success){throw (($result.Diagnostics|Where-Object Severity -EQ 'Error') -join [Environment]::NewLine)}
}finally{
    foreach($stream in $dest,$win32,$manifest,$icon){if($stream){$stream.Dispose()}}
}
$global:LASTEXITCODE=0
