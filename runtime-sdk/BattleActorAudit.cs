using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

public sealed partial class DialogueAudit
{
    private static bool observeActors, sawFieldActor, haveBattlePair, actorDone;
    private static RpgUnit? fieldActor, battleHero, battleEnemy;
    private static BattleCharacterBase? heroBody, enemyBody;
    private static int fieldActorId, heroActorId, enemyActorId, heroBodyId, enemyBodyId;
    private static string lastLiveness="";
    private static readonly Dictionary<IntPtr,(int user,uint source,int victim,uint skill)> actorDamages=new();

    private static Harmony? pendingActorHooks;
    static partial void ScheduleActorObserver(Harmony harmony)
    {
        observeActors=Environment.GetEnvironmentVariable("SVS_AUDIT_ACTORS")=="1";
        if(observeActors)pendingActorHooks=harmony;
    }
    static partial void StartActorObserver()
    {
        if(pendingActorHooks is not {} harmony)return;
        pendingActorHooks=null;
        ActorEvent("observer","at=manual_slot");
        void Watch(Type type,string method,string? before=null,string? after=null)
        {
            var original=AccessTools.DeclaredMethod(type,method) ?? throw new MissingMethodException(type.FullName,method);
            HarmonyMethod? Callback(string? name)=>name==null?null:new HarmonyMethod(typeof(DialogueAudit),name);
            harmony.Patch(original,prefix:Callback(before),postfix:Callback(after));
        }
        Watch(typeof(DbCharaStatus),"CreateStatus",after:nameof(ActorStatusCreated));
        Watch(typeof(RpgUnit),"Setup",after:nameof(ActorSetup));
        Watch(typeof(RpgCore),"SetupRpgUnitObjectBase",after:nameof(ActorBaseFactory));
        foreach(var method in new[]{"SetupRpgUnitObject","SetupRpgUnitCharaPlayer","SetupRpgUnitCharaEnemy"})
            Watch(typeof(RpgCore),method,after:nameof(ActorFactory));
        foreach(var method in new[]{"EntryRpgUnitBattleEnemyList","RemoveRpgUnitBattleEnemyList","ReleaseRpgUnit"})
            Watch(typeof(RpgCore),method,nameof(ActorListBefore),nameof(ActorListAfter));
        Watch(typeof(RpgCore),"ResetRpgUnitBattleEnemyList",nameof(ActorRegistryBefore),nameof(ActorRegistryAfter));
        foreach(var method in new[]{"AddManagementBattleCharacter","DeleteManagementBattleCharacter"})
            Watch(typeof(BattleMain),method,nameof(ActorManaged));
        foreach(var method in new[]{"StartDeathProcess","OnDeathTiming"})
            Watch(typeof(BattleEnemyProduction),method,nameof(ActorEnemyDeath));
        Watch(typeof(BattleDamageCalculate),"Damage",after:nameof(ActorCalculated));
        Watch(typeof(RpgCalculate),"ApplyCalcEffect",nameof(ActorBeforeApply),nameof(ActorAfterApply));
        ActorEvent("observer","at=installed");
    }

