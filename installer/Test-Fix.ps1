param([string]$File,[string]$GamePath,[string]$Stand,[string]$CurrentPlugin,[string]$PreviousPlugin)
$ErrorActionPreference='Stop'
$asm=[Reflection.Assembly]::LoadFile((Get-Item $File).FullName)
function Test-Detection($folder,$expected){
    $version=''
    $msg=[Svs.ModManager.FixRequirement]::Inspect($folder,$true,[ref]$version)
    $found=if($msg){$msg}else{$version}
    if(!$found -or !$found.StartsWith($expected)){throw "$expected vs $found"}
    $found
}
Test-Detection $GamePath '1.0.2'
if($Stand){Test-Detection $Stand 'Outdated SVS Fix'}
$temp=[IO.Directory]::CreateTempSubdirectory("studio-fix-check-").FullName
try{
    $plugins="$temp/BepInEx/plugins"
    $null=New-Item -ItemType Directory -Path "$plugins/SvsFix","$temp/BepInEx/core","$temp/dotnet"
    $null=New-Item -ItemType File -Path "$temp/neptunia-sisters-vs-sisters.exe"
    Test-Detection $temp 'Install SVS Fix'
    Set-Content "$temp/winhttp.dll" 'test'
    $partial=Test-Detection $temp 'Incomplete loader'
    if($partial -notmatch 'doorstop_config.ini' -or $partial -notmatch 'coreclr.dll' -or $partial -notmatch 'BepInEx.Unity.IL2CPP.dll'){throw $partial}
    foreach($part in 'doorstop_config.ini','dotnet/coreclr.dll','BepInEx/core/BepInEx.Unity.IL2CPP.dll'){
        Set-Content "$temp/$part" 'test'
    }
    Test-Detection $temp 'Install SvS Fix'
    foreach($part in 'winhttp.dll','dotnet/coreclr.dll','BepInEx/core/BepInEx.Unity.IL2CPP.dll'){
        Copy-Item -LiteralPath "$GamePath/$part" -Destination "$temp/$part" -Force
    }
    if($PreviousPlugin){
        Copy-Item -LiteralPath $PreviousPlugin -Destination "$plugins/SvsFix.dll"
        Test-Detection $temp 'Earlier build of SVS Fix 1.0.2'
        $v=''
        $why=[Svs.ModManager.FixRequirement]::Inspect($temp,$false,[ref]$v)
        if($v -or $why -notlike '*Обновить / восстановить*'){throw $why}
        Remove-Item -LiteralPath "$plugins/SvsFix.dll"
    }
    if(!$CurrentPlugin){$CurrentPlugin="$GamePath/BepInEx/plugins/SvsFix/SvsFix.dll"}
    if($CurrentPlugin){
        foreach($relative in 'SvsFix.dll','SvsFix/SvsFix.dll'){
            $target=Join-Path $plugins $relative
            Copy-Item -LiteralPath $CurrentPlugin -Destination $target
            Test-Detection $temp '1.0.2'
            foreach($part in 'winhttp.dll','dotnet/coreclr.dll','BepInEx/core/BepInEx.Unity.IL2CPP.dll'){
                Set-Content "$temp/$part" 'wrong component'
                Test-Detection $temp 'Loader mismatch'
                Copy-Item -LiteralPath "$GamePath/$part" -Destination "$temp/$part" -Force
            }
            [IO.File]::AppendAllText($target,'modified')
            Test-Detection $temp 'Unrecognized SvS Fix'
            Remove-Item -LiteralPath $target
        }
    }
    Set-Content "$plugins/SvsFix.dll" 'unknown'
    Test-Detection $temp 'Unrecognized SvS Fix'
    Copy-Item $CurrentPlugin "$plugins/SvsFix.dll" -Force
    Copy-Item $CurrentPlugin "$plugins/SvsFix/SvsFix.dll"
    Test-Detection $temp 'Two copies'
}finally{[IO.Directory]::Delete($temp,$true)}
