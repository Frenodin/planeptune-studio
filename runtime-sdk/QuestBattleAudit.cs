using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

public sealed partial class DialogueAudit
{
    private static BattleMain? arena;
    private static BattleEnemyProduction? target;
    private static string previousFlags="", arenaState="";
    private static uint lastHp=uint.MaxValue;
    private static int comboOne, comboTwo, changeNumber;
    private static bool combatSeen, selectedWin, sawVictory, sawAfterStory;
    private static double storyBattleTimeLimit=660;
    private static double lastChange, lastAction, arenaSince, lastMenuScan;
    private static string lastMenu="";
    private static bool closedMenu;
    static partial void InstallBattleSkills(Harmony harmony);
    static partial void InstallComboProbe(Harmony harmony);
    static partial void SampleComboProbe(BattlePlayerProduction player, BattleEnemyProduction victim);
    static partial void DriveComboOpening(BattlePlayerProduction player,BattleEnemyProduction enemy,ref bool handled);
    static partial void DriveBattleSkills(BattlePlayerProduction player,BattleEnemyProduction enemy,ref bool handled);
    static partial void FinishBattleSkills();
    static partial void ActorBoundary(string stage);
    static partial void ObserveBattlePair(BattlePlayerProduction player,BattleEnemyProduction enemy);
    static partial void ObserveActorTick();
    static partial void FinishActors();
    static partial void InstallBattleAI(Harmony harmony);
    static partial void AiPrepared(DbBattleSet encounter);
    static partial void StartAISpawn(BattleLinkData link);
    static partial void ObserveAICombat(BattlePlayerProduction player,BattleEnemyProduction enemy);
    static partial void FinishBattleAI();
    static partial void InstallBattleHud(Harmony harmony);
    static partial void HudBoundary(string label);
    static partial void HudTick();
    static partial void HudPair(BattlePlayerProduction player,BattleEnemyProduction enemy);
    static partial void HudWorld(ref bool waiting);
    static partial void InstallCreatureAudit(Harmony harmony);
    static partial void InstallAssignedSkillCheck(Harmony harmony);
    static partial void StageSkillOpponent(DbBattleSet encounter);
    static partial void DriveAssignedSkill(BattlePlayerProduction player,BattleEnemyProduction enemy,ref bool handled);
    static partial void EndAssignedSkillTrial(ref bool handled);
    static partial void PreparePlacementEncounter(DbBattleSet encounter);
    static partial void CapturePlacement(ref bool handled);
    static partial void CreatureArena(BattleLinkData link);
    static partial void CreatureOpening(BattlePlayerProduction player,ref bool handled);
    static partial void CreatureApproach(double now,ref bool handled);
    static partial void CreatureEndState(BattleLinkData? link);
    static partial void CreatureWorld();
    static partial void CreatureResultUI();

    static partial void InstallQuestBattle(Harmony harmony)
    {
        void Watch(Type type,string name,string? pre=null,string? post=null,Type[]? args=null)
        {
            var method=AccessTools.DeclaredMethod(type,name,args) ?? throw new MissingMethodException(type.FullName,name);
            HarmonyMethod? Callback(string? n)=>n==null?null:new HarmonyMethod(typeof(DialogueAudit),n);
            harmony.Patch(method,prefix:Callback(pre),postfix:Callback(post));
        }
        Watch(typeof(DbPlayerCore),"AchieveQuest",nameof(AtAchieve),nameof(AfterAchieve),new[]{typeof(DbQuest)});
        Watch(typeof(RpgCore),"ShiftRpgEventBattle",nameof(ShiftBattle),nameof(ShiftedBattle));
        Watch(typeof(RpgCore),"SetupEventBattleParamter",nameof(SetupBattle),nameof(SetupBattleDone));
        Watch(typeof(DungeonMain),"BattleRequest",nameof(RequestBattle),nameof(RequestBattleDone));
        Watch(typeof(BattleMain),"BattleStart",nameof(StartingBattle),nameof(StartedBattle));
        Watch(typeof(RpgCore),"GetQuestTimingBattleEnd",nameof(EndQuery),nameof(EndQuest));
        Watch(typeof(DbPlayerCore),"CreateQuestLocateBattleEnd",nameof(EndLocate));
        Watch(typeof(BattleResult),"SetBattleResult",nameof(ResultBattle));
        Watch(typeof(RpgCore),"ExecBattleEndStatusWin",nameof(ApplyVictory));
        Watch(typeof(BattleMain),"EndBattle",nameof(ClosingBattle));
        Watch(typeof(DungeonMain),"BattleEnd",nameof(EndFieldBattle));
        Watch(typeof(DungeonPartBattle),"ProgressBattleEndEventStart",nameof(EndEventStart));
        Watch(typeof(GameAdv),"Run",nameof(RunStory),args:new[]{typeof(Game.ADV.Header.EnumAdvMode),typeof(uint)});
        InstallBattleSkills(harmony);
        InstallComboProbe(harmony);
        InstallBattleAI(harmony);
        InstallBattleHud(harmony);
        InstallCreatureAudit(harmony);
        InstallAssignedSkillCheck(harmony);
    }

