#requires -Version 7.4
function Get-StudioIdentity([string]$Pin,[bool]$PublicTrust,[switch]$ModAuthor){
    if($Pin -notmatch '^[a-f0-9]{64}$'){throw 'Expected SHA-256 of signing certificate'}
    $cert=@(Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object {$_.GetCertHashString('SHA256') -eq $Pin})
    if($cert.Count -ne 1){throw 'Signing identity not found'}
    $cert=$cert[0]
    if(!$cert.HasPrivateKey -or $cert.NotAfter -lt (Get-Date) -or $cert.NotBefore -gt (Get-Date)){throw 'Invalid signing identity'}
    if($PublicTrust -and (!$cert.Verify() -or $cert.Subject -eq $cert.Issuer)){throw 'Trusted production certificate required'}
    if(!$ModAuthor -and !$PublicTrust -and $cert.Subject -cne 'CN=Planeptune Studio Local Test'){throw 'Expected local test certificate'}
    return $cert
}
function New-StudioSignature([byte[]]$Data,$Certificate){
    $msg=[Security.Cryptography.Pkcs.SignedCms]::new([Security.Cryptography.Pkcs.ContentInfo]::new($Data),$true)
    $signer=[Security.Cryptography.Pkcs.CmsSigner]::new($Certificate)
    $signer.DigestAlgorithm=[Security.Cryptography.Oid]::new('2.16.840.1.101.3.4.2.1')
    $signer.IncludeOption=[Security.Cryptography.X509Certificates.X509IncludeOption]::EndCertOnly
    $msg.ComputeSignature($signer)
    $msg.CheckSignature($true)
    return ,$msg.Encode()
}
