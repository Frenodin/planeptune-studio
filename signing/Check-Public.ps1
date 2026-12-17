#requires -Version 7.4
param([Parameter(Mandatory)][string]$Pin)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/Identity.ps1"
$cert=Get-StudioIdentity $Pin $true
if(!$cert.HasPrivateKey){throw 'Private key unavailable'}
$tool=Get-Command signtool.exe -CommandType Application -ErrorAction Stop
if(!$env:STUDIO_RFC3161 -or ([Uri]$env:STUDIO_RFC3161).Scheme -notin 'http','https'){throw 'Set STUDIO_RFC3161 to your CA timestamp URL'}
"Ready $($tool.Source) $($cert.Subject)"
