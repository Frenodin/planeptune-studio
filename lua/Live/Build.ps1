param([string]$Client,[string]$Output)
$ErrorActionPreference='Stop'
$tools=(Get-Item "$PSScriptRoot/../../..").FullName
$stage=[IO.Directory]::CreateDirectory((Join-Path $Output 'LiveObserver')).FullName
function Replace-Anchor($text,$needle,$insert){
    if(!$text.Contains($needle)){throw "Missing anchor $needle"}
    return $text.Replace($needle,$insert)
}
foreach($file in 'RouteAudit.cs','MovementTrace.cs','DialogueAudit.cs','QuestProgressAudit.cs','QuestBattleAudit.cs','BattleActorAudit.cs','BattleAiAudit.cs','Creature72/CreatureAudit.cs','Creature72/RoomEntryAudit.cs','ModManager/editor/SkillBattleAudit.cs','ModManager/editor/RebirthAudit.cs','ModManager/editor/CrowdAudit.cs'){
    $src=[IO.File]::ReadAllText("$tools/$file")
    if($file -eq 'DialogueAudit.cs'){
        $src=Replace-Anchor $src 'if(error==null)ReleasePlacementText();' 'if(error==null && (Case!="transition" || Environment.GetEnvironmentVariable("SVS_LIVE_RELEASE")=="1"))ReleasePlacementText();'
        $src=Replace-Anchor $src '        probe = Assembly.Load' '        if(Case=="transition")TraceTransition();
        if(Case=="forest" || Case=="lookout")AddComponent<RenderedAudit>();
        probe = Assembly.Load'
    }
    if($file -eq 'Creature72/CreatureAudit.cs'){
        $src=Replace-Anchor $src 'if(!creatureActive || !HasSource || link==null)return;' 'if(Outcome.Length!=0 || !creatureActive || !HasSource || link==null)return;'
        $src=Replace-Anchor $src '            if(onField && !SourceMapSettled(dungeon!))return;' '            if(Case=="transition" && !TransitionReady(onField))return;
            if((Case!="transition" || Environment.GetEnvironmentVariable("SVS_LIVE_WAIT")=="1") && onField && !SourceMapSettled(dungeon!))return;
            if(Case=="transition")Debug.Log($"TRANSITION shift frame={Time.frameCount} target={LiveMap}");'
        $src=Replace-Anchor $src '            placementTravelled=true;' '            placementTravelled=true;PrepareLiveNpc();'
        $src=Replace-Anchor $src '        PrepareSkillFighter();' '        StartLive();return;'
        $src=Replace-Anchor $src 'if(!RpgCore.ShiftRpgDungeon(placementMap,0,false,null,false))' 'if(!RpgCore.ShiftRpgDungeon(LiveMap,0,false,null,false))'
        $src=$src.Replace('?.IdNumber==placementMap && CloseFieldTutorial','?.IdNumber==LiveMap && CloseFieldTutorial').Replace('?.IdNumber!=placementMap){','?.IdNumber!=LiveMap){')
    }
    if($file -eq 'QuestBattleAudit.cs'){
        $src=Replace-Anchor $src 'sawVictory=true;ActorBoundary("field.battle.end");' 'battleClosed=Time.unscaledTime;Check("closed VICTORY");sawVictory=true;ActorBoundary("field.battle.end");'
        $src=Replace-Anchor $src '        CreatureOpening(player,ref skillsHandled);' '        if(Case!="battle")CreatureOpening(player,ref skillsHandled);'
        $src=Replace-Anchor $src '        bool trialDone=false;' '        if(LiveTick()){handled=true;return;}
        bool trialDone=false;'
        $src=Replace-Anchor $src '        CapturePlacement(ref placementHandled);' '        if(LiveCombat(player))return;'
    }
    $null=[IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName("$stage/$file"))
    [IO.File]::WriteAllText("$stage/$file",$src)
}
[IO.File]::WriteAllText("$stage/Inspect.cs",[IO.File]::ReadAllText("$PSScriptRoot/Inspect.cs")+[Environment]::NewLine+[IO.File]::ReadAllText("$PSScriptRoot/Outcome.cs"))
Copy-Item "$PSScriptRoot/Transition.cs" $stage -Force
Copy-Item "$PSScriptRoot/Panel.cs" $stage -Force
$build=[IO.File]::ReadAllText("$tools/Build-RouteAudit.ps1")
$build=Replace-Anchor $build '$trees=foreach' ('$sources+="Inspect.cs"
$sources+="Transition.cs"
$sources+="Panel.cs"
foreach($extra in "AnimationModule","AudioModule","ParticleSystemModule","IMGUIModule"){$refs.Add([Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile("$Client/BepInEx/interop/UnityEngine.$extra.dll"))}
$trees=foreach')
[IO.File]::WriteAllText("$stage/Build.ps1",$build)
& "$stage/Build.ps1" -Client $Client -CreatureKit -AuditOutput "$stage/SvsRouteAudit.dll"
