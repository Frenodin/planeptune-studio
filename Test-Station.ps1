param([string]$Root=$PSScriptRoot)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName PresentationCore
$issues=@()
foreach($name in 'Planeptune Studio.exe','svs-mod-manager.exe','SceneGpu.dll','EditorRuntime/python.exe','Editor/StudioHeroes.dll'){
    if(!(Test-Path -LiteralPath (Join-Path $Root $name) -PathType Leaf)){$issues+=$name}
}
$devices=@()
try{$devices=@(Get-CimInstance Win32_VideoController -ErrorAction Stop|Select-Object Name,DriverVersion)}catch{}
[ordered]@{
    OS=[Environment]::OSVersion.Version.ToString()
    x64=[Environment]::Is64BitOperatingSystem
    logicalProcessors=[Environment]::ProcessorCount
    wpfTier=([Windows.Media.RenderCapability]::Tier -shr 16)
    gpu=$devices
    missing=$issues
}|ConvertTo-Json -Depth 4
if($issues.Count){throw 'Missing components'}
