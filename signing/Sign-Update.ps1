#requires -Version 7.4
param([Parameter(Mandatory)][string]$Archive,[Parameter(Mandatory)][string]$Pin,[switch]$PublicTrust)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/Identity.ps1"
$cert=Get-StudioIdentity $Pin $PublicTrust.IsPresent
$file=Get-Item -LiteralPath $Archive
$channel=if($PublicTrust){'public'}else{'local'}
if($file.Name -cnotmatch "^Planeptune-Studio-(\d+\.\d+(?:\.\d+)?)-11797782-win-x64-$channel\.zip$"){throw 'Unexpected release name'}
$version=$Matches[1]
$installer=Join-Path $file.DirectoryName 'Install-Studio.ps1'
$auth=Get-AuthenticodeSignature -LiteralPath $installer
if($auth.SignerCertificate.GetCertHashString('SHA256') -ne $Pin){throw 'Wrong installer signer'}
$doc=[ordered]@{
    format='Planeptune.Update.1';channel=$channel;version=$version;build='11797782';platform='win-x64'
    file=$file.Name;bytes=$file.Length;sha256=(Get-FileHash -LiteralPath $file.FullName).Hash
    installerSha256=(Get-FileHash -LiteralPath $installer).Hash;signer=$cert.GetCertHashString('SHA256')
}
$data=[Text.Encoding]::UTF8.GetBytes(($doc|ConvertTo-Json -Compress))
$sig=New-StudioSignature $data $cert
[IO.File]::WriteAllBytes("$($file.FullName).update.json",$data)
[IO.File]::WriteAllBytes("$($file.FullName).update.p7s",$sig)
"CMS SHA256 $($doc.sha256) $($sig.Length) bytes"
