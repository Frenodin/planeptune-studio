#requires -Version 7.4
param(
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{64}$')][string]$Index,
    [Parameter(Mandatory)][ValidateRange(64,2048)][int]$Megabytes,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$Pin,
    [Parameter(Mandatory)][ValidateSet('Planeptune Studio Setup 0.1 Beta.2.exe')][string]$Name
)
$ErrorActionPreference='Stop'
$src=Split-Path $PSScriptRoot
$Job=Join-Path $src 'build/Installer'
$installer=Join-Path $src 'installer'
$framework=Join-Path $env:SystemRoot 'Microsoft.NET/Framework64/v4.0.30319'
$icon=Join-Path $src 'gui/Assets/Planeptune.ico'
$launcher=Join-Path $Job 'Planeptune Studio.exe'
$zip=Join-Path $Job 'Studio.zip'
$compiler=Join-Path $PSScriptRoot 'Compile-Desktop.ps1'
$common=@('/nologo','/optimize+','/platform:x64','/target:winexe',"/win32icon:$icon",'/codepage:65001')
foreach($ref in 'WPF/PresentationCore','WPF/PresentationFramework','WPF/WindowsBase','System.Xaml','System','System.Core','System.Xml','System.Drawing','System.Windows.Forms','System.IO.Compression','System.Web.Extensions'){
    $common+="/reference:$framework/$ref.dll"
}
& $compiler -ArgumentsCsc ($common+@("/out:$launcher")) -Sources @("$installer/Launcher.cs","$src/StudioVersion.cs")
$sha=(Get-FileHash -LiteralPath $zip).Hash.ToLowerInvariant()
$launcherDigest=(Get-FileHash -LiteralPath $launcher).Hash.ToLowerInvariant()
$build=Join-Path $Job 'Build.cs'
$metadata='namespace Studio.Setup {internal static class Build {public const string Digest="'+$sha+'",Pin="'+$Pin+'",Files="'+$Index+'",Launcher="'+$launcherDigest+'";public const int Megabytes='+$Megabytes+';}}'
$metadata | Set-Content -LiteralPath $build -Encoding ascii -NoNewline
$setupArgs=$common+@("/out:$Job/$Name","/resource:$zip,Studio.zip","/resource:$launcher,Launcher.exe","/resource:$icon,Logo.ico","/resource:$installer/Setup.xaml,Setup.xaml")
& $compiler -ArgumentsCsc $setupArgs -Sources @("$installer/Install.cs","$src/StudioVersion.cs","$installer/Setup.cs","$installer/FixRequirement.cs",$build)
Write-Host "Embedded package $sha ($Megabytes MiB including the installer's disk allowance)"
