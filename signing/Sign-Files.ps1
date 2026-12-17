#requires -Version 7.4
param([Parameter(Mandatory)][string]$Directory,[Parameter(Mandatory)][string]$Pin,[switch]$VerifyOnly,[switch]$PublicTrust)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/Identity.ps1"
$cert=Get-StudioIdentity $Pin $PublicTrust.IsPresent
if($PublicTrust){
    $tool=(Get-Command signtool.exe -CommandType Application -ErrorAction Stop).Source
    $timestamp=$env:STUDIO_RFC3161
    if([string]::IsNullOrWhiteSpace($timestamp) -or ([Uri]$timestamp).Scheme -notin 'http','https'){throw 'Set STUDIO_RFC3161 to your CA timestamp URL'}
}
$files=Get-ChildItem -LiteralPath $Directory -Recurse -File | Where-Object Extension -In '.ps1','.exe','.dll'
if(!$files){throw 'No files to sign'}
foreach($file in $files){
    if($file.Attributes -band [IO.FileAttributes]::ReparsePoint){throw $file.Name}
    if(!$VerifyOnly){
        if((Get-AuthenticodeSignature -LiteralPath $file.FullName).Status -ne 'NotSigned'){throw "Expected unsigned input $file"}
        if($PublicTrust){
            & $tool sign /sha1 $cert.Thumbprint /s My /fd SHA256 /tr $timestamp /td SHA256 $file.FullName
            if($LASTEXITCODE -ne 0){throw "SignTool signing or timestamp failed: $file"}
        }else{
            $null=Set-AuthenticodeSignature -LiteralPath $file.FullName -Certificate $cert -HashAlgorithm SHA256 -IncludeChain Signer
        }
    }
    $auth=Get-AuthenticodeSignature -LiteralPath $file.FullName
    if(!$auth.SignerCertificate -or $auth.SignerCertificate.GetCertHashString('SHA256') -ne $Pin){throw "Wrong signer $file"}
    if($PublicTrust){
        if(!$auth.TimeStamperCertificate){throw "Timestamp required: $file"}
        & $tool verify /pa /all /tw $file.FullName
        if($LASTEXITCODE -ne 0){throw "SignTool verification failed: $file"}
    }
    # Accept only CERT_E_UNTRUSTEDROOT for the pinned local identity. Never accept a generic UnknownError.
    if($auth.Status -ne 'Valid'){
        $field=$auth.GetType().GetField('_win32Error',[Reflection.BindingFlags]'NonPublic,Instance')
        if($PublicTrust -or !$field -or $field.GetValue($auth).ToString('X') -ne '800B0109'){throw "$file $($auth.Status)"}
    }
    "$(if($PublicTrust){'Valid'}else{'PinnedLocal'}) $([IO.Path]::GetRelativePath($Directory,$file.FullName))"
}
