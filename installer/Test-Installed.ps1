param([string]$Case,[switch]$EmptyProjects,[switch]$PortableStartup,[switch]$DirectZip,[switch]$CheckTransfer)
$ErrorActionPreference='Stop'
if($CheckTransfer -and !$DirectZip){throw 'Transfer requires DirectZip'}
if($DirectZip){
    if($PortableStartup -or (Get-ChildItem Env:SVS_*)){throw 'Unexpected portable overrides'}
    $exe=(Get-Item "$Case/Planeptune Studio/Planeptune Studio.exe").FullName
}elseif($PortableStartup){
    $exe=(Get-Item "$Case/Planeptune Studio/Planeptune Studio.exe").FullName
    $env:SVS_STUDIO_INSTALL_DATA="$Case/UserData"
    $env:SVS_EDITOR_LANGUAGE_FILE="$Case/UserData/editor-language.txt"
}else{
    $rootDir=(Get-Item "$Case/Studio").FullName
    $id=(Get-Content "$rootDir/active-version.txt" -Raw).Split(',')[0]
    $exe=(Get-Item "$rootDir/$id/Planeptune Studio.exe").FullName
}
. "$PSScriptRoot/../fixtures/Test-GuiProfileSwitch.ps1" -Gui $exe -Cli $exe -Profiles $Case -Output $Case -Stand $Case -LoadHelpers
function Find-Element($w,$name){
    $w.FindFirst([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::AutomationIdProperty,$name))
}
function Wait-Result($read,[int]$seconds){
    $limit=[DateTime]::UtcNow.AddSeconds($seconds)
    do{
        $data=& $read
        if($data){return $data}
        Start-Sleep -Milliseconds 400
    }while([DateTime]::UtcNow -lt $limit)
    throw 'timeout'
}
if(Get-Process -Name 'Planeptune Studio' -ErrorAction SilentlyContinue|Where-Object Path -eq $exe){throw 'Already running'}
if($PortableStartup -or $DirectZip){
    $app=Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe) -PassThru
}else{
    $p=Start-Process -FilePath "$rootDir/Planeptune Studio.exe" -PassThru
    if(!$p.WaitForExit(20000) -or $p.ExitCode){throw 'Launcher'}
    $app=Wait-Result {Get-Process -Name 'Planeptune Studio' -ErrorAction SilentlyContinue|Where-Object Path -eq $exe} 30
}
try{
    $window=Get-AppWindow $app
    if($window.Current.AutomationId -eq 'FirstMod'){
        $wizardHandle=$app.MainWindowHandle
        $skip=Wait-Result {Find-Element $window 'Skip'} 12
        $skip.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
        $null=Wait-Result {
            $app.Refresh()
            $app.MainWindowHandle -ne [IntPtr]::Zero -and $app.MainWindowHandle -ne $wizardHandle
        } 20
        $window=Get-AppWindow $app
        'First mod skipped'
    }
    $button=Wait-Result {Find-Element $window 'GameEditorButton'} 12
    $null=Save-Window $app.MainWindowHandle "$Case/Installed.png"
    if($PortableStartup -or $DirectZip){'Manager ready';if(!$CheckTransfer){return}}
    $button.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
    $pidFilter=[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::ProcessIdProperty,$app.Id)
    $ed=Wait-Result {
        foreach($win in [Windows.Automation.AutomationElement]::RootElement.FindAll([Windows.Automation.TreeScope]::Children,$pidFilter)){
            $node=Find-Element $win 'CatalogCount'
            while($node){
                if($node.Current.ControlType -eq [Windows.Automation.ControlType]::Window -and $node.Current.NativeWindowHandle -ne $window.Current.NativeWindowHandle){return $node}
                $node=[Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($node)
            }
        }
    } 40
    $count=Wait-Result {
        $n=(Find-Element $ed 'CatalogCount').Current.Name
        if($n -match '^\d{4,}$'){return $n}
        $status=(Find-Element $ed 'EditorStatus').Current.Name
        if($status -match "Error|ошибка|Traceback|Exception|failed|find the file"){throw $status}
    } 360
    "Catalog $count"
    if($EmptyProjects){
        (Find-Element $ed 'OpenProject').GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
        $picker=Wait-Result {$entry=Find-Element $ed 'ProjectFile';if($entry -and !$entry.Current.IsOffscreen){return $entry}} 10
        $value=$picker.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
        if($value){throw "Unexpected project $value"}
        $null=Save-Window ([IntPtr]$ed.Current.NativeWindowHandle) "$Case/Projects.png"
        (Find-Element $ed 'ClosePicker').GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
        'Empty project picker OK'
    }
    (Find-Element $ed 'ScriptsTab').GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Select()
    $null=Wait-Result {(Find-Element $ed 'ScriptStatus').Current.Name -match 'Синтаксис|Syntax OK'} 12
    if($CheckTransfer){
        $box=Find-Element $ed 'ScriptRecent'
        $list=$box.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern)
        $list.Expand()
        $name=[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,'local.river')
        $item=Wait-Result {$box.FindFirst([Windows.Automation.TreeScope]::Descendants,$name)} 15
        $item.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Select()
        if($list.Current.ExpandCollapseState -ne 'Collapsed'){$list.Collapse()}
        $null=Wait-Result {(Find-Element $ed 'ScriptId').GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value -eq 'local.river'} 12
        $body=(Find-Element $ed 'ScriptCode').GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
        if(!$body.Contains('-- local-transfer-only')){throw 'Wrong project folder'}
        $null=Wait-Result {(Find-Element $ed 'ScriptStatus').Current.Name -match 'Синтаксис|Syntax OK'} 12
        'Transferred local.river OK'
        return
    }
    (Find-Element $ed 'ScriptRun').GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
    $null=Wait-Result {(Find-Element $ed 'ScriptStatus').Current.Name -match 'Выполнено|Finished'} 12
    Start-Sleep -Milliseconds 400
    $null=Save-Window ([IntPtr]$ed.Current.NativeWindowHandle) "$Case/InstalledLua.png"
    "Installed Lua OK"
}finally{
    if($ed){$null=Save-Window ([IntPtr]$ed.Current.NativeWindowHandle) "$Case/Editor.png";$ed.GetCurrentPattern([Windows.Automation.WindowPattern]::Pattern).Close()}
    if(!$app.HasExited){[void]$app.CloseMainWindow();if(!$app.WaitForExit(6000)){$app.Kill();$app.WaitForExit()}}
}
