#requires -Version 7.4
param([Parameter(Mandatory)][string]$Release,[Parameter(Mandatory)][string]$Pin,[Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$zip=Get-Item -LiteralPath "$Release/Planeptune-Studio-0.1-11797782-win-x64-local.zip"
$cms=[Security.Cryptography.Pkcs.SignedCms]::new([Security.Cryptography.Pkcs.ContentInfo]::new([IO.File]::ReadAllBytes("$zip.update.json")),$true)
$cms.Decode([IO.File]::ReadAllBytes("$zip.update.p7s"))
$cms.CheckSignature($true)
$manifest=Get-Content -LiteralPath "$zip.update.json" -Raw |ConvertFrom-Json
$sha=(Get-FileHash $zip.FullName).Hash.ToLowerInvariant()
if($cms.SignerInfos.Count -ne 1 -or $cms.SignerInfos[0].Certificate.GetCertHashString("SHA256") -ne $Pin -or $manifest.sha256 -ne $sha -or $manifest.file -ne $zip.Name){throw "CMS / SHA-256"}
$z=[IO.Compression.ZipFile]::OpenRead($zip.FullName)
try{
    $stream=$z.GetEntry('Planeptune Studio/SHA256SUMS.txt').Open()
    try{$list=(Get-FileHash -InputStream $stream).Hash.ToLowerInvariant()}finally{$stream.Dispose()}
    $mb=[math]::Ceiling(($z.Entries|Measure-Object -Property Length -Sum).Sum/1MB)+64
}finally{$z.Dispose()}
$work=[IO.Directory]::CreateTempSubdirectory("studio-setup-").FullName
try{
    $framework="$env:SystemRoot/Microsoft.NET/Framework64/v4.0.30319"
    $ico=(Resolve-Path "$root/gui/Assets/Planeptune.ico").Path
    $common=@('/nologo','/optimize+','/platform:x64','/target:winexe',"/win32icon:$ico",'/codepage:65001')
    foreach($ref in 'WPF/PresentationCore','WPF/PresentationFramework','WPF/WindowsBase','System.Xaml','System','System.Core','System.Xml','System.Drawing','System.Windows.Forms','System.IO.Compression','System.Web.Extensions'){
        $common+="/reference:$framework/$ref.dll"
    }
    Write-Output $PSScriptRoot
    $app="$work\Planeptune Studio.exe"
    & "$framework/csc.exe" @common "/out:$app" "$PSScriptRoot\Launcher.cs" "$PSScriptRoot\..\StudioVersion.cs"
    if($LASTEXITCODE){throw 'Launcher'}
    & "$root/signing/Sign-Files.ps1" -Directory $work -Pin $Pin
    $launcher=(Get-FileHash $app).Hash.ToLowerInvariant()
    "namespace Studio.Setup {internal static class Build {public const string Digest=""$sha"",Pin=""$Pin"",Files=""$list"",Launcher=""$launcher"";public const int Megabytes=$mb;}}"|Set-Content "$work\Build.cs" -Encoding ascii
    $dist=New-Item -ItemType Directory -Path "$work\Output"
    $name='Planeptune Studio Setup 0.1 Beta.exe'
    $setup=Join-Path $dist.FullName $name
    & "$framework/csc.exe" @common "/out:$setup" "/resource:$($zip.FullName),Studio.zip" "/resource:$app,Launcher.exe" "/resource:$ico,Logo.ico" "/resource:$PSScriptRoot\Setup.xaml,Setup.xaml" "$PSScriptRoot\Install.cs" "$PSScriptRoot\..\StudioVersion.cs" "$PSScriptRoot\Setup.cs" "$PSScriptRoot\FixRequirement.cs" "$PSScriptRoot\FixDownload.cs" "$work\Build.cs"
    if($LASTEXITCODE){throw 'Installer'}
    & "$root/signing/Sign-Files.ps1" -Directory $dist.FullName -Pin $Pin
    $null=[IO.Directory]::CreateDirectory($Output)
    Copy-Item -LiteralPath $setup -Destination "$Output/$name" -Force
    $hash=(Get-FileHash "$Output/$name").Hash.ToLowerInvariant()
    "$hash  $name"|Set-Content -LiteralPath "$Output/$name.sha256" -Encoding ascii
    "$name $hash $mb MB"
}finally{
    if([IO.Path]::GetDirectoryName($work) -eq [IO.Path]::GetTempPath().TrimEnd('\') -and (Split-Path $work -Leaf).StartsWith("studio-setup-")){Remove-Item -LiteralPath $work -Recurse -Force}
}