    private static bool Wanted(DbChara? row)=>row!=null && (row.IdNumber==5 || row.IdNumber==4100);
    private static void ActorEvent(string kind,string data)
    {
        if(!actorDone)Notice("actor."+kind,$"fixed={(Time.inFixedTimeStep?1:0)}|"+data);
    }
    private static string Ptr(Il2CppInterop.Runtime.InteropTypes.Il2CppObjectBase? value)=>value==null?"0":value.Pointer.ToInt64().ToString("X");
    private static string RowInfo(DbChara row)=>
        $"char={row.IdNumber}|db={Ptr(row)}|model={row.BaseModelNum}|nameId={row.NameID}|table={row.StatusTableID}|dbLevel={row.Level}|dbHp={row.Param.Hp}";
    private static string StatusInfo(DbCharaStatus? status)
    {
        if(status==null)return "status=0";
        var saved=status.GetCharaSave();
        return $"status={Ptr(status)}|save={Ptr(saved)}|saveLevel={saved?.Level}|saveHp={saved?.NowHp}|level={status.GetLevel()}|hp={status.GetNowHp()}|max={status.GetMaxHp()}|baseHp={status.GetBaseParameter()?.Hp}|levelHp={status.GetLevelParameter()?.Hp}|totalHp={status.GetTotalParameter()?.Hp}";
    }
    private static string UnitInfo(RpgUnit unit)=>
        $"unit={unit.GetInstanceID()}|unitPtr={Ptr(unit)}|{RowInfo(unit.GetCharaData())}|{StatusInfo(unit.GetCharaStatus())}|unitLevel={unit.GetLevel()}|unitHp={unit.GetNowHp()}|unitMax={unit.GetMaxHp()}";
    private static string CreatedUnit(RpgUnit unit,DbChara row)=>
        $"unit={unit.GetInstanceID()}|unitPtr={Ptr(unit)}|char={row.IdNumber}|db={Ptr(row)}|status={Ptr(unit.GetCharaStatus())}";
    private static void ActorStatusCreated(DbCharaStatus __instance,DbChara __0,bool __result)
    {if(__result && Wanted(__0))ActorEvent("status",$"char={__0.IdNumber}|db={Ptr(__0)}|status={Ptr(__instance)}");}
    private static void ActorSetup(RpgUnit __instance,DbChara __0,bool __result)
    {if(__result && Wanted(__0))ActorEvent("setup",CreatedUnit(__instance,__0));}
    private static void ActorFactory(MethodBase __originalMethod,DbChara __0,RpgUnit __result)
    {if(Wanted(__0) && __result!=null)ActorEvent("factory",$"method={__originalMethod.Name}|arg={Ptr(__0)}|"+CreatedUnit(__result,__0));}
    private static void ActorBaseFactory(string __0,DbChara __1,uint __2,uint __3,RpgUnit __result)
    {if(Wanted(__1) && __result!=null)ActorEvent("factory",$"method=SetupRpgUnitObjectBase|arg={Ptr(__1)}|objectName={__0}|arg2={__2}|arg3={__3}|"+CreatedUnit(__result,__1));}
    private static void ActorListBefore(MethodBase __originalMethod,RpgUnit __0,out int __state)
    {
        __state=0;
        if(__0==null || !Wanted(__0.GetCharaData()))return;
        __state=__0.GetInstanceID();
        ActorEvent("registry.in",$"method={__originalMethod.Name}|unit={__state}|char={__0.GetCharaData().IdNumber}");
    }
    private static void ActorListAfter(MethodBase __originalMethod,bool __result,int __state)
    {if(__state!=0)ActorEvent("registry.out",$"method={__originalMethod.Name}|unit={__state}|ok={__result}");}
    private static void ActorRegistryBefore()
    {if(haveBattlePair)ActorEvent("registry.reset.in",$"count={RpgCore.GetRpgUnitBattleEnemyListCount()}");}
    private static void ActorRegistryAfter(bool __result)
    {if(haveBattlePair)ActorEvent("registry.reset.out",$"count={RpgCore.GetRpgUnitBattleEnemyListCount()}|ok={__result}");}
    private static void ActorManaged(MethodBase __originalMethod,BattleEnemyProduction __0)
    {if(__0!=null && __0.RpgUnit!=null && Wanted(__0.RpgUnit.GetCharaData()))ActorEvent("managed",$"method={__originalMethod.Name}|body={__0.GetInstanceID()}|unit={__0.RpgUnit.GetInstanceID()}");}
    private static void ActorEnemyDeath(MethodBase __originalMethod,BattleEnemyProduction __instance)
    {
        if(__instance.RpgUnit is {} unit && Wanted(unit.GetCharaData()))
            ActorEvent("death",$"method={__originalMethod.Name}|body={__instance.GetInstanceID()}|"+UnitInfo(unit));
    }

