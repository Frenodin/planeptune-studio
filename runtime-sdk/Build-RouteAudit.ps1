#requires -Version 7.4
# Build the editor's test-client observer. The plugin checks the clone marker at runtime.
param([Parameter(Mandatory)][string]$Client,[Parameter(Mandatory)][string]$AuditOutput)
$ErrorActionPreference='Stop'
$Client=(Get-Item -LiteralPath $Client).FullName
$SourceDirectory=$PSScriptRoot
Add-Type -Path "$PSHOME/Microsoft.CodeAnalysis.dll","$PSHOME/Microsoft.CodeAnalysis.CSharp.dll"
$refs=[Collections.Generic.List[Microsoft.CodeAnalysis.MetadataReference]]::new()
foreach($rel in 'dotnet/System.Private.CoreLib.dll','dotnet/System.Runtime.dll','dotnet/mscorlib.dll','dotnet/netstandard.dll',
    'dotnet/System.Collections.dll','dotnet/System.IO.FileSystem.dll','dotnet/System.Reflection.Emit.ILGeneration.dll','dotnet/System.Reflection.Primitives.dll',
    'BepInEx/core/BepInEx.Core.dll','BepInEx/core/BepInEx.Unity.IL2CPP.dll',
    'BepInEx/core/Il2CppInterop.Runtime.dll','BepInEx/core/0Harmony.dll','BepInEx/interop/Assembly-CSharp.dll',
    'BepInEx/interop/Il2Cppmscorlib.dll','BepInEx/interop/Unity.ResourceManager.dll','BepInEx/interop/UnityEngine.AssetBundleModule.dll',
    'BepInEx/interop/Unity.InputSystem.dll','BepInEx/interop/UnityEngine.PhysicsModule.dll','BepInEx/interop/UnityEngine.CoreModule.dll') {
    $refs.Add([Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile((Join-Path $Client $rel)))
}
$options=[Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions]::new('DynamicallyLinkedLibrary').WithDeterministic($true).WithNullableContextOptions('Enable')
foreach($name in 'Unity.TextMeshPro','UnityEngine.UI','UnityEngine.UIModule','UnityEngine.ScreenCaptureModule','UnityEngine.AnimationModule') {
    $refs.Add([Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile((Join-Path $Client "BepInEx/interop/$name.dll")))
}
$sources=@('RouteAudit.cs','MovementTrace.cs','DialogueAudit.cs','QuestProgressAudit.cs','QuestBattleAudit.cs',
    'BattleActorAudit.cs','BattleAiAudit.cs','Creature72/CreatureAudit.cs','Creature72/RoomEntryAudit.cs',
    '../editor/SkillBattleAudit.cs','../editor/RebirthAudit.cs','../editor/CrowdAudit.cs')
$assemblyName='SvsRouteAudit'
$output=[IO.Path]::GetFullPath($AuditOutput,(Get-Location).Path)
[void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($output))
$trees=foreach ($file in $sources) {
    [Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText([IO.File]::ReadAllText((Join-Path $SourceDirectory $file)))
}
$compiler=[Microsoft.CodeAnalysis.CSharp.CSharpCompilation]::Create($assemblyName,[Microsoft.CodeAnalysis.SyntaxTree[]]$trees,$refs,$options)
$stream=[IO.MemoryStream]::new()
try {
    $result=$compiler.Emit($stream)
    if (!$result.Success) {throw ($result.Diagnostics -join [Environment]::NewLine)}
    [IO.File]::WriteAllBytes($output,$stream.ToArray())
} finally {$stream.Dispose()}
