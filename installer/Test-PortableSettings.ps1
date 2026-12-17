param([Parameter(Mandatory)][string]$Case,[switch]$Reproduce,[string]$Media)
$ErrorActionPreference='Stop'
$exe=(Get-Item -LiteralPath "$Case/Planeptune Studio/Planeptune Studio.exe").FullName
$config="$Case/Planeptune Studio/UserData/manager-settings.json"
if(Get-ChildItem Env:SVS_*){throw 'Unexpected overrides'}
if((Get-Content -LiteralPath $config -Encoding utf8 -Raw|ConvertFrom-Json).Projects -notlike "$Case/*" -and
   !(Get-Content -LiteralPath $config -Encoding utf8 -Raw|ConvertFrom-Json).Projects.StartsWith($Case+'\')){throw 'Separate fixture required'}
. "$PSScriptRoot/../fixtures/Test-GuiProfileSwitch.ps1" -Gui $exe -Cli $exe -Profiles $Case -Output $Case -Stand $Case -LoadHelpers
function ElementById($id) {
    $win.FindFirst([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::AutomationIdProperty,$id))
}
function WaitState($test,$reason){
    $deadline=[DateTime]::UtcNow.AddSeconds(12)
    do{
        $data=& $test
        if($data){return $data}
        Start-Sleep -Milliseconds 180
    }while([DateTime]::UtcNow -lt $deadline)
    throw $reason
}
function InvokeControl($id) {
    $control=WaitState {$c=ElementById $id;if($c -and $c.Current.IsEnabled){return $c}} $id
    $control.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
}
function FieldValue($id){
    (ElementById $id).GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern)
}
function FindCaption($caption){
    $win.FindFirst([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,$caption))
}
foreach($pass in 1,2){
    $app=Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe) -PassThru
    try{
        $win=Get-AppWindow $app
        InvokeControl 'OpenSettings'
        $null=WaitState { ElementById 'PathProfiles' } 'settings'
        $profilePath=(FieldValue 'PathProfiles').Current.Value
        "Custom profile folder in Workspace: $($profilePath.EndsWith('Workspace\Profiles'))"
        if($pass -eq 1){
            if($Reproduce){
                if(Test-Path -LiteralPath $profilePath){throw 'Missing path expected'}
                $before=(Get-FileHash -LiteralPath $config).Hash
                InvokeControl 'SettingsApply'
                $null=WaitState {FindCaption 'Укажите полный путь к существующей папке.'} 'no path error'
                if($before -ne (Get-FileHash -LiteralPath $config).Hash){throw 'unexpected commit'}
                $null=Save-Window $app.MainWindowHandle "$Case/Invalid.png"
                'Reproduced missing Profiles'
                InvokeControl 'SettingsCancel'
                return
            }
            $newExport=Join-Path $Case 'Другой экспорт'
            $null=New-Item -ItemType Directory -Path $newExport
            (FieldValue 'PathExport').SetValue($newExport)
            if($Media){
                (FieldValue 'PathMedia').SetValue($newExport)
                InvokeControl 'SettingsApply'
                $null=WaitState {FindCaption 'В выбранной папке отсутствует ffmpeg.exe.'} 'no media error'
                (FieldValue 'PathMedia').SetValue($Media)
                InvokeControl 'CheckMedia'
                $null=WaitState {FindCaption 'Путь проверен'} 'no media confirmation'
                $null=Save-Window $app.MainWindowHandle "$Case/Media.png"
            }
            InvokeControl 'SettingsApply'
            $null=WaitState {(Get-Content -LiteralPath $config -Encoding utf8 -Raw|ConvertFrom-Json).Export -eq $newExport} 'did not save'
            'Settings saved'
        }else{
            if((FieldValue 'PathExport').Current.Value -ne $newExport){throw 'Export missing'}
            if($Media -and (FieldValue 'PathMedia').Current.Value -ne $Media){throw 'Media missing'}
            $null=Save-Window $app.MainWindowHandle "$Case/Restart.png"
            InvokeControl 'SettingsCancel'
            'Settings persisted'
        }
    }finally{
        if(!$app.HasExited){[void]$app.CloseMainWindow();if(!$app.WaitForExit(6000)){$app.Kill();$app.WaitForExit()}}
    }
}
