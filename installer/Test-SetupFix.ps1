#requires -Version 7.4
# Runs the official local SvS Fix wizard against an empty, temporary game fixture.
# Use Test-FixDownload.ps1 -Online to check the GitHub asset separately.
param([Parameter(Mandatory)][string]$File,[Parameter(Mandatory)][string]$Fix,[Parameter(Mandatory)][string]$Case)
$ErrorActionPreference='Stop'
if((Get-FileHash -LiteralPath $Fix).Hash -ne 'A7429CEC9A2B019AC90A9187832420EA58C77B1C8430FD57100C6AA37F8494E6') {throw 'Expected SvS Fix 1.0.0'}
$casePath=[IO.Directory]::CreateDirectory($Case).FullName
. "$PSScriptRoot/../fixtures/Test-GuiProfileSwitch.ps1" -Gui $File -Cli $File -Profiles $Case -Output $Case -Stand $Case -LoadHelpers
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class FixConsentTest {
    [DllImport("user32.dll")] private static extern bool PostMessage(IntPtr hwnd,uint msg,IntPtr wParam,IntPtr lParam);
    public static bool Decline(IntPtr dialog) { return PostMessage(dialog,0x111,(IntPtr)7,IntPtr.Zero); } // WM_COMMAND, IDNO
}
'@
function Find-Element($w,$key){
    $w.FindFirst([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::AutomationIdProperty,$key))
}
function Set-Field($w,$key,$value){
    $field=(Find-Element $w $key).GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern)
    $field.SetValue($value)
    if($field.Current.Value -ne $value){throw "Wrong $key"}
}
function Invoke-Control($w,$key){
    (Find-Element $w $key).GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
}
function Save-Shot($name){
    Start-Sleep -Milliseconds 350
    $null=Save-Window $setup.MainWindowHandle "$casePath/$name.png"
}
$temp=[IO.Directory]::CreateTempSubdirectory("studio-empty-game-").FullName
try{
    $game=Join-Path $temp 'TestGame'
    $meta=Join-Path $game 'neptunia-sisters-vs-sisters_Data/il2cpp_data/Metadata'
    $null=[IO.Directory]::CreateDirectory($meta)
    [IO.File]::WriteAllText("$meta/global-metadata.dat",'')
    [IO.File]::WriteAllText("$game/neptunia-sisters-vs-sisters.exe",'')
    $setup=Start-Process -WindowStyle Hidden -FilePath $File -PassThru
    $view=Get-AppWindow $setup
    Start-Sleep -Milliseconds 500
    Set-Field $view 'Root' (Join-Path $temp 'Editor')
    Set-Field $view 'Game' $game
    Save-Shot 'Fix-RU'
    if((Find-Element $view 'Go').Current.IsEnabled -or (Find-Element $view 'InstallFix').Current.Name -ne 'Установить SvS Fix с GitHub…'){throw 'Missing Russian Fix download'}
    Invoke-Control $view 'Language'
    Save-Shot 'Fix-EN'
    if((Find-Element $view 'InstallFix').Current.Name -ne 'Install SvS Fix from GitHub…'){throw 'Missing English Fix download'}
    'Both languages offered the download'
    Invoke-Control $view 'InstallFix'
    $where=[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::ProcessIdProperty,$setup.Id)
    $limit=[DateTime]::UtcNow.AddSeconds(12)
    do{
        Start-Sleep -Milliseconds 120
        $modal=[Windows.Automation.AutomationElement]::RootElement.FindAll([Windows.Automation.TreeScope]::Children,$where)|
            Where-Object {$_.Current.Name -eq 'Planeptune Studio · SvS Fix'} |Select-Object -First 1
        if(!$modal){$modal=$view.FindAll([Windows.Automation.TreeScope]::Children,$where)|Where-Object {$_.Current.Name -eq 'Planeptune Studio · SvS Fix'}|Select-Object -First 1}
        if([DateTime]::UtcNow -gt $limit){throw 'Consent window missing'}
    }until($modal)
    $null=Save-Window ([IntPtr]$modal.Current.NativeWindowHandle) "$casePath/Consent.png"
    if($modal.Current.ClassName -ne '#32770' -or $modal.Current.ProcessId -ne $setup.Id -or
       ![FixConsentTest]::Decline([IntPtr]$modal.Current.NativeWindowHandle)){throw 'Cannot decline Fix download'}
    Start-Sleep -Milliseconds 350
    if(!(Find-Element $view 'InstallFix').Current.IsEnabled -or (Test-Path -LiteralPath "$game/BepInEx")){throw 'Ignored refusal'}
    'Declining left the game fixture unchanged'
    # Keep the verified file locked through shell launch, matching the online workflow.
    $readLock=[IO.File]::OpenRead($Fix)
    if((Get-FileHash -InputStream $readLock).Hash -ne 'A7429CEC9A2B019AC90A9187832420EA58C77B1C8430FD57100C6AA37F8494E6') {throw 'Installer changed'}
    $wizard=Start-Process -WindowStyle Hidden -FilePath $Fix -WorkingDirectory (Split-Path $Fix -Parent) -PassThru
    $dialog=Get-AppWindow $wizard
    Set-Field $dialog 'Folder' $game
    Start-Sleep -Milliseconds 350
    $primary=Find-Element $dialog 'Primary'
    $picked=(Find-Element $dialog 'Folder').GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
    if($picked -cne $game -or !$primary.Current.IsEnabled -or $primary.Current.Name -notin 'Install','Установить' -or
       (Get-Item -LiteralPath "$picked/neptunia-sisters-vs-sisters.exe").Length -ne 0){throw 'Not a clean, isolated test fixture'}
    Invoke-Control $dialog 'Primary'
    $limit=[DateTime]::UtcNow.AddSeconds(90)
    do{
        Start-Sleep -Milliseconds 400
        if([DateTime]::UtcNow -gt $limit){throw 'SvS Fix timeout'}
    }until((Find-Element $dialog 'Primary').Current.IsEnabled)
    if((Find-Element $dialog 'Primary').Current.Name -notin 'Close','Закрыть'){throw (Find-Element $dialog 'Feedback').Current.Name}
    if((Get-FileHash -LiteralPath "$game/BepInEx/plugins/SvsFix/SvsFix.dll").Hash -ne 'CB1C9BB2DF6E8B1589337E39D31B3CFFB9576B6BE0E1D7CE5CE25E20FEB22632'){throw 'Plugin mismatch'}
    $null=$wizard.CloseMainWindow()
    if(!$wizard.WaitForExit(6000)){throw 'Fix wizard still running'}
    Invoke-Control $view 'Retry'
    Save-Shot 'Fix-Verified'
    if(!(Find-Element $view 'Go').Current.IsEnabled -or (Find-Element $view 'Fix').Current.Name -notmatch '1\.0\.0'){throw 'Not detected'}
    $download=Find-Element $view 'InstallFix'
    if($download -and !$download.Current.IsOffscreen){throw 'Downloader offered over installed Fix'}
    'Official installer completed in fixture. Studio accepted SvS Fix 1.0.0'
}finally{
    if($readLock){$readLock.Dispose()}
    foreach($app in $wizard,$setup){ if($app -and !$app.HasExited){[void]$app.CloseMainWindow();$null=$app.WaitForExit(5000)} }
    if([IO.Path]::GetDirectoryName($temp) -eq [IO.Path]::GetTempPath().TrimEnd('\') -and (Split-Path $temp -Leaf).StartsWith("studio-empty-game-") -and (!$wizard -or $wizard.HasExited)){
        Remove-Item -LiteralPath $temp -Recurse -Force
    }
}
