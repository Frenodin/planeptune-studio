#requires -Version 7.4
param([Parameter(Mandatory)][string[]]$Archive,[Parameter(Mandatory)][string]$Pin,[switch]$PublicTrust,[switch]$InPlace)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/Identity.ps1"
$cert=Get-StudioIdentity $Pin $PublicTrust.IsPresent -ModAuthor
$pin=$cert.GetCertHashString('SHA256')
foreach($name in $Archive){
    $path=(Get-Item -LiteralPath $name).FullName
    if([IO.Path]::GetExtension($path) -ine '.svsmod'){throw 'Expected .svsmod'}
    $output=if($InPlace){$path}else{[IO.Path]::ChangeExtension($path,'signed.svsmod')}
    $temp=$output+'.'+[guid]::NewGuid().ToString('N')+'.tmp'
    try{
        [IO.File]::Copy($path,$temp,$false)
        $file=[IO.File]::Open($temp,'Open','ReadWrite','None')
        try{
            if($file.Length -lt 22){throw 'Truncated ZIP'}
            $file.Position=$file.Length-22
            $tail=[byte[]]::new(22)
            $file.ReadExactly($tail)
            if([BitConverter]::ToUInt32($tail,0) -ne 0x06054b50 -or [BitConverter]::ToUInt16($tail,20)){throw 'Only unsigned ZIP32 packages without archive comment can be signed'}
            $file.Position=0
            $hash=(Get-FileHash -InputStream $file -Algorithm SHA256).Hash
            $data=[Text.Encoding]::ASCII.GetBytes(('Planeptune.SvsMod.1',$pin,$hash -join [char]10))
            $signature=New-StudioSignature $data $cert
            $comment=[Text.Encoding]::ASCII.GetBytes("SVSMOD1:"+$pin+":"+[Convert]::ToHexString($signature))
            if($comment.Length -gt 65535){throw 'Signature too large'}
            $file.Position=$file.Length-2
            $file.Write([BitConverter]::GetBytes([uint16]$comment.Length))
            $file.Write($comment)
            $file.Flush($true)
        }finally{$file.Dispose()}
        [IO.File]::Move($temp,$output,$InPlace.IsPresent)
        $output
    }finally{if([IO.File]::Exists($temp)){[IO.File]::Delete($temp)}}
}
