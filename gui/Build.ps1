#requires -Version 7.4
param([string]$Output = (Join-Path $PSScriptRoot 'bin'), [string]$CliPath, [string]$PythonPath, [string]$Cxx="clang++.exe", [switch]$TestAssembly, [switch]$Deterministic)

$ErrorActionPreference = 'Stop'
# EditorText indexes Russian strings on startup. Catch duplicate entries before publishing a broken executable.
$labels = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
$keys = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
foreach ($line in Get-Content -LiteralPath (Join-Path $PSScriptRoot 'EditorStrings.tsv') -Encoding utf8) {
    if (!$line) { continue }
    $cells = $line.Split("`t")
    if ($cells.Length -ne 3 -or !$keys.Add($cells[0]) -or !$labels.Add($cells[1].Replace('\n',"`n"))) {
        throw "Некорректная или повторная строка EditorStrings.tsv — $line"
    }
}
$framework = Join-Path $env:SystemRoot 'Microsoft.NET/Framework64/v4.0.30319'
$compiler = Join-Path $framework 'csc.exe'

$outDir = [IO.Directory]::CreateDirectory($Output).FullName
$exe = Join-Path $outDir 'Planeptune Studio.exe'
$cli = Join-Path $outDir 'svs-mod-manager.exe'
$tag = [Guid]::NewGuid().ToString('N')
$stage = [IO.Directory]::CreateDirectory((Join-Path $outDir ".svs-build-$tag")).FullName
$manifest = Join-Path $stage 'app.manifest'
$built = Join-Path $stage 'SVS Mod Manager.exe'
$cliCopy = Join-Path $stage 'svs-mod-manager.exe'
try {
    if (!$PythonPath -or !$CliPath) {throw "Run Build.ps1 at the repository root."}
    $release = (Get-Item -LiteralPath $CliPath).FullName
    $version = & $release --version
    if ($LASTEXITCODE -or $version -cne 'svs-mod-manager 0.10.0') { throw 'Для этого окна требуется CLI версии 0.10.0.' }
    $cliHash = (Get-FileHash -LiteralPath $release -Algorithm SHA256).Hash
    @'
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <assemblyIdentity name="SVS.ModManager" version="0.2.0.1" processorArchitecture="amd64" type="win32" />
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">
    <security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false" /></requestedPrivileges></security>
  </trustInfo>
  <application xmlns="urn:schemas-microsoft-com:asm.v3">
    <windowsSettings>
      <longPathAware xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">true</longPathAware>
      <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true/pm</dpiAware>
      <dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2, PerMonitor</dpiAwareness>
    </windowsSettings>
  </application>
</assembly>
'@ | Set-Content -LiteralPath $manifest -Encoding utf8
    & $PythonPath -B -X utf8 (Join-Path $PSScriptRoot '../lua/example_library.py') "$stage/LuaExamples.json"
    if ($LASTEXITCODE) {throw 'Failed to build SDK examples'}
    $argsCsc = @('/nologo','/target:winexe','/platform:x64','/optimize+','/codepage:65001',
                 "/out:$built","/win32manifest:$manifest","/win32icon:$(Join-Path $PSScriptRoot 'Assets/Planeptune.ico')",
                 "/resource:$(Join-Path $PSScriptRoot 'Assets/Planeptune.png'),Planeptune.png",
                 "/resource:$(Join-Path $PSScriptRoot 'MainWindow.xaml'),MainWindow.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'FirstMod.xaml'),FirstMod.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'FirstSteps.xaml'),FirstSteps.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'PracticeProject.xaml'),PracticeProject.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'CourseLab.xaml'),CourseLab.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'IssueReport.xaml'),IssueReport.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'SettingsPage.xaml'),SettingsPage.xaml",
        "/resource:$(Join-Path $PSScriptRoot 'CrossGame.xaml'),CrossGame.xaml",
        "/resource:$(Join-Path $PSScriptRoot 'TexturePreview.xaml'),TexturePreview.xaml",
        "/resource:$(Join-Path $PSScriptRoot 'ImportItems.xaml'),ImportItems.xaml",
        "/resource:$(Join-Path $PSScriptRoot 'ImportData.xaml'),ImportData.xaml",
        "/resource:$(Join-Path $PSScriptRoot 'ImportPackage.xaml'),ImportPackage.xaml",
        "/resource:$(Join-Path $PSScriptRoot 'ImportCurves.xaml'),ImportCurves.xaml",
        "/resource:$(Join-Path $PSScriptRoot 'ImportLinks.xaml'),ImportLinks.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'ModsPage.xaml'),ModsPage.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'StudioTheme.xaml'),StudioTheme.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'EditorWindow.xaml'),EditorWindow.xaml",
                 "/resource:$(Join-Path $PSScriptRoot '../lua/SDK/Guide.json'),LuaGuide.json",
                 "/resource:$stage/LuaExamples.json,LuaExamples.json",
                 "/resource:$(Join-Path $PSScriptRoot 'AssetBrowser.xaml'),AssetBrowser.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'ModLibrary.xaml'),ModLibrary.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'NativeRecord.xaml'),NativeRecord.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'SkillWindow.xaml'),SkillWindow.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'SkillBattle.xaml'),SkillBattle.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'QuestScene.xaml'),QuestScene.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'QuestAudit.xaml'),QuestAudit.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'ConditionWindow.xaml'),ConditionWindow.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'ModelWindow.xaml'),ModelWindow.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'DeveloperRoom.xaml'),DeveloperRoom.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'HeroWizard.xaml'),HeroWizard.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'RecordWindow.xaml'),RecordWindow.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'TableExchange.xaml'),TableExchange.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'ProjectHub.xaml'),ProjectHub.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'ProjectRelink.xaml'),ProjectRelink.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'StoryBoard.xaml'),StoryBoard.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'MediaBrowser.xaml'),MediaBrowser.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'ScenePlacement.xaml'),ScenePlacement.xaml",
                 "/resource:$(Join-Path $PSScriptRoot 'EditorStrings.tsv'),EditorStrings.tsv")
    foreach ($assembly in 'WPF/PresentationFramework.dll','WPF/PresentationCore.dll','WPF/WindowsBase.dll',
                           'System.Xaml.dll','System.IO.Compression.dll','System.Web.Extensions.dll','System.dll','System.Core.dll','System.Xml.dll','System.Windows.Forms.dll','System.Drawing.dll') {
        $argsCsc += "/reference:$(Join-Path $framework $assembly)"
    }
    $sources = 'Program.cs','StudioTheme.cs','StudioDisplays.cs','../installer/FixRequirement.cs','EditActions.cs','GameEditor.cs','EditorRuntime.cs','ModLibrary.cs','ItemCards.cs','QuestCards.cs','QuestAudit.cs','QuestConditions.cs','DialogueWindow.cs','DialogueLayout.cs','SceneCommands.cs','SkillCards.cs','SkillBattle.cs','ModelPreview.cs','ModelSourceParts.cs','ModelMaterials.cs','MaterialLayers.cs','ModelFitting.cs','ModelAnimation.cs','ImportPlayback.cs','AnimationSampler.cs','DeveloperRoom.cs','EnemyForm.cs','EditorText.cs','EncounterRoster.cs','LoadTrial.cs','LocationControls.cs','EncounterConditions.cs','ScenePlacement.cs','SceneObjects.cs','SceneActors.cs','SceneSearch.cs' |
        ForEach-Object { Join-Path $PSScriptRoot $_ }
    $sources += Join-Path $PSScriptRoot '../StudioVersion.cs'
    $sources += Join-Path $PSScriptRoot 'SettingsPage.cs'
    $sources += Join-Path $PSScriptRoot 'FixConfig.cs'
    $sources += Join-Path $PSScriptRoot 'FixOptions.cs'
    $sources += Join-Path $PSScriptRoot 'LibraryTransfer.cs'
    $sources += Join-Path $PSScriptRoot 'CrossGame.cs'
    $sources += Join-Path $PSScriptRoot 'ImportVita.cs'
    $sources += Join-Path $PSScriptRoot 'TexturePreview.cs'
    $sources += Join-Path $PSScriptRoot 'VersionView.cs'
    $sources += Join-Path $PSScriptRoot 'PerformancePage.cs'
    $sources += Join-Path $PSScriptRoot 'GraphicsTuning.cs'
    $sources += Join-Path $PSScriptRoot 'ModDisplay.cs'
    $sources += Join-Path $PSScriptRoot 'ModDelta.cs'
    $sources += Join-Path $PSScriptRoot 'ModsPage.cs'
    $sources += Join-Path $PSScriptRoot 'DetailScene.cs'
    $sources += Join-Path $PSScriptRoot 'SceneGpu.cs'
    $clang=$Cxx
    $gpu=Join-Path $stage 'SceneGpu.dll'
    & $clang -std=c++17 -O2 -shared -static -fno-exceptions -fno-rtti (Join-Path $PSScriptRoot 'SceneGpu.cpp') -o $gpu -ld3d9 -ld3d11 -ld3dcompiler_47 '-Wl,--no-insert-timestamp'
    if ($LASTEXITCODE) {throw 'SceneGpu.dll'}
    $sources += Join-Path $PSScriptRoot 'DetailBrowser.cs'
    $sources += Join-Path $PSScriptRoot 'SceneComponents.cs'
    $sources += Join-Path $PSScriptRoot 'SceneHierarchy.cs'
    $sources += Join-Path $PSScriptRoot 'SceneNavigation.cs'
    $sources += Join-Path $PSScriptRoot 'CameraRoutes.cs'
    $sources += Join-Path $PSScriptRoot 'SceneEdits.cs'
    $sources += Join-Path $PSScriptRoot 'SceneGizmo.cs'
    $sources += Join-Path $PSScriptRoot 'TransformTools.cs'
    $sources += Join-Path $PSScriptRoot 'SceneSnapping.cs'
    $sources += Join-Path $PSScriptRoot 'MapExport.cs'
    $sources += Join-Path $PSScriptRoot 'MapInstances.cs'
    $sources += Join-Path $PSScriptRoot 'MapBrush.cs'
    $sources += Join-Path $PSScriptRoot 'MapChests.cs'
    $sources += Join-Path $PSScriptRoot 'MapVolumes.cs'
    $sources += Join-Path $PSScriptRoot 'MapLighting.cs'
    $sources += Join-Path $PSScriptRoot 'VoicePreview.cs'
    $sources += Join-Path $PSScriptRoot 'MediaBrowser.cs'
    $sources += Join-Path $PSScriptRoot 'StoryBoard.cs'
    $sources += Join-Path $PSScriptRoot 'ProjectHub.cs'
    $sources += Join-Path $PSScriptRoot 'ProjectRelink.cs'
    $sources += Join-Path $PSScriptRoot 'ProjectIds.cs'
    $sources += Join-Path $PSScriptRoot 'ProjectGroups.cs'
    $sources += Join-Path $PSScriptRoot 'ProjectTemplates.cs'
    $sources += Join-Path $PSScriptRoot 'ProjectVersions.cs'
    $sources += Join-Path $PSScriptRoot 'Autosave.cs'
    $sources += Join-Path $PSScriptRoot 'Records.cs'
    $sources += Join-Path $PSScriptRoot 'TableExchange.cs'
    $sources += Join-Path $PSScriptRoot 'HeroWizard.cs'
    $sources += Join-Path $PSScriptRoot 'HeroForms.cs'
    $sources += Join-Path $PSScriptRoot 'HeroBlender.cs'
    $sources += Join-Path $PSScriptRoot 'HeroMedia.cs'
    $sources += Join-Path $PSScriptRoot 'HeroLips.cs'
    $sources += Join-Path $PSScriptRoot 'MapAreas.cs'
    $sources += Join-Path $PSScriptRoot '../editor/MapTransforms/Region.cs'
    $sources += Join-Path $PSScriptRoot 'MapGroups.cs'
    $sources += Join-Path $PSScriptRoot 'MapPhysics.cs'
    $sources += Join-Path $PSScriptRoot 'MapRoutes.cs'
    $sources += Join-Path $PSScriptRoot 'MapLinks.cs'
    $sources += Join-Path $PSScriptRoot 'SceneSymbols.cs'
    $sources += Join-Path $PSScriptRoot 'WorldObjects.cs'
    $sources += Join-Path $PSScriptRoot 'WorldNavigation.cs'
    $sources += Join-Path $PSScriptRoot 'WorldMechanisms.cs'
    $sources += Join-Path $PSScriptRoot 'WorldEvents.cs'
    $sources += Join-Path $PSScriptRoot 'WorldPass.cs'
    $sources += Join-Path $PSScriptRoot 'WorldNature.cs'
    $sources += Join-Path $PSScriptRoot 'WorldSky.cs'
    $sources += Join-Path $PSScriptRoot 'ImportSets.cs'
    $sources += Join-Path $PSScriptRoot 'CrossFitting.cs'
    $sources += Join-Path $PSScriptRoot 'ModelLook.cs'
    $sources += Join-Path $PSScriptRoot 'ModelHead.cs'
    $sources += Join-Path $PSScriptRoot 'ModelTransition.cs'
    $sources += Join-Path $PSScriptRoot 'ModelCombatForms.cs'
    $sources += Join-Path $PSScriptRoot '../editor/Looks/Transition.cs'
    $sources += Join-Path $PSScriptRoot '../editor/Looks/HeadPaint.cs'
    $sources += Join-Path $PSScriptRoot 'ModelKit.cs'
    $sources += Join-Path $PSScriptRoot 'ModelGlow.cs'
    $sources += Join-Path $PSScriptRoot 'ProcessorLibrary.cs'
    $sources += Join-Path $PSScriptRoot '../editor/Looks/Prism.cs'
    $sources += Join-Path $PSScriptRoot 'ImportCategories.cs'
    $sources += Join-Path $PSScriptRoot 'ImportBrowser.cs'
    $sources += Join-Path $PSScriptRoot 'ImportLinks.cs'
    $sources += Join-Path $PSScriptRoot 'ImportImages.cs'
    $sources += Join-Path $PSScriptRoot 'ImportItems.cs'
    $sources += Join-Path $PSScriptRoot 'ImportMedia.cs'
    $sources += Join-Path $PSScriptRoot 'ImportMediaLinks.cs'
    $sources += Join-Path $PSScriptRoot 'ImportData.cs'
    $sources += Join-Path $PSScriptRoot 'ImportPackage.cs'
    $sources += Join-Path $PSScriptRoot 'ImportCurves.cs'
    $sources += Join-Path $PSScriptRoot 'ImportSpine.cs'
    $sources += Join-Path $PSScriptRoot 'CatalogExtensions.cs'
    $sources += Join-Path $PSScriptRoot 'EditorModules.cs'
    $sources += Join-Path $PSScriptRoot '../SDK/Extensions/StudioExtension.cs'
    $sources += Join-Path $PSScriptRoot 'ProfileSaves.cs'
    $sources += Join-Path $PSScriptRoot 'RollbackReview.cs'
    $sources += Join-Path $PSScriptRoot 'DiskSpace.cs'
    $sources += Join-Path $PSScriptRoot 'SaveImpact.cs'
    $sources += Join-Path $PSScriptRoot 'Installations.cs'
    $sources += Join-Path $PSScriptRoot 'ModCollection.cs'
    $sources += Join-Path $PSScriptRoot 'ModSnapshots.cs'
    $sources += Join-Path $PSScriptRoot 'PortableModList.cs'
    $sources += Join-Path $PSScriptRoot 'ProfileModSettings.cs'
    $sources += Join-Path $PSScriptRoot 'ModDependencies.cs'
    $sources += Join-Path $PSScriptRoot 'ModImportQueue.cs'
    $sources += Join-Path $PSScriptRoot 'ModDiagnosis.cs'
    $sources += Join-Path $PSScriptRoot 'ModTrust.cs'
    $sources += Join-Path $PSScriptRoot 'ModGraph.cs'
    $sources += Join-Path $PSScriptRoot 'ModCard.cs'
    $sources += Join-Path $PSScriptRoot 'StudioMonitor.cs'
    $sources += Join-Path $PSScriptRoot 'StudioTiming.cs'
    $sources += Join-Path $PSScriptRoot '../lua/Worker.cs'
    $sources += Join-Path $PSScriptRoot '../lua/StandWire.cs'
    $sources += Join-Path $PSScriptRoot 'ScriptConsole.cs'
    $sources += Join-Path $PSScriptRoot 'ScriptDebugger.cs'
    $sources += Join-Path $PSScriptRoot 'ScriptEditor.cs'
    $sources += Join-Path $PSScriptRoot 'LuaProfile.cs'
    $sources += Join-Path $PSScriptRoot 'ScriptProfileView.cs'
    $sources += Join-Path $PSScriptRoot 'ScriptGuide.cs'
    $sources += Join-Path $PSScriptRoot 'ScriptExamples.cs'
    $sources += Join-Path $PSScriptRoot 'CrossBones.cs'
    $sources += Join-Path $PSScriptRoot 'CrossMoves.cs'
    $sources += Join-Path $PSScriptRoot 'ScriptView.cs'
    $sources += Join-Path $PSScriptRoot 'ScriptExchange.cs'
    $sources += Join-Path $PSScriptRoot 'ScriptGraph.cs'
    $sources += Join-Path $PSScriptRoot 'WorldGpu.cs'
    $sources += Join-Path $PSScriptRoot 'PreviewCache.cs'
    $sources += Join-Path $PSScriptRoot 'ResourceIndex.cs'
    $sources += Join-Path $PSScriptRoot 'StudioGuide.cs'
    $sources += Join-Path $PSScriptRoot 'FirstSteps.cs'
    $sources += Join-Path $PSScriptRoot 'PracticeProject.cs'
    $sources += Join-Path $PSScriptRoot 'CourseLabs.cs'
    $sources += Join-Path $PSScriptRoot 'FirstMod.cs'
    $sources += Join-Path $PSScriptRoot 'IssueReport.cs'
    $sources += Join-Path $PSScriptRoot 'SupportBundle.cs'
    $sources += Join-Path $PSScriptRoot 'Hotkeys.cs'
    $sources += Join-Path $PSScriptRoot 'CompareView.cs'
    $sources += Join-Path $PSScriptRoot 'GlobalSearch.cs'
    $sources += Join-Path $PSScriptRoot 'Collections.cs'
    $sources += Join-Path $PSScriptRoot 'RowActions.cs'
    $sources += Join-Path $PSScriptRoot 'SceneDrag.cs'
    $sources += Join-Path $PSScriptRoot 'AssetBrowser.cs'
    $sources += Join-Path $PSScriptRoot 'RecordTabs.cs'
    $sources += Join-Path $PSScriptRoot 'DockPane.cs'
    $sources += Join-Path $PSScriptRoot 'ScenarioExchange.cs'
    $sources += Join-Path $PSScriptRoot 'RuleGraph.cs'
    $sources += Join-Path $PSScriptRoot 'Mechanics.cs'
    $sources += Join-Path $PSScriptRoot 'EncounterBalance.cs'
    $sources += Join-Path $PSScriptRoot 'EncounterEffects.cs'
    $sources += Join-Path $PSScriptRoot 'HeroGrowth.cs'
    $sources += Join-Path $PSScriptRoot '../editor/Package/DamageFormula.cs'
    $sources += Join-Path $PSScriptRoot '../editor/Package/BattleRule.cs'
    $sources += Join-Path $PSScriptRoot 'BlenderExchange.cs'
    $sources += Join-Path $PSScriptRoot 'HeroCombat.cs'
    $sources += Join-Path $PSScriptRoot 'HeroCycle.cs'
    $sources += Join-Path $PSScriptRoot 'HeroTimeline.cs'
    $sources += Join-Path $PSScriptRoot 'HeroSkeleton.cs'
    $sources += Join-Path $PSScriptRoot 'WeightBrush.cs'
    $sources += Join-Path $PSScriptRoot 'NativeClip.cs'
    $sources += Join-Path $PSScriptRoot 'HeroPalette.cs'
    $sources += Join-Path $PSScriptRoot '../editor/Heroes/VoiceEnvelope.cs'
    $sources += Join-Path $PSScriptRoot '../editor/Heroes/FormRoutes.cs'
    $sources += Join-Path $PSScriptRoot 'WorldPlay.cs'
    $argsCsc += '/define:STUDIO_PREVIEW'
    $sources += Join-Path $PSScriptRoot '../editor/World/Navigation.cs'
    $sources += Join-Path $PSScriptRoot 'WorldPatrol.cs'
    $sources += Join-Path $PSScriptRoot 'ScenePlayer.cs'
    $sources += Join-Path $PSScriptRoot 'SceneCoverage.cs'
    $sources += Join-Path $PSScriptRoot 'StoryStage.cs'
    $sources += Join-Path $PSScriptRoot 'StoryCamera.cs'
    $sources += Join-Path $PSScriptRoot 'StoryVariables.cs'
    $sources += Join-Path $PSScriptRoot 'WorldLibrary.cs'
    $sources += Join-Path $PSScriptRoot 'SceneLabels.cs'
    if ($Deterministic) {
        & "$PSScriptRoot/../tools/Compile-Desktop.ps1" -ArgumentsCsc $argsCsc -Sources $sources
    } else {
        & $compiler @argsCsc @sources
    }
    if ($LASTEXITCODE) {throw "Компиляция WPF завершилась с кодом $LASTEXITCODE."}
    if ($TestAssembly) {
        $testExe = Join-Path $outDir 'Studio.Tests.exe'
        [IO.File]::Move($built, $testExe, $true)
        Write-Output $testExe
        return
    }
    if (!(Test-Path -LiteralPath $cli) -or (Get-FileHash -LiteralPath $cli -Algorithm SHA256).Hash -ne $cliHash) {
        if ($release -ne $cliCopy) { [IO.File]::Copy($release, $cliCopy) }
        if ((Get-FileHash -LiteralPath $cliCopy -Algorithm SHA256).Hash -ne $cliHash) {
            throw 'Копия CLI отличается от источника.'
        }
        [IO.File]::Move($cliCopy, $cli, $true)
    }
    $runtimeGpu = Join-Path $outDir "SceneGpu.dll"
    if (-not [IO.File]::Exists($runtimeGpu) -or
        (Get-FileHash -LiteralPath $gpu).Hash -ne (Get-FileHash -LiteralPath $runtimeGpu).Hash) {
        [IO.File]::Move($gpu, $runtimeGpu, $true)
    }
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Studio.exe.config') -Destination (Join-Path $outDir 'Planeptune Studio.exe.config') -Force
    [IO.File]::Move($built, $exe, $true)

    Write-Output $exe
} finally {
    foreach ($temporary in (Join-Path $stage "SceneGpu.dll"),$manifest,$built,$cliCopy,(Join-Path $stage 'LuaExamples.json'),(Join-Path $stage 'Rust-tests.txt')) { [IO.File]::Delete($temporary) }
    [IO.Directory]::Delete($stage)
}