    // At native boundaries the flags are sampled immediately on the same thread.
    private static string FlagsNow()=>$"{DbPlayerCore.GetPlayerSave().ClearEventID}|1160={PublicFlags(1160)}|1170={PublicFlags(1170)}";
    private static void Boundary(string name,string argument="")=>Notice(name,argument+";"+FlagsNow());
    private static void AtAchieve(DbQuest __0){if(__0!=null)Boundary("achieve.in",__0.IdNumber.ToString());}
    private static void AfterAchieve(DbQuest __0){if(__0!=null)Boundary("achieve.out",__0.IdNumber.ToString());}
    private static void ShiftBattle(uint __0)=>Boundary("battle.shift",__0.ToString());
    private static void ShiftedBattle(bool __result)=>Boundary("battle.shifted",__result.ToString());
    private static void SetupBattle(uint __0,uint __1,uint __2)=>Boundary("battle.setup.in",$"{__0}|{__1}|{__2}");
    private static string SetInfo(DbBattleSet? data)
    {
        if(data==null)return "null";
        var ids=new List<uint>();
        if(data.EnemyTable?.Enemy!=null)foreach(var e in data.EnemyTable.Enemy)if(e!=null && e.EnemyID!=0)ids.Add(e.EnemyID);
        return $"{data.BattleID}|{data.DungeonID}|{data.LocateNum}|{string.Join(",",ids)}";
    }
    private static void SetupBattleDone(DbBattleSet __result)
    {
        PreparePlacementEncounter(__result);
        StageSkillOpponent(__result);
        Boundary("battle.setup.out",SetInfo(__result));AiPrepared(__result);
    }
    private static void RequestBattle(DbBattleSet __0)=>Boundary("battle.request",SetInfo(__0));
    private static void RequestBattleDone(bool __result)=>Boundary("battle.requested",__result.ToString());
    private static void StartingBattle(BattleMain __instance,BattleLinkData __1)
    {
        arena=__instance; arenaSince=Time.realtimeSinceStartupAsDouble;
        Boundary("battle.start",SetInfo(__1?.GetDbBattleSet()));
        ActorBoundary("battle.start");
        StartAISpawn(__1);
        CreatureArena(__1);
        HudBoundary("battle.start");
    }
    private static void StartedBattle()=>Boundary("battle.started");
    private static void EndQuery(DefDatabase.QuestTimingBattleEnd __0)=>Boundary("quest.end.query",$"{__0}|{(int)__0}");
    private static void EndQuest(DefDatabase.QuestTimingBattleEnd __0,DbQuest __result)
    {
        if(__0==DefDatabase.QuestTimingBattleEnd.WIN && __result?.IdNumber==1170)selectedWin=true;
        Boundary("quest.end.selected",$"{__0}|{__result?.IdNumber??0}|{__result?.Event?.EventID??0}");
    }
    private static void EndLocate(uint __1,DefDatabase.QuestTimingBattleEnd __2)=>Notice("quest.end.locate",$"{__1}|{__2}");
    private static void ResultBattle(BattleLinkData.ResultType __0)
    {if(__0==BattleLinkData.ResultType.VICTORY){sawVictory=true;ActorBoundary("victory");HudBoundary("victory");} Boundary("battle.result",__0.ToString());}
    private static void ApplyVictory(){sawVictory=true; Boundary("battle.apply.win");HudBoundary("victory");}
    private static void ClosingBattle(){Boundary("battle.close");HudBoundary("battle.close");}
    private static void EndFieldBattle(BattleLinkData.ResultType __0)
    {if(__0==BattleLinkData.ResultType.VICTORY){sawVictory=true;ActorBoundary("field.battle.end");HudBoundary("field.battle.end");} Boundary("field.battle.end",__0.ToString());}
    private static void EndEventStart(DungeonPartBattle __instance)=>Boundary("field.end.event",$"{__instance.db_quest_?.IdNumber}|{__instance.db_quest_?.Event?.EventID}");
    private static void RunStory(Game.ADV.Header.EnumAdvMode __0,uint __1)
    {Boundary("adv.run",$"{__0}|{__1}"); if(__1==10170){ActorBoundary("scenario.10170");HudBoundary("scenario.10170");}}

