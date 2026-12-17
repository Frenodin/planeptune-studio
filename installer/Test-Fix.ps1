param([string]$File,[string]$GamePath,[string]$Stand)
$ErrorActionPreference='Stop'
$asm=[Reflection.Assembly]::LoadFile((Get-Item $File).FullName)
function Test-Detection($folder,$expected){
    $version=''
    $msg=[Svs.ModManager.FixRequirement]::Inspect($folder,$true,[ref]$version)
    $found=if($msg){$msg}else{$version}
    if(!$found -or !$found.StartsWith($expected)){throw "$expected vs $found"}
    $found
}
Test-Detection $GamePath '1.0.0'
Test-Detection $Stand '0.16.12'
$temp=[IO.Directory]::CreateTempSubdirectory("studio-fix-check-").FullName
try{
    $plugins="$temp/BepInEx/plugins"
    $null=New-Item -ItemType Directory -Path "$plugins/SvsFix","$temp/BepInEx/core"
    $null=New-Item -ItemType File -Path "$temp/neptunia-sisters-vs-sisters.exe","$temp/BepInEx/core/BepInEx.Unity.IL2CPP.dll"
    Test-Detection $temp 'Install SvS Fix'
    Set-Content "$plugins/SvsFix.dll" 'unknown'
    Test-Detection $temp 'Unrecognized SvS Fix'
    Copy-Item "$Stand/BepInEx/plugins/SvsFix.dll" "$plugins/SvsFix.dll" -Force
    Copy-Item "$GamePath/BepInEx/plugins/SvsFix/SvsFix.dll" "$plugins/SvsFix/SvsFix.dll"
    Test-Detection $temp 'Two copies'
}finally{[IO.Directory]::Delete($temp,$true)}
