#requires -Version 7.4
param([Parameter(Mandatory)][string]$PublicFile,[ValidatePattern('^[\p{L}\p{N} _.-]{1,60}$')][string]$Author='Planeptune Studio Local Test')
$ErrorActionPreference='Stop'
$path=[IO.Path]::GetFullPath($PublicFile)
if([string]::IsNullOrWhiteSpace($Author)){throw 'Missing author'}
$subject='CN='+$Author.Trim()
if(Test-Path -LiteralPath $path){
    $pub=[Security.Cryptography.X509Certificates.X509Certificate2]::new($path)
    $cert=Get-Item -LiteralPath "Cert:\CurrentUser\My\$($pub.Thumbprint)"
}else{
    $cert=New-SelfSignedCertificate -Subject $subject -Type CodeSigningCert -CertStoreLocation Cert:\CurrentUser\My -KeyAlgorithm RSA -KeyLength 3072 -KeyExportPolicy NonExportable -Provider 'Microsoft Software Key Storage Provider' -HashAlgorithm SHA256 -NotAfter (Get-Date).AddYears(2)
    [IO.File]::WriteAllBytes($path,$cert.RawData)
    $pub=[Security.Cryptography.X509Certificates.X509Certificate2]::new($path)
}
if($cert.Subject -cne $subject -or !$cert.HasPrivateKey -or $pub.HasPrivateKey -or $cert.NotAfter -lt (Get-Date)){throw 'Invalid test identity'}
$rsa=[Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($cert)
$check=[Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPublicKey($pub)
try{
    if($rsa.Key.ExportPolicy -ne 0 -or $rsa.KeySize -lt 3072){throw 'Key policy'}
    $data=[Security.Cryptography.RandomNumberGenerator]::GetBytes(64)
    $padding=[Security.Cryptography.RSASignaturePadding]::Pkcs1
    $proof=$rsa.SignData($data,'SHA256',$padding)
    if(!$check.VerifyData($data,$proof,'SHA256',$padding)){throw 'Key mismatch'}
    $data[0]=$data[0] -bxor 1
    if($check.VerifyData($data,$proof,'SHA256',$padding)){throw 'Tamper accepted'}
    [ordered]@{subject=$pub.Subject;sha256=$pub.GetCertHashString('SHA256');expires=$pub.NotAfter.ToString('o');bits=$rsa.KeySize;exportable=$false;challenge='OK';tamper='rejected';windowsTrusted=$pub.Verify()} | ConvertTo-Json
}finally{$rsa.Dispose();$check.Dispose()}