    static partial void PrepareGroundEntry(Vector3 forward,Vector3 size,float radius)
    {
        float distanceFromCenter=Mathf.Max(6,Mathf.Max(radius,Mathf.Max(size.x,size.z)*.5f)+3);
        float best=float.PositiveInfinity;
        for(int angle=0;angle<360;angle+=15){
            var direction=(Quaternion.Euler(0,angle,0)*forward).normalized;
            Vector3 candidate=default;
            float cost=0;
            for(int j=0;j<=8;j++){
                var test=marker+direction*(distanceFromCenter*(8-j)/8f);
                if(!Physics.Raycast(test+Vector3.up*3,Vector3.down,out var hit,6f,FloorMask,QueryTriggerInteraction.Ignore) || hit.normal.y<.67f){
                    cost=float.PositiveInfinity;break;
                }
                if(j==0)candidate=hit.point;
                cost+=Mathf.Abs(hit.point.y-marker.y);
            }
            if(cost<best){best=cost;start=candidate+Vector3.up*.06f;}
        }
        if(float.IsPositiveInfinity(best))throw new InvalidOperationException("No ground approach to marker 4");
        float yaw=Quaternion.LookRotation(Vector3.ProjectOnPlane(marker-start,Vector3.up)).eulerAngles.y;
        field.TeleportPosition(start,yaw,true); Packet(); Row("spawn",aux:start,value:yaw);
        Notice("field.start",string.Create(C,$"{start.x:F4}|{start.y:F4}|{start.z:F4}|{distanceFromCenter:F4}|encounters={field.GetEncounter()}"));
    }

