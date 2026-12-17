#requires -Version 7.4
param([Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
$directory=[IO.Directory]::CreateDirectory($Output).FullName
$exe=Join-Path $directory 'StudioAnimation.exe'
$inputs=@($PSCommandPath,(Join-Path $PSScriptRoot 'MotionBuild.cs'),(Join-Path $PSScriptRoot 'MotionSampler.cs'))
$stamp=Join-Path $directory 'build.sha256'
$digest=((Get-FileHash -LiteralPath $inputs -Algorithm SHA256).Hash -join [Environment]::NewLine)
if ((Test-Path -LiteralPath $exe) -and (Test-Path -LiteralPath $stamp) -and [IO.File]::ReadAllText($stamp) -ceq $digest) {return}
if (!$env:UNITY_EDITOR) {throw 'Set UNITY_EDITOR to the path of Unity.exe (2021.2.5f1).'}
$unity=(Get-Item -LiteralPath $env:UNITY_EDITOR).FullName
$stage=[IO.Directory]::CreateTempSubdirectory('svs-motion-build-').FullName
try {
    foreach($part in 'Assets/Editor','ProjectSettings','Packages') {[void][IO.Directory]::CreateDirectory((Join-Path $stage $part))}
    Copy-Item -LiteralPath $inputs[1] -Destination (Join-Path $stage 'Assets/Editor')
    Copy-Item -LiteralPath $inputs[2] -Destination (Join-Path $stage 'Assets')
    [IO.File]::WriteAllText((Join-Path $stage 'ProjectSettings/ProjectVersion.txt'),"m_EditorVersion: 2021.2.5f1")
    [IO.File]::WriteAllText((Join-Path $stage 'Packages/manifest.json'),
        '{"dependencies":{"com.unity.modules.animation":"1.0.0","com.unity.modules.assetbundle":"1.0.0","com.unity.modules.physics":"1.0.0","com.unity.modules.jsonserialize":"1.0.0"}}')
    $log=Join-Path $stage 'build.log'
    $player=Join-Path $stage 'Player/StudioAnimation.exe'
    $start=[Diagnostics.ProcessStartInfo]::new($unity)
    $start.UseShellExecute=$false
    $start.CreateNoWindow=$true
    $start.WindowStyle=[Diagnostics.ProcessWindowStyle]::Hidden
    $start.Environment['SVS_MOTION_OUTPUT']=$player
    foreach($arg in '-batchmode','-nographics','-quit','-buildTarget','Win64','-projectPath',$stage,'-logFile',$log,'-executeMethod','MotionBuild.Build') {$start.ArgumentList.Add($arg)}
    $job=[Diagnostics.Process]::Start($start)
    try { $job.WaitForExit(); $code=$job.ExitCode } finally {$job.Dispose()}
    if ($code -ne 0 -or !(Test-Path -LiteralPath $player)) {
        if (Test-Path -LiteralPath $log) {Get-Content -LiteralPath $log -Tail 48 | Out-Host}
        throw "Unity не собрала модуль анимации. Код $code."
    }
    foreach ($file in Get-ChildItem -LiteralPath (Split-Path -LiteralPath $player)) {
        if ($file.Name -notlike '*DoNotShip*') {Copy-Item -LiteralPath $file.FullName -Destination $directory -Recurse -Force}
    }
    [IO.File]::WriteAllText($stamp,$digest)
} finally {
    $tempRoot=[IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')
    $target=[IO.Path]::GetFullPath($stage)
    if ((Split-Path -Parent $target) -eq $tempRoot -and (Split-Path -Leaf $target) -like 'svs-motion-build-*') {
        Remove-Item -LiteralPath $target -Recurse -Force
    }
}
