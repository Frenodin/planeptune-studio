using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;
using Battle.BattleAI;
using Battle.BattleAI.DataBase;
using Battle.BattleAI.AIBase.AIBattleBaseEnemy;
using Battle.BattleAI.AIBase.AiBattleBase;
using Battle.BattleAI.AIBase.AIBattleHate;

public sealed partial class DialogueAudit
{
    private static bool watchAI, aiClosed, aiMainSeen;
    private static int aiUnitId, aiBodyId;
    private static BattleEnemyProduction? aiBody;
    private static double firstEnemyHit=-1;
    private static string aiLastGate="";
    private static AIBattleBaseEnemy? aiForceOwner;
    private static bool forceAssigned,forceBefore;
    private static string forceSearch="";
    private static int previousForceCandidate=int.MinValue, forceCandidate, forcePreviousTarget;
    private static readonly HashSet<string> aiOnce=new();
    private static readonly Dictionary<IntPtr,(int victim,uint skill)> aiRolls=new();

    static partial void InstallBattleAI(Harmony h)
    {
        watchAI=Environment.GetEnvironmentVariable("SVS_AUDIT_BATTLE_AI")=="1";
        if(!watchAI)return;
        void Watch(Type type,string name,string? pre=null,string? post=null,Type[]? args=null){
            var m=AccessTools.DeclaredMethod(type,name,args) ?? throw new MissingMethodException(type.FullName,name);
            HarmonyMethod? Callback(string? n)=>n==null?null:new HarmonyMethod(typeof(DialogueAudit),n);
            h.Patch(m,prefix:Callback(pre),postfix:Callback(post));
        }
        Watch(typeof(DbBattleSetAccessor),"CreateBattleSet",post:nameof(AiSetCreated),args:new[]{typeof(DbBattleSet),typeof(DbBattle)});
        Watch(typeof(BattleLinkData),"EnemyLoadStart",nameof(AiLoadStart));
        Watch(typeof(BattleLinkData),"UnitEnemyPositionSetup",nameof(AiBeforePlacement),nameof(AiPlaced));
        Watch(typeof(BattleLinkData),"EnemyReleaseAll",nameof(AiReleasing),nameof(AiReleased));
        Watch(typeof(BattleAIManager),"SetupEnemy",nameof(AiSetupManager));
        Watch(typeof(BattleEnemyAIBrainControl),"Setup",post:nameof(AiSetupBrain));
        Watch(typeof(BattleAIManager),"SetAIEnable",nameof(AiEnableIn),nameof(AiEnableOut));
        Watch(typeof(BattleEnemyAIBrainControl),"SetAIEnable",nameof(AiEnableIn),nameof(AiEnableOut));
        Watch(typeof(BattleEnemyProduction),"AIControlSet",post:nameof(AiControlSet));
        Watch(typeof(AIControlCommon),"AISet",nameof(AiProfile),args:new[]{typeof(AIScriptableObject),typeof(BattleEnemyAiActivity)});
        Watch(typeof(BattleEnemyAiActivity),"AIInit",post:nameof(AiInit));
        Watch(typeof(BattleEnemyAiControl),"AIUpdate",nameof(AiUpdateGate));
        Watch(typeof(BattleEnemyAiActivity),"AIUpDate",nameof(AiActivityStep));
        Watch(typeof(BattleEnemyAiActivity),"AICoreProcess",nameof(AiActivityStep));
        Watch(typeof(BattleEnemyAiActivity),"SearchPhase",nameof(AiSearchBefore),nameof(AiSearchAfter));
        Watch(typeof(BattleEnemyAiActivity),"AttackPhase",nameof(AiAttackPhase));
        Watch(typeof(AIBattleBaseEnemy),"CreateHateList",post:nameof(AiHateList));
        Watch(typeof(AIBattleBaseEnemy),"HateCalculation",nameof(AiPointsBefore),nameof(AiPointsAfter));
        Watch(typeof(AIBattleBaseEnemy),"CheckForcedAttack",nameof(AiForceBefore),nameof(AiForceAfter));
        Watch(typeof(BattleCharacterSearcher),"SearchUnit",post:nameof(AiNearest));
        Watch(typeof(AIBattleBase),"HateRandomTarget",post:nameof(AiTie));
        Watch(typeof(AIBattleBaseEnemy),"SetTargetUnit",nameof(AiTargetBefore),nameof(AiTargetAfter));
        Watch(typeof(AIBattleBaseEnemy),"GetAction",post:nameof(AiDecision));
        Watch(typeof(AIBattleBaseEnemy),"SelectAttackAction",post:nameof(AiChoice));
        Watch(typeof(AIBattleBaseEnemy),"SetActionName",nameof(AiOrder));
        Watch(typeof(BattleCharacterProduction),"SetActionName",nameof(AiBodyOrder));
        Watch(typeof(BattleDamageCalculate),"Damage",post:nameof(AiDamage));
        Watch(typeof(RpgCalculate),"ApplyCalcEffect",nameof(AiBeforeHP),nameof(AiAfterHP));
    }

