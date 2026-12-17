param([string]$Release,[string]$Case,[string]$Pin)
$ErrorActionPreference='Stop'
$archive=(Get-ChildItem "$Release/*-local.zip" -File).FullName
$exe=(Get-ChildItem $Release -Recurse -Filter 'Planeptune Studio Setup *.exe' -File).FullName
foreach($file in $archive,$exe){
    $digest=(Get-FileHash $file).Hash
    if($digest -ne (Get-Content "$file.sha256").Split(' ')[0]){throw $file}
    "$(Split-Path $file -Leaf) $digest $((Get-Item $file).Length)"
}
$id=(Get-Content "$Case/Studio/active-version.txt").Split(',')[0]
$folder="$Case/Studio/$id"
if($id -ne ('v-'+(Get-FileHash $archive).Hash.Substring(0,16))){throw $id}
function Test-Names($names){
    foreach($name in $names){
        if($name -match 'rouge|shinku|шинку|(^|[/_. -])руж([/_. -]|$)|new character|[.](log|sav|pdb|svsproject.json|pfx|key)$|/(UserData|SAVELIST|Projects)/'){throw $name}
    }
}
$zip=[IO.Compression.ZipFile]::OpenRead($archive)
try {
    Test-Names $zip.Entries.FullName
    $sums=Get-Content "$folder/SHA256SUMS.txt"
    if($sums.Count+1 -ne $zip.Entries.Count){throw 'Entry count'}
    foreach($line in $sums){
        $sha,$path=$line -split '  ',2
        if((Get-FileHash -LiteralPath "$folder/$path").Hash -ne $sha){throw $path}
    }
    "$($zip.Entries.Count) files. Installed manifest verified"
}finally{$zip.Dispose()}
$names=@('local.svs.graphics','local.svs.extender','local.svs.heroes','local.svs.studio.lua')
$mods=Get-ChildItem $folder -Recurse -File -Filter '*.svsmod'
foreach($mod in $mods){
    $info=& "$folder/svs-mod-manager.exe" verify-mod $mod.FullName|ConvertFrom-Json
    if($LASTEXITCODE -or !$info.signature.trusted -or $info.signature.fingerprint -ne $Pin -or $info.manifest.id -notin $names){throw $mod.Name}
    $names=@($names|Where-Object {$_ -ne $info.manifest.id})
    $zip=[IO.Compression.ZipFile]::OpenRead($mod.FullName)
    try{
        Test-Names $zip.Entries.FullName
        if($zip.Entries.Count -ne 1+$info.manifest.files.Count){throw $mod.Name}
        foreach($entry in $info.manifest.files){
            $stream=$zip.GetEntry("payload/$($entry.path)").Open()
            try {if((Get-FileHash -InputStream $stream).Hash -ne $entry.sha256){throw $entry.path}} finally{$stream.Dispose()}
            $entry.path
        }
    }finally{$zip.Dispose()}
    "$($mod.Name) verified"
}
if($names.Count){throw $names}
foreach($file in $exe,"$Case/Studio/Planeptune Studio.exe","$folder/Planeptune Studio.exe","$folder/svs-mod-manager.exe","$folder/svs-lua.exe"){
    $a=Get-AuthenticodeSignature -LiteralPath $file
    if($a.SignerCertificate.GetCertHashString('SHA256') -ne $Pin){throw $file}
    $errorCode=$a.GetType().GetField('_win32Error',[Reflection.BindingFlags]'NonPublic,Instance').GetValue($a).ToString('X')
    if($a.Status -ne 'Valid' -and $errorCode -ne '800B0109'){throw "$file $errorCode"}
    "$(Split-Path $file -Leaf) Authenticode pin OK $errorCode"
}