    private static void FightStory(double elapsed)
    {
        var player=arena?.MainPlayerProduction;
        if(player==null)return;
        if(!combatSeen){
            combatSeen=true; Boundary("combat.main",SetInfo(arena!.BattleLinkData?.GetDbBattleSet()));
            comboOne=FaceBinding(DbPlayerCore.GetConfigKeyBattle(DefDatabase.BattleKey.COMBO_SKILL_01));
            comboTwo=FaceBinding(DbPlayerCore.GetConfigKeyBattle(DefDatabase.BattleKey.COMBO_SKILL_02));
            Notice("combat.bindings",$"{comboOne}|{comboTwo}");
        }
        bool placementHandled=false;
        CapturePlacement(ref placementHandled);
        if(placementHandled)return;
        if(target==null || target.RpgUnit==null || target.RpgUnit.GetNowHp()==0){
            if(target!=null && target.RpgUnit!=null && lastHp!=0){lastHp=0;Notice("enemy.hp",$"{target.RpgUnit.GetCharaData()?.IdNumber}|0");}
            target=null;
            foreach(var enemy in UnityEngine.Object.FindObjectsOfType<BattleEnemyProduction>()){
                if(enemy.RpgUnit!=null && enemy.RpgUnit.GetNowHp()>0){target=enemy;break;}
            }
        }
        if(target==null){Packet();return;}
        ObserveBattlePair(player,target);
        WeaponBattleTick(player.RpgUnit,target.RpgUnit);
        SampleComboProbe(player,target);
        ObserveAICombat(player,target);
        HudPair(player,target);
        uint hp=target.RpgUnit.GetNowHp();
        if(hp!=lastHp){lastHp=hp; Notice("enemy.hp",$"{target.RpgUnit.GetCharaData()?.IdNumber}|{hp}");}
        bool skillsHandled=false;
        DriveAssignedSkill(player,target,ref skillsHandled);
        if(skillsHandled)return;
        CreatureOpening(player,ref skillsHandled);
        if(skillsHandled)return;
        DriveComboOpening(player,target,ref skillsHandled);
        if(skillsHandled)return;
        DriveBattleSkills(player,target,ref skillsHandled);
        if(skillsHandled)return;
        int pulse=(int)(elapsed/.16);
        int face=pulse%2==0?(pulse%4==0?comboOne:comboTwo):0;
        var aim=Vector3.ProjectOnPlane(target.transform.position-player.transform.position,Vector3.up);
        if(aim.sqrMagnitude<1.2f || Camera.main==null){Packet(face:face);return;}
        var forward=Vector3.ProjectOnPlane(Camera.main.transform.forward,Vector3.up).normalized;
        Packet(Vector3.Dot(aim.normalized,Vector3.Cross(Vector3.up,forward)),Vector3.Dot(aim.normalized,forward),face:face);
    }
    private static void CheckPreparation(double now)
    {
        if(now-lastMenuScan<.6)return;
        lastMenuScan=now;
        var init=arena?.BattleStateManager?.battle_state_process_?.TryCast<InitBattleState>();
        var menu=UnityEngine.Object.FindObjectOfType<Game.UI.MainMenu.GameUiMainMenu>();
        var confirm=UnityEngine.Object.FindObjectOfType<Game.UI.GameUiConfirm>();
        var help=UnityEngine.Object.FindObjectOfType<Game.UI.GameUiHelp>();
        var labels=new List<string>();
        foreach(var label in UnityEngine.Object.FindObjectsOfType<TMPro.TextMeshProUGUI>()){
            if(label.isActiveAndEnabled && !string.IsNullOrWhiteSpace(label.text) && labels.Count<34)
                labels.Add(label.text.Replace("\n"," "));
        }
        string info=$"openFlag={RpgCore.IsEventBattleMenu()}|request={init?.request_open_menu_}|control={menu?.IsControl()}|confirm={confirm?.IsOpen}|help={help?.IsRunning()}|{string.Join(" / ",labels)}";
        if(info!=lastMenu){lastMenu=info; Notice("battle.preparation",info);}
        if(!closedMenu && menu!=null && menu.IsControl() && now-arenaSince>1){
            closedMenu=true; Notice("battle.menu.close","GameUiMainMenu.Close(false)"); menu.Close(false);
        }
    }
    static partial void QuestBattleTick(ref bool handled)
    {
        bool trialDone=false;
        EndAssignedSkillTrial(ref trialDone);
        if (trialDone) {handled=true;return;}
        double now=Time.realtimeSinceStartupAsDouble, dt=now-since;
        ObserveActorTick();
        HudTick();
        CreatureResultUI();
        string flags=FlagsNow();
        if(previousFlags!=flags){
            previousFlags=flags; lastChange=now; Notice("flags.change",flags);
            Capture($"state-{++changeNumber}",false);
        }
        if(phase=="setup" && dt>.6){
            Stage("approach"); Aim(marker-field.unit_control_.GetPosition()); handled=true; return;
        }
        if(phase=="approach"){CreatureApproach(now,ref handled);if(handled)return;}
        if(phase!="dialogue")return;
        handled=true;
        if(dt>storyBattleTimeLimit)throw new TimeoutException($"Story route state={arenaState}, scenario={observedScenario}, HP={lastHp}, {flags}");
        ReadPage();
        if(observedScenario==10170)sawAfterStory=true;
        if(!sawVictory && arena?.BattleLinkData?.result_type_==BattleLinkData.ResultType.VICTORY){
            sawVictory=true; Boundary("battle.link.result","VICTORY");HudBoundary("victory");
        }
        var state=arena==null?"no-arena":arena.GetNowBattleState().ToString();
        if(arenaState!=state){
            arenaState=state; Boundary("combat.state",state);
            if(state=="STATE_END")CreatureEndState(arena?.BattleLinkData);
        }
        if(arena!=null && arena.IsBattleStateInit()){
            CheckPreparation(now);
            if(now-arenaSince>35)throw new TimeoutException("Battle preparation: "+lastMenu);
            Packet(face:now-arenaSince>4 && (int)((now-arenaSince)/.26)%3==0?64:0);
            return;
        }
        if(arena!=null && arena.IsBattleStateMain() && arena.MainPlayerProduction!=null){
            FightStory(dt);return;
        }
        if(DbPlayerCore.IsQuestAchieve(1170) && DbPlayerCore.GetQuestAchieveCount(1170)>0){
            Packet();
            if(now-lastChange>1.5 && (story==null || !story.IsRunning() || observedScenario!=10170) && sawAfterStory && (selectedWin || sawVictory)){
                bool waiting=false;
                HudWorld(ref waiting);
                if(waiting)return;
                Capture("after-1170",false);
                CreatureWorld();
                Notice("route.end",$"part={DbPlayerCore.GetNowGamePartID()}|selected={selectedWin}|victory={sawVictory}");
                FinishBattleSkills();
                FinishActors();
                FinishBattleAI();
                Debug.Log("SVS quest battle checkpoint completed"); Finish(null);
            }
            return;
        }
        if(now-lastAction>.13){
            lastAction=now;
            int pulse=(int)(dt/.19)%4;
            Packet(face:pulse==0?32:pulse==2?64:0);
        }
    }
}
