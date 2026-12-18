#requires -Version 7.4
# Runs the official local SvS Fix wizard against an empty, temporary game fixture.
# The release link is user-initiated. This smoke test stays offline.
param([Parameter(Mandatory)][string]$File,[Parameter(Mandatory)][string]$Fix,[Parameter(Mandatory)][string]$Case)
$ErrorActionPreference='Stop'
if((Get-FileHash -LiteralPath $Fix).Hash -ne '9E32AD0955E8094082F81758EF82766D0087DF23E3B1CC6E9E9C208AABFA222C') {throw 'Expected SVS Fix Setup 1.0.1'}
$casePath=[IO.Directory]::CreateDirectory($Case).FullName
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
function Get-AppWindow($app){
    $limit=[DateTime]::UtcNow.AddSeconds(25)
    do{
        Start-Sleep -Milliseconds 150
        $app.Refresh()
        if($app.HasExited -or [DateTime]::UtcNow -gt $limit){throw "Missing window for $($app.Id)"}
    }while($app.MainWindowHandle -eq [IntPtr]::Zero)
    [Windows.Automation.AutomationElement]::FromHandle($app.MainWindowHandle)
}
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
function Save-Check($name){
    Start-Sleep -Milliseconds 350
    $report=foreach($key in 'Intro','Fix','InstallFix','Go'){
        $field=Find-Element $view $key
        if($field){"$key $($field.Current.Name)"}
    }
    $report|Set-Content -LiteralPath "$casePath/$name.txt" -Encoding utf8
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
    foreach($lang in 'RU','EN'){
        Save-Check "Fix-$lang"
        if((Find-Element $view 'Go').Current.IsEnabled -or (Find-Element $view 'InstallFix').Current.Name -notlike '*Frenodin*GitHub*' -or
           (Find-Element $view 'Intro').Current.Name -notlike '*SVS-Fix-1.0.1-Setup-x64.exe*'){throw "Missing $lang setup guidance"}
        if($lang -eq 'RU'){Invoke-Control $view 'Language'}
    }
    if(Test-Path "$game/BepInEx"){throw 'Unexpected installation'}
    $readLock=[IO.File]::OpenRead($Fix)
    if((Get-FileHash -InputStream $readLock).Hash -ne '9E32AD0955E8094082F81758EF82766D0087DF23E3B1CC6E9E9C208AABFA222C'){throw 'Installer changed'}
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
    Save-Check 'Fix-Verified'
    if(!(Find-Element $view 'Go').Current.IsEnabled -or (Find-Element $view 'Fix').Current.Name -notmatch '1\.0\.0'){throw 'Not detected'}
    $download=Find-Element $view 'InstallFix'
    if($download -and !$download.Current.IsOffscreen){throw 'Setup link offered over installed Fix'}
    'Official installer completed in fixture. Studio accepted SvS Fix 1.0.0'
}finally{
    if($readLock){$readLock.Dispose()}
    foreach($app in $wizard,$setup){ if($app -and !$app.HasExited){[void]$app.CloseMainWindow();$null=$app.WaitForExit(5000)} }
    if([IO.Path]::GetDirectoryName($temp) -eq [IO.Path]::GetTempPath().TrimEnd('\') -and (Split-Path $temp -Leaf).StartsWith("studio-empty-game-") -and (!$wizard -or $wizard.HasExited)){
        Remove-Item -LiteralPath $temp -Recurse -Force
    }
}
