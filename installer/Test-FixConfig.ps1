#requires -Version 7.4
# Exercise the exact configuration editor used by the manager and editor on a local fixture.
$ErrorActionPreference='Stop'
Add-Type -Path (Join-Path $PSScriptRoot '../gui/FixConfig.cs')
$root=[IO.Directory]::CreateTempSubdirectory('studio-fix-config-').FullName
try {
    $file=Join-Path $root 'BepInEx/config/local.svsfix.cfg'
    $folder=Split-Path $file
    [void][IO.Directory]::CreateDirectory($folder)
    $original=@'
## SVS Fix 1.0.3
[Menu]
ScalePercent = 90
Language = English

[ExplorationInterpolation]
Enabled = true
InterpolateCamera = true
SamplePhysicsSteps = true
[Rendering]
FieldReflections = false
GpuFloorProjection = true
[HairPhysics]
Enabled = true
[Other]
Enabled = false
Name = Нептун
'@
    $bom=[Text.UTF8Encoding]::new($true)
    [IO.File]::WriteAllText($file,$original,$bom)
    $hash=(Get-FileHash $file).Hash
    $cfg=[Svs.ModManager.FixConfig]::new($root)
    $changes=[Collections.Generic.Dictionary[string,string]]::new()
    $changes.Add('Menu.ScalePercent','90')
    if($cfg.Save($changes)){throw 'Unnecessary save'}
    $changes['Menu.ScalePercent']='125'
    $changes.Add('Menu.Language','Russian')
    $changes.Add('ExplorationInterpolation.InterpolateCamera','false')
    $changes.Add('Rendering.FieldReflections','true')
    if(!$cfg.Save($changes)){throw 'Expected changes'}
    $target=$original.Replace('90','125').Replace('English','Russian').Replace('InterpolateCamera = true','InterpolateCamera = false').Replace('FieldReflections = false','FieldReflections = true')
    if([IO.File]::ReadAllText($file) -cne $target -or [IO.File]::ReadAllBytes($file)[0] -ne 239){throw 'Changed encoding or unrelated data'}
    $copy=Get-ChildItem -LiteralPath $folder -Filter '*.bak'
    if($copy.Count -ne 1 -or (Get-FileHash $copy.FullName).Hash -ne $hash){throw 'Incorrect backup'}
    $stale=$false
    try{[void]$cfg.Save($changes)}catch{$stale=$_.Exception.GetBaseException() -is [IO.IOException]}
    if(!$stale){throw 'Overwrote newer config'}
    $cfg=[Svs.ModManager.FixConfig]::new($root)
    if($cfg.Get('Menu.ScalePercent') -ne '125'){throw 'Not persisted'}
    $changes['Menu.ScalePercent']='99'
    $invalid=$false
    try{[void]$cfg.Save($changes)}catch{$invalid=$_.Exception.GetBaseException() -is [IO.InvalidDataException]}
    if(!$invalid){throw 'Unsupported scale accepted'}
    [IO.File]::WriteAllText($file,"[Menu]\nLanguage=English\nLanguage=Russian".Replace('\n',[Environment]::NewLine))
    $duplicate=$false
    try{[void][Svs.ModManager.FixConfig]::new($root)}catch{$duplicate=$_.Exception.GetBaseException() -is [IO.InvalidDataException]}
    if(!$duplicate){throw 'Duplicate key accepted'}
    'SVS Fix settings: round trip, backup, no-op, stale, invalid and duplicate OK'
} finally {
    if([IO.Path]::GetDirectoryName($root) -eq [IO.Path]::GetTempPath().TrimEnd('\') -and (Split-Path $root -Leaf).StartsWith('studio-fix-config-')){
        [IO.Directory]::Delete($root,$true)
    }
}