    private static void ActorCalculated(RpgUnit __0,RpgUnit __1,DbSkill __2,ref DbCalculateCharaResult __5)
    {
        if(!haveBattlePair || __0==null || __1==null || __2==null || __5==null || !Wanted(__1.GetCharaData()))return;
        actorDamages[__5.Pointer]=(__0.GetInstanceID(),__0.GetCharaData().IdNumber,__1.GetInstanceID(),__2.IdNumber);
    }
    private static void ActorBeforeApply(RpgUnit __0,DbCalculateCharaResult __1,out uint __state)
    {
        __state=uint.MaxValue;
        if(haveBattlePair && __0!=null && __1!=null && Wanted(__0.GetCharaData()))__state=__0.GetNowHp();
    }
    private static void ActorAfterApply(RpgUnit __0,DbCalculateCharaResult __1,uint __state)
    {
        if(__state==uint.MaxValue)return;
        int victim=__0.GetInstanceID();
        uint skill=__1.UseSkill?.IdNumber??0, hp=__0.GetNowHp();
        bool matched=actorDamages.Remove(__1.Pointer,out var owner) && owner.victim==victim && owner.skill==skill;
        if(hp==__state)return;
        ActorEvent("hp",$"victim={victim}|char={__0.GetCharaData().IdNumber}|status={Ptr(__0.GetCharaStatus())}|hp0={__state}|hp1={hp}|skill={skill}|result={Ptr(__1)}|matched={matched}|user={(matched?owner.user:0)}|source={(matched?owner.source:0)}");
    }

    private static string Alive(Component? component,int original)
    {
        if(component==null)return $"{original},0,0";
        return $"{component.GetInstanceID()},1,{(component.gameObject.activeInHierarchy?1:0)}";
    }
    private static string ActorLiveness()=>
        $"fieldUnit={Alive(fieldActor,fieldActorId)}|heroUnit={Alive(battleHero,heroActorId)}|enemyUnit={Alive(battleEnemy,enemyActorId)}|heroBody={Alive(heroBody,heroBodyId)}|enemyBody={Alive(enemyBody,enemyBodyId)}";
    static partial void ObserveActorTick()
    {
        if(!observeActors || actorDone)return;
        if(!sawFieldActor && field!=null && field.unit_control_!=null && field.unit_control_.GetRpgUnit() is {} unit && unit.GetCharaData()?.IdNumber==5){
            fieldActor=unit; fieldActorId=unit.GetInstanceID(); sawFieldActor=true;
            ActorEvent("field",UnitInfo(unit));
        }
        if(!haveBattlePair)return;
        string life=ActorLiveness();
        if(life!=lastLiveness){lastLiveness=life;ActorEvent("life",life);}
    }
    static partial void ObserveBattlePair(BattlePlayerProduction player,BattleEnemyProduction enemy)
    {
        if(!observeActors || haveBattlePair)return;
        battleHero=player.RpgUnit; battleEnemy=enemy.RpgUnit;
        heroBody=player; enemyBody=enemy;
        heroActorId=battleHero.GetInstanceID(); enemyActorId=battleEnemy.GetInstanceID();
        heroBodyId=player.GetInstanceID(); enemyBodyId=enemy.GetInstanceID(); haveBattlePair=true;
        ActorEvent("main",$"body={heroBodyId}|bound={player.RpgUnit.GetInstanceID()}|"+UnitInfo(battleHero));
        ActorEvent("main",$"body={enemyBodyId}|bound={enemy.RpgUnit.GetInstanceID()}|"+UnitInfo(battleEnemy));
        ActorBoundary("main");
    }
    static partial void ActorBoundary(string stage)
    {
        if(!observeActors)return;
        var list=new List<int>();
        uint n=RpgCore.GetRpgUnitBattleEnemyListCount();
        for(uint i=0;i<n;i++){var unit=RpgCore.GetRpgUnitBattleEnemyList(i);if(unit!=null)list.Add(unit.GetInstanceID());}
        var party=DbPlayerCore.GetPartyLeaderCharaStatus();
        ActorEvent("phase",$"stage={stage}|part={DbPlayerCore.GetNowGamePartID()}|registered={string.Join(",",list)}|"+ActorLiveness()+$"|partyChar={party?.GetCharaID()}|"+StatusInfo(party));
    }
    static partial void FinishActors()
    {
        if(!observeActors)return;
        ActorBoundary("world"); actorDone=true;
        Debug.Log("SVS actor observation completed");
    }
}