    private static string AiV(Vector3 v)=>string.Create(C,$"{v.x:F5},{v.y:F5},{v.z:F5}");
    private static int AiId(RpgUnit? u)=>u==null?0:u.GetInstanceID();
    private static uint AiChar(RpgUnit? u)=>u==null?0:u.GetCharaData()?.IdNumber??0;
    private static bool AiLink(BattleLinkData? link)=>link?.GetDbBattleSet()?.BattleID==1021;
    private static bool AiWindow=>watchAI && !aiClosed && (firstEnemyHit<0 || Time.realtimeSinceStartupAsDouble-firstEnemyHit<2.0);
    private static bool AiOwn(AIBattleBaseEnemy a)=>AiWindow && aiUnitId!=0 && AiId(a.OwnRpgUnit)==aiUnitId;
    private static void AiLog(string label,string fields){
        if(watchAI && !aiClosed)Notice("ai."+label,$"fixed={(Time.inFixedTimeStep?1:0)}|"+fields);
    }
    private static void AiOne(string label,string fields){if(aiOnce.Add(label))AiLog(label,fields);}
    private static string AiState()=>arena==null?"PREPARE":arena.GetNowBattleState().ToString();
    private static string AiGate(){
        var control=aiBody==null?null:aiBody.BattleEnemyAiControl;
        string enabled=control==null?"":control.Enabled.ToString();
        string stopped=aiBody==null?"":aiBody.IsStopAI().ToString();
        return $"unit={aiUnitId}|body={aiBodyId}|state={AiState()}|enabled={enabled}|stopped={stopped}";
    }
    private static string AiTarget(){
        var target=aiBody==null?null:aiBody.GetTargetUnit();
        return $"target={AiChar(target)}|targetUnit={AiId(target)}";
    }
    static partial void AiPrepared(DbBattleSet encounter){
        if(!watchAI || encounter?.BattleID!=1021)return;
        var db=DbDataManager.SearchBattle(encounter.BattleID);
        var original=db.EnemyTable.Enemy[0];var actual=encounter.EnemyTable.Enemy[0];
        AiLog("prepared",string.Create(C,$"battle={encounter.BattleID}|sourceId={original.EnemyID}|masterRaw={original.pin_point_}|masterPin={original.PinPoint}|accessor={DbBattleAccessor.GetPinPoint(db,0)}|masterX={original.PositionX}|masterZ={original.PositionZ}|sourceRow={original.Pointer.ToInt64():X}|setRow={actual.Pointer.ToInt64():X}|setRaw={actual.pin_point_}|setPin={actual.PinPoint}|setX={actual.PositionX}|setZ={actual.PositionZ}|usePosition={DbBattleSetAccessor.IsUsePosition(encounter,0)}"));
    }
    private static void AiSetCreated(DbBattleSet __0,DbBattle __1,bool __result){
        if(__1?.IdNumber!=1021 || !__result)return;
        var src=__1.EnemyTable.Enemy[0];var dst=__0.EnemyTable.Enemy[0];
        AiLog("set.created",string.Create(C,$"battle={__0.BattleID}|sourcePin={src.PinPoint}|setPin={dst.PinPoint}|setX={dst.PositionX}|setZ={dst.PositionZ}"));
    }
    private static void AiLoadStart(BattleLinkData __instance){
        if(!AiLink(__instance))return;
        var b=__instance.GetDbBattleSet(); var row=b.EnemyTable.Enemy[0];
        AiLog("load",string.Create(C,$"battle={b.BattleID}|map={b.DungeonID}|locator={b.LocateNum}|dbIndex={b.SelectIndex}|char={row.EnemyID}|pin={row.PinPoint}|dbX={row.PositionX}|dbZ={row.PositionZ}|center={AiV(__instance.area_center_position_)}|yaw={__instance.area_rotation_}|radius={__instance.area_radius_m_}|mode={__instance.bit_mode_}|mapSets={__instance.locator_data_?.enemy_set_?.Count}"));
    }
    private static string AiEntry(BattleLinkData.UnitEnemy row)=>
        $"unit={AiId(row.GetRpgUnit())}|dbIndex={row.data_base_index_}|set={row.enemy_set_index_}|pin={row.pin_number_}|local={AiV(row.local_position_)}|world={AiV(row.world_position_)}";
    private static void AiBeforePlacement(BattleLinkData __instance,BattleLinkData.UnitEnemy __0,uint __1){
        if(!AiLink(__instance) || __0==null)return;
        aiUnitId=AiId(__0.GetRpgUnit());
        AiLog("loaded",$"char={AiChar(__0.GetRpgUnit())}|index={__1}|"+AiEntry(__0));
    }
    private static void AiPlaced(BattleLinkData __instance,BattleLinkData.UnitEnemy __0,uint __1){
        if(AiLink(__instance) && __0!=null)AiLog("placed",$"arg={__1}|"+AiEntry(__0));
    }
    static partial void StartAISpawn(BattleLinkData link){
        if(!watchAI || !AiLink(link) || link.GetEnemyIndexCount()<1)return;
        var r=link.GetEnemyIndexToUnitEnemy(0);
        aiUnitId=AiId(r.GetRpgUnit());
        AiLog("arena",AiEntry(r)+$"|char={AiChar(r.GetRpgUnit())}|count={link.GetEnemyIndexCount()}|readLocal={AiV(link.GetEnemyIndexPositionLocal(0))}|readWorld={AiV(link.GetEnemyIndexPositionWorld(0))}|convert={AiV(link.GetLocalToWorldPosition(r.local_position_))}|center={AiV(link.area_center_position_)}");
        if(link.GetDbBattleSet().EnemyTable.Enemy[0].PinPoint==0){
            // This branch reads the encounter coordinates into our own locals after native placement.
            bool ok=link.GetEnemyPinPositionLocal(0,out var local,out var set);
            AiLog("pin",$"arg=0|success={ok}|local={AiV(local)}|outSet={set}");
        }
    }
    private static void AiSetupManager()=>AiLog("manager.setup",AiGate());
    private static void AiSetupBrain()=>AiLog("brain.setup",AiGate());
    private static void AiEnableIn(MethodBase __originalMethod)=>AiLog("enable.in",$"type={__originalMethod.DeclaringType?.Name}|"+AiGate());
    private static void AiEnableOut(MethodBase __originalMethod)=>AiLog("enable.out",$"type={__originalMethod.DeclaringType?.Name}|"+AiGate());
    private static void AiControlSet(BattleEnemyProduction __instance){
        if(aiUnitId!=0 && AiId(__instance.RpgUnit)==aiUnitId){
            aiBody=__instance;aiBodyId=__instance.GetInstanceID();AiLog("control.set",AiGate());
        }
    }
    private static void AiProfile(AIScriptableObject __0,BattleEnemyAiActivity __1){
        if(__0!=null && __0.name=="04100")AiLog("profile",$"name={__0.name}|rows={__0.AIList.Count}|activity={__1.Pointer.ToInt64():X}");
    }
    private static void AiInit(BattleEnemyAiActivity __instance,RpgUnit __0,BattleEnemyProduction __2){
        if(AiChar(__0)!=4100)return;
        aiBody=__2;aiBodyId=__2.GetInstanceID();
        AiLog("init",AiGate()+$"|activity={__instance.Pointer.ToInt64():X}|char={AiChar(__0)}|owner={AiId(__instance.OwnRpgUnit)}|position={AiV(__2.transform.position)}|model={AiV(__0.GetModelObject().transform.position)}|"+AiTarget());
    }
    private static void AiUpdateGate(RpgUnit __0){
        if(!AiWindow || aiBody==null || AiId(__0)!=aiUnitId)return;
        string gate=AiGate(); if(gate!=aiLastGate){aiLastGate=gate;AiLog("update",gate);}
    }
    private static void AiActivityStep(BattleEnemyAiActivity __instance,MethodBase __originalMethod){
        if(AiOwn(__instance) && !aiOnce.Contains(__originalMethod.Name))AiOne(__originalMethod.Name,AiGate()+"|"+AiTarget());
    }
    private static string AiRanking(AIBattleBaseEnemy activity){
        var ranked=new List<uint>();var members=new List<string>();
        var order=activity.hate_order_array_; int valid=activity.valid_hate_array_count_;
        if(order!=null)for(int i=0;i<Math.Min(valid,order.Length);i++)ranked.Add(AiChar(order[i]));
        var party=activity.PlayerList;
        if(party!=null)foreach(var p in party){
            var u=p?.RpgUnit;if(u==null)continue;
            float timed=0;if(p!.ReducePoint!=null)foreach(var part in p.ReducePoint)if(part!=null)timed+=part.Point;
            var model=u.GetModelObject();
            float distance=aiBody==null || model==null?-1:Vector3.Distance(aiBody.transform.position,model.transform.position);
            members.Add(string.Create(C,$"{AiChar(u)}:{AiId(u)}:{p.BatchPoint:F3}:{timed:F3}:{distance:F3}"));
        }
        return $"row={activity.NowDataNum}|rank={string.Join(",",ranked)}|comboRank={activity.now_combo_hate_order_num_}|candidates={string.Join(",",members)}|"+AiTarget();
    }
    private static void AiSearchBefore(BattleEnemyAiActivity __instance){
        if(AiOwn(__instance) && !aiOnce.Contains("search.in"))AiOne("search.in",AiGate()+"|"+AiRanking(__instance));
    }
    private static void AiSearchAfter(BattleEnemyAiActivity __instance){
        if(AiOwn(__instance) && !aiOnce.Contains("search.out"))AiOne("search.out",AiRanking(__instance));
    }
    private static void AiAttackPhase(BattleEnemyAiActivity __instance){
        if(AiOwn(__instance) && !aiOnce.Contains("attack.phase"))AiOne("attack.phase",AiGate()+"|"+AiRanking(__instance));
    }
    private static void AiHateList(AIBattleBaseEnemy __instance){if(AiOwn(__instance))AiLog("rank",AiRanking(__instance));}
    private static void AiPointsBefore(AIBattleBaseEnemy __instance,HatePoint __0){
        if(!AiOwn(__instance) || __0==null)return;
        var r=__0.Range;var d=__instance.NowAIData;
        AiLog("points.in",string.Create(C,$"initial={d?.AtStartHatePoint?.Pointer==__0.Pointer}|short={r?.Short}|mid={r?.Middle}|long={r?.Long}|")+AiRanking(__instance));
    }
    private static void AiPointsAfter(AIBattleBaseEnemy __instance){if(AiOwn(__instance))AiLog("points.out",AiRanking(__instance));}
    private static void AiForceBefore(AIBattleBaseEnemy __instance){
        if(!AiOwn(__instance))return;
        aiForceOwner=__instance;forceAssigned=false;forceSearch="";forceCandidate=0;forceBefore=__instance.is_forced_attack_;
    }
    private static void AiNearest(RpgUnit __0,float __1,BattleCharacterSearcherDefine.OPTION_FLAG __2,
        BattleCharacterSearcherDefine.ALLIANCE_FLAG __3,BattleCharacterSearcherDefine.SEARCH_TYPE __4,RpgUnit __result){
        if(aiForceOwner==null || AiId(__0)!=aiUnitId)return;
        int found=AiId(__result);
        forceCandidate=found;
        if(found!=0)forcePreviousTarget=AiId(aiBody?.GetTargetUnit());
        var targetModel=__result==null?null:__result.GetModelObject();
        float distance=targetModel==null || aiBody==null?-1:Vector3.Distance(aiBody.transform.position,targetModel.transform.position);
        forceSearch=string.Create(C,$"radius={__1:F5}|option={__2}|alliance={__3}|search={__4}|found={AiChar(__result)}|foundUnit={found}|distance={distance:F5}");
        if(found==previousForceCandidate)return;
        previousForceCandidate=found;
        AiLog("force.search",forceSearch+"|"+AiRanking(aiForceOwner));
    }
    private static void AiForceAfter(AIBattleBaseEnemy __instance){
        if(aiForceOwner==null || aiForceOwner.Pointer!=__instance.Pointer)return;
        if(forceCandidate!=0)
            AiLog("force.result",forceSearch+$"|before={forceBefore}|after={__instance.is_forced_attack_}|assigned={forceAssigned}|previousUnit={forcePreviousTarget}|"+AiRanking(__instance));
        aiForceOwner=null;
    }
    private static void AiTie(AIBattleBase __instance,int __result){
        if(!AiWindow || aiUnitId==0 || AiId(__instance.OwnRpgUnit)!=aiUnitId)return;
        var a=__instance.same_rate_unit_array_;var ids=new List<uint>();
        if(a!=null)for(int i=0;i<Math.Min(a.Length,(int)__instance.valid_same_rate_unit_array_count_);i++)ids.Add(AiChar(a[i]));
        AiLog("tie",$"index={__result}|candidates={string.Join(",",ids)}|"+AiTarget());
    }
    private static void AiTargetBefore(AIBattleBaseEnemy __instance,RpgUnit __0){
        if(!AiOwn(__instance))return;
        if(aiForceOwner!=null)forceAssigned=true;
        var ties=new List<uint>();var array=__instance.same_rate_unit_array_;
        if(array!=null)for(int i=0;i<Math.Min(array.Length,(int)__instance.valid_same_rate_unit_array_count_);i++)ties.Add(AiChar(array[i]));
        AiLog("target.in",$"asked={AiChar(__0)}|askedUnit={AiId(__0)}|forced={aiForceOwner!=null}|ties={string.Join(",",ties)}|"+AiRanking(__instance));
    }
    private static void AiTargetAfter(AIBattleBaseEnemy __instance,RpgUnit __0){
        if(AiOwn(__instance))AiLog("target.out",$"asked={AiChar(__0)}|askedUnit={AiId(__0)}|"+AiTarget());
    }
    private static void AiChoice(AIBattleBaseEnemy __instance,DefDatabase.ActionNameType __result){
        if(AiOwn(__instance))AiLog("choice",$"actionType={__result}|actionIndex={(int)__result}|"+AiRanking(__instance));
    }
    private static void AiDecision(AIBattleBaseEnemy __instance,string __result){
        if(AiOwn(__instance))AiLog("decision",$"action={__result}|"+AiRanking(__instance));
    }
    private static void AiOrder(AIBattleBaseEnemy __instance,string __0){
        if(AiOwn(__instance))AiLog("order",$"action={__0}|"+AiTarget());
    }
    private static void AiBodyOrder(BattleCharacterProduction __instance,string __0){
        if(AiWindow && aiBody!=null && __instance.GetInstanceID()==aiBodyId)AiLog("body.order",$"body={aiBodyId}|action={__0}|"+AiTarget());
    }
    static partial void ObserveAICombat(BattlePlayerProduction player,BattleEnemyProduction enemy){
        if(!watchAI || aiMainSeen || AiId(enemy.RpgUnit)!=aiUnitId)return;
        aiMainSeen=true;aiBody=enemy;aiBodyId=enemy.GetInstanceID();
        AiLog("main",AiGate()+$"|leader={AiChar(player.RpgUnit)}|position={AiV(enemy.transform.position)}|model={AiV(enemy.RpgUnit.GetModelObject().transform.position)}|"+AiTarget());
    }
    private static void AiDamage(RpgUnit __0,RpgUnit __1,DbSkill __2,ref DbCalculateCharaResult __5){
        if(!AiWindow || aiUnitId==0 || AiId(__0)!=aiUnitId || __1==null || __2==null || __5==null)return;
        aiRolls[__5.Pointer]=(AiId(__1),__2.IdNumber);
        AiLog("damage",$"unit={aiUnitId}|victim={AiChar(__1)}|victimUnit={AiId(__1)}|skill={__2.IdNumber}|result={__5.Pointer.ToInt64():X}|motion={aiBody?.MotionParameter?.action_name_}|"+AiTarget());
    }
    private static void AiBeforeHP(RpgUnit __0,DbCalculateCharaResult __1,out uint __state){
        __state=uint.MaxValue;
        if(AiWindow && __1!=null && aiRolls.TryGetValue(__1.Pointer,out var pair) && AiId(__0)==pair.victim && __1.UseSkill?.IdNumber==pair.skill)__state=__0.GetNowHp();
    }
    private static void AiAfterHP(RpgUnit __0,DbCalculateCharaResult __1,uint __state){
        if(__state==uint.MaxValue)return;
        aiRolls.Remove(__1.Pointer);
        uint hp=__0.GetNowHp();
        AiLog("applied",$"unit={aiUnitId}|victim={AiChar(__0)}|victimUnit={AiId(__0)}|skill={__1.UseSkill.IdNumber}|result={__1.Pointer.ToInt64():X}|hp0={__state}|hp1={hp}|motion={aiBody?.MotionParameter?.action_name_}|"+AiTarget());
        if(firstEnemyHit<0 && hp<__state)firstEnemyHit=Time.realtimeSinceStartupAsDouble;
    }
    private static void AiReleasing(BattleLinkData __instance){
        if(AiLink(__instance))AiLog("release.in",$"count={__instance.unit_enemy_list_?.Count??0}|listExists={__instance.unit_enemy_list_!=null}|unit={aiUnitId}");
    }
    private static void AiReleased(BattleLinkData __instance,bool __result){
        if(AiLink(__instance))AiLog("release.out",$"count={__instance.unit_enemy_list_?.Count??0}|listExists={__instance.unit_enemy_list_!=null}|ok={__result}");
    }
    static partial void FinishBattleAI(){
        if(!watchAI)return;
        AiLog("world",$"part={DbPlayerCore.GetNowGamePartID()}|victory={sawVictory}|bodyAlive={aiBody!=null}|registered={RpgCore.GetRpgUnitBattleEnemyListCount()}");
        aiClosed=true;Debug.Log("SVS battle AI observation completed");
    }
}
