param([Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
$case=New-Item -ItemType Directory -Path (Join-Path $Output ("test-"+[guid]::NewGuid().ToString('N')))
Copy-Item -LiteralPath "$Output/svs-lua.exe" -Destination $case.FullName
Add-Type -Path "$PSScriptRoot/Worker.cs","$PSScriptRoot/Bridge/Session.cs","$PSScriptRoot/Bridge/QuestSlots.cs","$PSScriptRoot/Bridge/DebugSession.cs","$PSScriptRoot/SessionTest.cs" -CompilerOptions '/nullable:enable','/nowarn:8600,8601,8602,8603,8604,8618,8625,0649'
[Svs.LuaHost.SessionTest]::Check($case.FullName)
