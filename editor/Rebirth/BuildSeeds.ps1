#requires -Version 7.4
param([Parameter(Mandatory)][string]$Output,[switch]$ParticleOnly)
$ErrorActionPreference='Stop'
if (!$env:UNITY_EDITOR) {throw 'Set UNITY_EDITOR to the path of Unity.exe (2021.2.5f1).'}
$editor=(Get-Item -LiteralPath $env:UNITY_EDITOR).DirectoryName
$shader=Join-Path $PSScriptRoot '../../render/Graphics/Shader'
$project=[IO.Path]::GetFullPath($Output)
if(Test-Path -LiteralPath $project){throw 'Use a new empty project path'}
foreach($sub in 'Assets/Editor','ProjectSettings','Packages','Output','Shader'){
    [void][IO.Directory]::CreateDirectory((Join-Path $project $sub))
}
[IO.File]::WriteAllText("$project/ProjectSettings/ProjectVersion.txt","m_EditorVersion: 2021.2.5f1")
if($ParticleOnly){
    [IO.File]::WriteAllText("$project/Packages/manifest.json",'{"dependencies":{"com.unity.modules.particlesystem":"1.0.0"}}')
    Copy-Item -LiteralPath "$PSScriptRoot/FxSeed.cs" -Destination "$project/Assets/Editor"
    Copy-Item -LiteralPath "$PSScriptRoot/StudioParticle.shader" -Destination "$project/Assets"
    $method="FxSeed.Build"
    $products=@("$project/Output/particle_template.bundle")
}else{
    [IO.File]::WriteAllText("$project/Packages/manifest.json",'{"dependencies":{"com.unity.modules.animation":"1.0.0","com.unity.modules.assetbundle":"1.0.0","com.unity.modules.imageconversion":"1.0.0","com.unity.modules.physics":"1.0.0"}}')
    foreach($file in "$PSScriptRoot/StudioSeed.cs","$shader/BuildEasu.cs"){
        Copy-Item -LiteralPath $file -Destination "$project/Assets/Editor"
    }
    foreach($file in "$PSScriptRoot/Rebirth.shader","$shader/StudioEasu.shader"){
        Copy-Item -LiteralPath $file -Destination "$project/Assets"
    }
    $ffx="$editor/Data/Resources/PackageManager/BuiltInPackages/com.unity.render-pipelines.core/Runtime/PostProcessing/Shaders/ffx"
    foreach($header in 'ffx_a.hlsl','ffx_fsr1.hlsl'){
        Copy-Item -LiteralPath "$ffx/$header" -Destination "$project/Assets"
    }
    $method="StudioSeed.Build"
    $products=@("$project/Output/studio_template.bundle","$project/Shader/studio-fsr.bundle")
}
$line='-batchmode -nographics -quit -buildTarget Win64 -projectPath "{0}" -logFile "{0}/build.log" -executeMethod {1}' -f $project,$method
$proc=Start-Process -FilePath "$editor/Unity.exe" -ArgumentList $line -WorkingDirectory $project -WindowStyle Hidden -Environment @{SVS_FSR_OUT="$project/Shader"} -Wait -PassThru
if($proc.ExitCode -or (!$ParticleOnly -and !(Select-String -Quiet -LiteralPath "$project/build.log" -Pattern 'STUDIO_SEEDS_READY'))){
    Get-Content -LiteralPath "$project/build.log" -Tail 16
    throw "Unity error $($proc.ExitCode)"
}
foreach($product in $products){if(!(Test-Path -LiteralPath $product -PathType Leaf)){throw "Missing $product"}}
Get-FileHash -LiteralPath $products |Select-Object Hash,Path
