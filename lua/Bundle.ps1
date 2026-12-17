#requires -Version 7.4
param([Parameter(Mandatory)][string]$Bin,[Parameter(Mandatory)][string]$PythonPath,
      [Parameter(Mandatory)][string]$Client,[Parameter(Mandatory)][string]$RuntimeFrom)
$ErrorActionPreference='Stop'
& $PythonPath -B -X utf8 "$PSScriptRoot/check_examples.py" $Bin
if($LASTEXITCODE){throw 'Lua examples require review'}
& $PythonPath -B -X utf8 "$PSScriptRoot/generate_guide.py" --worker "$Bin/svs-lua.exe" --check
if($LASTEXITCODE){throw 'Lua API reference or example mismatch'}
$temp=[IO.Directory]::CreateTempSubdirectory("studio-lua-").FullName
try{
    Copy-Item -LiteralPath "$Bin/svs-lua.exe" -Destination $temp
    & "$PSScriptRoot/Build-Bridge.ps1" -Client $Client -Output $temp
    & $PythonPath -B -X utf8 -c "import sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import lua_package as kit;root=Path(sys.argv[2]);print(kit.runtime(Path(sys.argv[3]),root,root))" $PSScriptRoot $temp $Bin
    if($LASTEXITCODE){throw 'Lua bundle'}
    $sdk=[IO.Directory]::CreateDirectory("$Bin/SDK/Runtime").FullName
    $runtime=@(Get-ChildItem -LiteralPath $temp -File -Filter 'local.svs.studio.lua-*.svsmod')
    if($runtime.Count -ne 1){throw 'Expected one Lua runtime'}
    Copy-Item -LiteralPath $runtime[0].FullName -Destination $sdk -Force
    foreach($name in 'local.svs.extender-1.0.0.svsmod','local.svs.heroes-1.2.0.svsmod','cri_tables.py'){
        Copy-Item -LiteralPath "$RuntimeFrom/SDK/Runtime/$name" -Destination $sdk -Force
    }
    $lua=[IO.Directory]::CreateDirectory("$Bin/SDK/Lua").FullName
    Get-ChildItem "$PSScriptRoot/SDK" -File|Where-Object Extension -in '.md','.lua','.json'|Copy-Item -Destination $lua -Force
}finally{
    if([IO.Path]::GetDirectoryName($temp) -eq [IO.Path]::GetTempPath().TrimEnd('\') -and (Split-Path $temp -Leaf).StartsWith("studio-lua-")){Remove-Item -LiteralPath $temp -Recurse -Force}
}
