#requires -Version 7.4
param([string]$File,[string]$GamePath,[string]$Case,[switch]$Upgrade)
$ErrorActionPreference='Stop'
$casePath=[IO.Directory]::CreateDirectory($Case).FullName
$destination=Join-Path $casePath 'Studio'
. "$PSScriptRoot/../fixtures/Test-GuiProfileSwitch.ps1" -Gui $File -Cli $File -Profiles $Case -Output $Case -Stand $Case -LoadHelpers
function Control([string]$key){
    $view.FindFirst([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::AutomationIdProperty,$key))
}
function Fill([string]$key,[string]$text){
    (Control $key).GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).SetValue($text)
}
function Invoke-Control([string]$key){
    (Control $key).GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
}
function Shot([string]$name){
    Start-Sleep -Milliseconds 400
    $null=Save-Window $process.MainWindowHandle "$casePath/$name.png"
}
function Get-SetupState {
    $id=(Get-Content -LiteralPath "$destination/active-version.txt" -Raw).Split(',')[0]
    if($id -notmatch '^v-[a-f0-9]{16}$'){throw $id}
    return $id
}
$process=Start-Process -FilePath $File -PassThru
try{
    $view=Get-AppWindow $process
    Start-Sleep -Milliseconds 700
    if(!(Control 'Game')){throw "Not setup $($view.Current.Name)"}
    Fill 'Root' $destination
    $bad=[IO.Directory]::CreateDirectory("$casePath/NoFix").FullName
    [IO.File]::WriteAllText("$bad/neptunia-sisters-vs-sisters.exe",'')
    Fill 'Game' $bad
    if((Control 'Go').Current.IsEnabled){throw 'Accepted missing Fix'}
    if((Control 'InstallFix').Current.Name -ne 'Открыть SVS Fix от Frenodin на GitHub ↗'){throw 'Missing Russian Fix link'}
    Shot 'NoFix'
    Invoke-Control 'Language'
    Start-Sleep -Milliseconds 200
    if((Control 'InstallFix').Current.Name -ne "Open Frenodin’s SVS Fix on GitHub ↗"){throw 'Missing English Fix link'}
    Invoke-Control 'Language'
    Start-Sleep -Milliseconds 200
    "missing SvS Fix rejected"
    Fill 'Game' $GamePath
    Invoke-Control 'Retry'
    Shot 'Setup'
    if(!(Control 'Go').Current.IsEnabled){throw (Control 'Fix').Current.Name}
    $download=Control 'InstallFix'
    if($download -and !$download.Current.IsOffscreen){throw 'Downloader offered over installed Fix'}
    Invoke-Control 'Language'
    Shot 'English'
    Invoke-Control 'Language'
    Start-Sleep -Milliseconds 200
    if($Upgrade -and !(Control 'Go').Current.Name.Contains("Обновить")){throw 'Upgrade not offered'}
    Invoke-Control 'Go'
    $limit=[DateTime]::UtcNow.AddSeconds(150)
    do{
        Start-Sleep -Milliseconds 420
        if($process.HasExited){throw "exit $($process.ExitCode)"}
        $button=(Control 'Go').Current
        if($button.IsEnabled -and $button.Name -eq 'Открыть'){break}
        if($button.IsEnabled -or [DateTime]::UtcNow -gt $limit){throw "Install $((Control 'Result').Current.Name)"}
    }while($true)
    Shot 'Done'
    $id=Get-SetupState
    if(!(Test-Path -LiteralPath "$destination/$id/svs-lua.exe")){throw 'Missing Lua'}
    Write-Output "installed $destination/$id"
    $null=$process.CloseMainWindow()
}finally{
    if(!$process.HasExited){[void]$process.CloseMainWindow();if(!$process.WaitForExit(5000)){$process.Kill();$process.WaitForExit()}}
}
