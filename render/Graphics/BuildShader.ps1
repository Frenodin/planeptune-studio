#requires -Version 7.4
param([Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
if (!$env:UNITY_EDITOR) {throw 'Set UNITY_EDITOR to the path of Unity.exe (2021.2.5f1).'}
$editor=(Get-Item -LiteralPath $env:UNITY_EDITOR).DirectoryName
$dir=[IO.Directory]::CreateDirectory([IO.Path]::GetFullPath($Output,(Get-Location).Path)).FullName
$project="$dir/ShaderProject"
foreach($sub in 'Assets/Editor','ProjectSettings','Packages'){[void][IO.Directory]::CreateDirectory("$project/$sub")}
[void][IO.Directory]::CreateDirectory("$dir/Shader")
[IO.File]::WriteAllText("$project/ProjectSettings/ProjectVersion.txt","m_EditorVersion: 2021.2.5f1")
[IO.File]::WriteAllText("$project/Packages/manifest.json",'{"dependencies":{"com.unity.modules.assetbundle":"1.0.0"}}')
Copy-Item "$PSScriptRoot/Shader/BuildEasu.cs" "$project/Assets/Editor"
Copy-Item "$PSScriptRoot/Shader/StudioEasu.shader" "$project/Assets"
$ffx="$editor/Data/Resources/PackageManager/BuiltInPackages/com.unity.render-pipelines.core/Runtime/PostProcessing/Shaders/ffx"
foreach($header in 'ffx_a.hlsl','ffx_fsr1.hlsl'){
    Copy-Item "$ffx/$header" "$project/Assets"
    Get-Content "$ffx/$header" -First 41 | Set-Content "$dir/Shader/$header.txt"
}
$line='-batchmode -quit -buildTarget Win64 -projectPath "{0}" -logFile "{1}/Shader.log" -executeMethod BuildEasu.Build' -f $project,$dir
$proc=Start-Process -FilePath "$editor/Unity.exe" -ArgumentList $line -WorkingDirectory $project -WindowStyle Hidden -Environment @{SVS_FSR_OUT="$dir/Shader"} -Wait -PassThru
if($proc.ExitCode -or !(Select-String -Quiet -LiteralPath "$dir/Shader.log" -Pattern 'STUDIO_EASU_OK')){throw "Unity error $($proc.ExitCode). See $dir/Shader.log"}
Get-Item "$dir/Shader/studio-fsr.bundle"|Select-Object Name,Length
