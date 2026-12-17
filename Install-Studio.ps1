#requires -Version 7.4
[CmdletBinding(DefaultParameterSetName='Install')]
param(
    [Parameter(Mandatory=$true)][string]$Root,
    [Parameter(Mandatory=$true,ParameterSetName='Install')][string]$Archive,
    [Parameter(ParameterSetName='Install')][string]$SignerSha256,
    [Parameter(ParameterSetName='Install')][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256,
    [Parameter(Mandatory=$true,ParameterSetName='Rollback')][switch]$Rollback
)
$ErrorActionPreference='Stop'
function Read-StudioUpdate([string]$Path,[string]$Pin){
    if($Pin -notmatch '^[a-f0-9]{64}$'){throw 'Supply -SignerSha256 from a trusted source'}
    foreach($suffix in '.update.json','.update.p7s'){
        $item=Get-Item -LiteralPath ($Path+$suffix)
        if($item.Length -gt 65536 -or !$item.Length){throw 'Invalid update metadata'}
    }
    $data=[IO.File]::ReadAllBytes("$Path.update.json")
    $sig=[IO.File]::ReadAllBytes("$Path.update.p7s")
    $cms=[Security.Cryptography.Pkcs.SignedCms]::new([Security.Cryptography.Pkcs.ContentInfo]::new($data),$true)
    $cms.Decode($sig)
    if($cms.SignerInfos.Count -ne 1 -or $cms.SignerInfos[0].DigestAlgorithm.Value -ne '2.16.840.1.101.3.4.2.1'){throw 'Expected one SHA-256 signature'}
    $cms.CheckSignature($true)
    $cert=$cms.SignerInfos[0].Certificate
    if(!$cert -or $cert.GetCertHashString('SHA256') -ne $Pin -or $cert.NotBefore -gt (Get-Date) -or $cert.NotAfter -lt (Get-Date)){throw 'Invalid or unexpected update signer'}
    if($cert.Extensions['2.5.29.37'].EnhancedKeyUsages.Value -notcontains '1.3.6.1.5.5.7.3.3'){throw 'Code signing usage required'}
    $doc=[Text.UTF8Encoding]::new($false,$true).GetString($data)|ConvertFrom-Json
    if($doc.format -cne 'Planeptune.Update.1' -or $doc.channel -cnotin 'local','public' -or $doc.signer -ne $Pin -or
        $doc.version -cnotmatch '^\d+\.\d+(\.\d+)?$' -or $doc.build -cne '11797782' -or $doc.platform -cne 'win-x64' -or
        $doc.file -cne "Planeptune-Studio-$($doc.version)-11797782-win-x64-$($doc.channel).zip" -or
        $doc.file -cne [IO.Path]::GetFileName($Path) -or $doc.sha256 -notmatch '^[a-f0-9]{64}$' -or
        $doc.installerSha256 -notmatch '^[a-f0-9]{64}$'){throw 'Unexpected release metadata'}
    if($doc.channel -eq 'public' -and (!$cert.Verify() -or $cert.Subject -eq $cert.Issuer)){throw 'Untrusted public signer'}
    if($doc.channel -eq 'local' -and $cert.Subject -cne 'CN=Planeptune Studio Local Test'){throw 'Invalid local signer'}
    return $doc
}
# Inventory the whole private staging tree before changing it. Never traverse
# links or mix a different payload, user files or an active version into a retry.
function Read-StudioStage([string]$Folder,[string]$Digest,$Entries,$Hashes){
    $dirs=[Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    foreach($name in $Entries.Keys){
        for($i=$name.LastIndexOf('/');$i -gt 0;$i=$name.LastIndexOf('/',$i-1)){
            if(!$dirs.Add($name.Substring(0,$i))){break}
        }
    }
    $queue=[Collections.Generic.Queue[string]]::new()
    $queue.Enqueue($Folder)
    $found=[Collections.Generic.Dictionary[string,string]]::new([StringComparer]::Ordinal)
    $marker=$false
    while($queue.Count){
        $current=$queue.Dequeue()
        if([IO.File]::GetAttributes($current) -band [IO.FileAttributes]::ReparsePoint){throw 'Version folder is a link'}
        foreach($child in [IO.Directory]::EnumerateFileSystemEntries($current)){
            $attributes=[IO.File]::GetAttributes($child)
            if($attributes -band [IO.FileAttributes]::ReparsePoint){throw "Link in interrupted update: $child"}
            $key=[IO.Path]::GetRelativePath($Folder,$child).Replace('\','/')
            if($attributes -band [IO.FileAttributes]::Directory){
                if(!$dirs.Contains($key)){throw "Unexpected directory in interrupted update: $key"}
                $queue.Enqueue($child)
            }elseif($key -ceq '.installing'){
                if([IO.FileInfo]::new($child).Length -ne 64 -or [IO.File]::ReadAllText($child) -cne $Digest){
                    throw 'Interrupted update belongs to another archive'
                }
                $marker=$true
            }elseif($Entries.ContainsKey($key)){
                $found.Add($key,$child)
            }else{throw "Unexpected file in interrupted update: $key"}
        }
    }
    if(!$marker){throw 'Version directory exists without an installation marker'}
    $partial=$null
    [long]$bytes=0
    foreach($key in $found.Keys){
        $file=$found[$key]
        $length=[IO.FileInfo]::new($file).Length
        $expected=$Entries[$key].Length
        if($length -lt $expected -and !$partial){
            $partial=$key
        }elseif($length -ne $expected -or (Get-FileHash -LiteralPath $file).Hash -ine $Hashes[$key]){
            throw "Modified file in interrupted update: $key"
        }else{$bytes+=$length}
    }
    # A process killed during ExtractToFile can leave one short file.
    # Require it to be an exact prefix of the verified ZIP entry.
    if($partial){
        $source=$Entries[$partial].Open()
        try{
            $sum=[Security.Cryptography.IncrementalHash]::CreateHash([Security.Cryptography.HashAlgorithmName]::SHA256)
            try{
                $buffer=[byte[]]::new(65536)
                $left=[IO.FileInfo]::new($found[$partial]).Length
                while($left -gt 0){
                    $n=[int][Math]::Min([long]$buffer.Length,$left)
                    $source.ReadExactly($buffer,0,$n)
                    $sum.AppendData($buffer,0,$n)
                    $left-=$n
                }
                if([Convert]::ToHexString($sum.GetHashAndReset()) -ine (Get-FileHash -LiteralPath $found[$partial]).Hash){
                    throw "Modified partial file: $partial"
                }
            }finally{$sum.Dispose()}
        }finally{$source.Dispose()}
        [void]$found.Remove($partial)
    }
    return @{complete=$found;bytes=$bytes;partial=$partial}
}
function Write-StudioNewFile([string]$Path,[string]$Content){
    $tempPath=$Path+'.'+[guid]::NewGuid().ToString('N')+'.tmp'
    try{
        [IO.File]::WriteAllText($tempPath,$Content,[Text.Encoding]::ASCII)
        [IO.File]::Move($tempPath,$Path)
    }finally{[IO.File]::Delete($tempPath)}
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$Root=[IO.Path]::GetFullPath($Root)
[void][IO.Directory]::CreateDirectory($Root)
$state=Join-Path $Root 'active-version.txt'
$launcher=Join-Path $Root 'Planeptune Studio.cmd'
$launchText=@'
@echo off
setlocal
set "SVS_STUDIO_INSTALL_DATA=%~dp0UserData"
set "SVS_EDITOR_LANGUAGE_FILE=%~dp0UserData\editor-language.txt"
for /f "usebackq tokens=1 delims=," %%v in ("%~dp0active-version.txt") do start "" "%~dp0%%v\Planeptune Studio.exe"
'@
$lock=[IO.File]::Open((Join-Path $Root 'studio-update.lock'),'OpenOrCreate','ReadWrite','None')
try {
    $old=$null
    $resume=$null
    if(Test-Path -LiteralPath $state){
        $items=[IO.File]::ReadAllText($state).Split([char]',')
        $old=@{active=$items[0];previous=$items[1]}
        if($old.active -cnotmatch '^v-[a-f0-9]{16}$'){throw 'Invalid current version'}
    }
    if($Rollback){
        if(!$old -or $old.previous -cnotmatch '^v-[a-f0-9]{16}$'){throw 'No previous version'}
        $id=$old.previous
        $target=Join-Path $Root $id
        if(!(Test-Path -LiteralPath "$target/Planeptune Studio.exe" -PathType Leaf)){throw 'Missing previous version'}
        foreach($line in [IO.File]::ReadAllLines("$target/SHA256SUMS.txt")){
            if($line -cnotmatch '^([0-9a-f]{64})  (.+)$' -or $Matches[2] -match '(^[\\/]|:|\\|(^|/)\.\.(/|$))'){throw 'Invalid file list'}
            if((Get-FileHash -LiteralPath (Join-Path $target $Matches[2])).Hash -ine $Matches[1]){throw "Modified file $line"}
        }
    } else {
        $Archive=(Get-Item -LiteralPath $Archive).FullName
        $pinFile=Join-Path $Root 'studio-signer.sha256'
        if([IO.File]::Exists($pinFile)){
            $known=[IO.File]::ReadAllText($pinFile).Trim()
            if($SignerSha256 -and $known -ne $SignerSha256){throw 'Pinned signer differs'}
            $SignerSha256=$known
        }
        $release=Read-StudioUpdate $Archive $SignerSha256
        if($Sha256 -and $Sha256 -ne $release.sha256){throw 'Expected digest differs from release'}
        $Sha256=$release.sha256
        $id='v-'+$Sha256.Substring(0,16).ToLowerInvariant()
        $target=Join-Path $Root $id
        if($old -and $id -in $old.active,$old.previous){throw 'Version already installed'}
        if(!$old -and (Test-Path -LiteralPath $launcher)){
            # First setup can stop between writing the launcher and committing state.
            if(![IO.File]::Exists($pinFile) -or ![IO.File]::Exists((Join-Path $target '.installing')) -or
                ([IO.File]::GetAttributes($launcher) -band [IO.FileAttributes]::ReparsePoint) -or
                [IO.FileInfo]::new($launcher).Length -ne $launchText.Length -or
                [IO.File]::ReadAllText($launcher,[Text.Encoding]::ASCII) -cne $launchText){throw 'Launcher already exists'}
        }
        $file=[IO.File]::Open($Archive,'Open','Read','Read')
        try {
            if($file.Length -ne $release.bytes -or (Get-FileHash -InputStream $file -Algorithm SHA256).Hash -ine $Sha256){throw 'ZIP SHA-256 mismatch'}
            $file.Position=0
            $zip=[IO.Compression.ZipArchive]::new($file,[IO.Compression.ZipArchiveMode]::Read,$true)
            try {
                $prefix='Planeptune Studio/'
                $manifest=$zip.GetEntry($prefix+'SHA256SUMS.txt')
                if(!$manifest -or $manifest.Length -gt 8MB -or $zip.Entries.Count -gt 40000){throw 'Invalid manifest'}
                $reader=[IO.StreamReader]::new($manifest.Open())
                try{$lines=$reader.ReadToEnd().Split([char]10)} finally{$reader.Dispose()}
                $hashes=[Collections.Generic.Dictionary[string,string]]::new([StringComparer]::Ordinal)
                $names=[Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
                foreach($line in $lines){
                    if(!$line){continue}
                    if($line.TrimEnd([char]13) -cnotmatch '^([0-9a-f]{64})  (.+)$'){throw 'Invalid checksum'}
                    if(!$names.Add($Matches[2]) -or $Matches[2] -in '.installing','SHA256SUMS.txt'){throw 'Reserved or duplicate file name'}
                    $hashes.Add($Matches[2],$Matches[1])
                }
                foreach($required in 'Planeptune Studio.exe','Planeptune.portable','svs-mod-manager.exe','EditorRuntime/python.exe'){
                    if(!$hashes.ContainsKey($required)){throw "Missing $required"}
                }
                if($hashes['Install-Studio.ps1'] -ne $release.installerSha256){throw 'Installer hash mismatch'}
                # A version becomes visible only after active-version.txt is committed.
                # This also works on volumes that reject renaming populated directories.
                $stage=$target
                $pending=Join-Path $stage '.installing'
                $entries=[Collections.Generic.Dictionary[string,object]]::new([StringComparer]::Ordinal)
                $manifestStream=$manifest.Open()
                try{$hashes.Add('SHA256SUMS.txt',(Get-FileHash -InputStream $manifestStream).Hash)}
                finally{$manifestStream.Dispose()}
                $size=0
                foreach($entry in $zip.Entries){
                    if(!$entry.FullName.StartsWith($prefix,[StringComparison]::Ordinal)){throw 'Unexpected ZIP root'}
                    $key=$entry.FullName.Substring($prefix.Length)
                    if($key -match '[:\\]|(^|/)(\.{1,2}|)(/|$)|[. ](/|$)|(^|/)(con|aux|nul|prn|com\d|lpt\d)(\.|/|$)'){throw "Invalid entry $key"}
                    $size+=$entry.Length
                    if($size -gt 4GB){throw 'Package too large'}
                    $dest=Join-Path $stage $key
                    if(![IO.Path]::GetFullPath($dest).StartsWith($stage+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Invalid path'}
                    if(!$hashes.ContainsKey($key)){throw "Unlisted file $key"}
                    $entries.Add($key,$entry)
                }
                if($entries.Count -ne $hashes.Count){throw 'Missing files'}
                if([IO.Path]::Exists($stage)){
                    $resume=Read-StudioStage $stage $Sha256 $entries $hashes
                }else{
                    [void][IO.Directory]::CreateDirectory($stage)
                    Write-StudioNewFile $pending $Sha256
                }
                foreach($key in $entries.Keys){
                    if($resume -and $resume.complete.ContainsKey($key)){continue}
                    $dest=Join-Path $stage $key
                    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest))
                    if($resume -and $resume.partial -ceq $key){
                        # Replace the confirmed prefix without writing through an existing hard link.
                        $repair=Join-Path $Root ([guid]::NewGuid().ToString('N')+'.part')
                        try{
                            [IO.Compression.ZipFileExtensions]::ExtractToFile($entries[$key],$repair,$false)
                            if((Get-FileHash -LiteralPath $repair).Hash -ine $hashes[$key]){throw "Invalid file $key"}
                            [IO.File]::Move($repair,$dest,$true)
                        }finally{[IO.File]::Delete($repair)}
                    }else{
                        [IO.Compression.ZipFileExtensions]::ExtractToFile($entries[$key],$dest,$false)
                        if((Get-FileHash -LiteralPath $dest).Hash -ine $hashes[$key]){throw "Invalid file $key"}
                    }
                }
            }finally{$zip.Dispose()}
        }finally{$file.Dispose()}
    }
    if(!$Rollback -and ![IO.File]::Exists($pinFile)){
        Write-StudioNewFile $pinFile $SignerSha256
    }
    if(![IO.File]::Exists($launcher)){
        Write-StudioNewFile $launcher $launchText
    }
    $next=@{active=$id;previous=$old.active}
    $tmp=Join-Path $Root ([guid]::NewGuid().ToString('N')+'.tmp')
    [IO.File]::WriteAllText($tmp,($id+','+$old.active),[Text.Encoding]::ASCII)
    if([IO.File]::Exists($state)){[IO.File]::Replace($tmp,$state,$state+'.bak')}else{[IO.File]::Move($tmp,$state)}
    if(!$Rollback){[IO.File]::Delete($pending)}
    if($resume){
        $next.reusedFiles=$resume.complete.Count
        $next.reusedBytes=$resume.bytes
        $next.repaired=$resume.partial
    }
    $next|ConvertTo-Json -Compress
}finally{$lock.Dispose()}
