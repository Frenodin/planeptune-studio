using System;
using System.Collections.Generic;
using HarmonyLib;
using Svs.Extender;
using UnityEngine;

namespace Svs.Editor;

public sealed class FieldEncounter : MonoBehaviour
{
    public FieldEncounter(IntPtr ptr) : base(ptr) { }
    private static readonly List<FieldDefinition> definitions = new();
    private static PackageContext? owner;
    private static Harmony? hooks;
    private static Harmony? facingHooks;
    private static bool active, contact;
    private uint lastMap;
    private double nextCheck;

    internal static void Configure(PackageContext context, string key)
    {
        owner=context;
        definitions.Add(new FieldDefinition(context,key));
        if (facingHooks==null) {
            facingHooks=new Harmony(Encounter.Id+".facing");
            facingHooks.Patch(AccessTools.DeclaredMethod(typeof(BattleEnemyAiActivity),"AIInit"),
                postfix:new HarmonyMethod(typeof(BossPhases),nameof(BossPhases.Track)));
            facingHooks.Patch(AccessTools.DeclaredMethod(typeof(DbPlayerCore),"GetFormationSave"),
                postfix:new HarmonyMethod(typeof(FieldEncounter),nameof(PartyView)));
            facingHooks.Patch(AccessTools.DeclaredMethod(typeof(DbPlayerCore),"GetBattleMemberID"),
                postfix:new HarmonyMethod(typeof(FieldEncounter),nameof(PartyId)));
            facingHooks.Patch(AccessTools.DeclaredMethod(typeof(DungeonMain),"BattleRequest"),
                prefix:new HarmonyMethod(typeof(FieldEncounter),nameof(PartySetup)),
                postfix:new HarmonyMethod(typeof(FieldEncounter),nameof(CheckRequest)));
            facingHooks.Patch(AccessTools.DeclaredMethod(typeof(BattleLinkData),"Setup"),
                prefix:new HarmonyMethod(typeof(FieldEncounter),nameof(PartySetup)));
            facingHooks.Patch(AccessTools.DeclaredMethod(typeof(BattleMain),"BattleStart"),
                prefix:new HarmonyMethod(typeof(FieldEncounter),nameof(BattleScene)));
            facingHooks.Patch(AccessTools.DeclaredMethod(typeof(BattleMain),"EndBattle"),
                prefix:new HarmonyMethod(typeof(FieldEncounter),nameof(PartyRestore)));
            facingHooks.Patch(AccessTools.DeclaredMethod(typeof(BattleLinkData),"EnemyLoadOne"),
                prefix:new HarmonyMethod(typeof(FieldEncounter),nameof(OrientSpawn)),
                postfix:new HarmonyMethod(typeof(FieldEncounter),nameof(StoreFacing)));
            facingHooks.Patch(AccessTools.DeclaredMethod(typeof(BattleLinkData),"UnitEnemyPositionSetup"),
                postfix:new HarmonyMethod(typeof(FieldEncounter),nameof(OrientFormation)));
        }
        active=true;
    }

    private static DbFormationSave? battleView;
    private static uint limitBattle;
    private static bool InLimitedBattle(){
        return active && battleView!=null && DbPlayerCore.GetNowGamePartID()==GamePartID.BATTLE &&
             RpgCore.GetBattleSetDatabase()?.BattleID==limitBattle;
    }
    private static void PartyView(ref DbFormationSave __result){
        if(InLimitedBattle())__result=battleView!;
    }
    private static void PartyId(uint __0,ref uint __result){
        if(InLimitedBattle() && __0<battleView!.BattleMember.Length)__result=battleView.BattleMember[(int)__0];
    }
    private static DbFormationSave? saved;
    private static DbPartySave? staging;
    private static BattleMain? combat;
    private static double staged;
    private static void BattleScene(BattleMain __instance){if(saved!=null)combat=__instance;}
    private static void CheckRequest(bool __result){if(!__result)PartyRestore();}
    private static void PartySetup(DbBattleSet __0){
        if(!active || __0==null || saved!=null)return;
        foreach(var entry in definitions){
            int count=entry.Limit(__0);
            if(count==0)continue;
            var party=DbPlayerCore.GetPartySave();
            var old=party?.FormationSave;
            if(old==null)return;
            uint leader=DbPlayerCore.GetPartyLeader();
            var activeIds=(uint[])old.BattleMember;
            var partners=(uint[])old.PartnerMember;
            var keep=new List<int>();
            int first=Array.IndexOf(activeIds,leader);
            if(first<0 || leader==0 || activeIds.Length!=partners.Length)return;
            keep.Add(first);
            for(int i=0;i<activeIds.Length && keep.Count<count;i++)
                if(i!=first && activeIds[i]!=0)keep.Add(i);
            if(Array.FindAll(activeIds,x=>x!=0).Length<=count)return;
            var ids=new uint[activeIds.Length];
            var band=new uint[partners.Length];
            for(int j=0;j<keep.Count;j++){
                ids[j]=activeIds[keep[j]];band[j]=partners[keep[j]];
            }
            var preview=new DbFormationSave(old){BattleMember=ids,PartnerMember=band};
            owner?.Info($"party.limit|battle={__0.BattleID}|before={string.Join(",",activeIds)}|active={string.Join(",",ids)}");
            limitBattle=__0.BattleID;battleView=preview;
            saved=old;staging=party;staged=Time.realtimeSinceStartupAsDouble;
            party!.FormationSave=preview;
            return;
        }
    }
    private static void PartyRestore(){
        if(saved==null)return;
        if(staging?.FormationSave?.Pointer==battleView?.Pointer && staging!=null)staging.FormationSave=saved;
        owner?.Info("party.restored|"+limitBattle);
        saved=null;staging=null;combat=null;
    }

    private static bool Facing(BattleLinkData link,DbChara? chara,out float yaw)
    {
        yaw=0;
        var set=link.db_battle_set_;
        if (!active || chara==null || set==null) return false;
        foreach (var entry in definitions)
            if (entry.TryFacing(set,chara.IdNumber,out yaw)) return true;
        return false;
    }

    private static void OrientSpawn(BattleLinkData __instance,DbChara __0,ref Vector3 __2,bool __4,out float __state)
    {
        __state=float.NaN;
        if (!__4 && Facing(__instance,__0,out float yaw)) __2.y=__state=yaw;
    }

    private static void StoreFacing(BattleLinkData.UnitEnemy? __result,float __state)
    {
        if (__result!=null && float.IsFinite(__state)) __result.rotation_degree_y_=__state;
    }

    private static void OrientFormation(BattleLinkData __instance,BattleLinkData.UnitEnemy __0)
    {
        if (__0!=null && !__0.friend_call_ && Facing(__instance,__0.rpg_unit_?.GetCharaData(),out float yaw))
            __0.rotation_degree_y_=yaw;
    }

    internal static void EnsureHooks()
    {
        if (hooks!=null) return;
        try { InstallHooks(); }
        catch { hooks?.UnpatchSelf(); hooks=null; throw; }
    }

    private static void InstallHooks()
    {
        hooks = new Harmony(Encounter.Id);
        hooks.Patch(AccessTools.DeclaredMethod(typeof(DungeonMain),"BattleRequest"),
            prefix:new HarmonyMethod(typeof(FieldEncounter),nameof(AllowBattle)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleLinkData), "Setup"),
            prefix:new HarmonyMethod(typeof(FieldEncounter), nameof(SetArea)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(MapLocatorLoader),"FindTypeTypeNumber"),
            postfix:new HarmonyMethod(typeof(FieldEncounter),nameof(FindLocator)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgCore),"SearchPointEnemy"),
            postfix:new HarmonyMethod(typeof(FieldEncounter),nameof(FindPoint)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(MapLocatorLoader),"GetTypeList"),
            postfix:new HarmonyMethod(typeof(FieldEncounter),nameof(IncludeAnchor)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(DbBattleSetAccessor),"CreateBattleSet",new[]{
            typeof(Il2CppSystem.Collections.Generic.List<DbBattleLocate>),typeof(uint),typeof(DbBattleSet)}),
            prefix:new HarmonyMethod(typeof(FieldEncounter),nameof(OwnFormation)));
    }

    private static void SetArea(DbBattleSet __0, ref Vector3 __1, ref float __3, ref float __4, ref MapLocatorTypeEnemyData __5)
    {
        foreach (var entry in definitions) entry.SetArea(__0,ref __1,ref __3,ref __4,ref __5);
    }

    private static bool AllowBattle(DbBattleSet __0)
    {
        if (active && __0!=null)
            foreach (var entry in definitions) if (entry.Blocks(__0)) return false;
        return true;
    }

    private static void IncludeAnchor(MapLocatorLoader __instance, LocatorTitle.TypeId __0, ref Il2CppSystem.Collections.Generic.List<MapLocator.LocatorType> __result)
    {
        foreach (var entry in definitions) entry.IncludeAnchor(__instance,__0,ref __result);
    }

    private static bool OwnFormation(Il2CppSystem.Collections.Generic.List<DbBattleLocate> __0, ref DbBattleSet __result)
    {
        foreach (var entry in definitions) if (!entry.OwnFormation(__0,ref __result)) return false;
        return true;
    }

    private static void FindLocator(MapLocatorLoader __instance,LocatorTitle.TypeId __0,int __1,ref MapLocator.LocatorType __result)
    {
        foreach (var entry in definitions) entry.FindLocator(__instance,__0,__1,ref __result);
    }

    private static void FindPoint(uint __0,ref RpgPoint __result)
    {
        foreach (var entry in definitions) entry.FindPoint(__0,ref __result);
    }

    private void Update()
    {
        if (!active || Time.realtimeSinceStartupAsDouble<nextCheck) return;
        nextCheck=Time.realtimeSinceStartupAsDouble+.10;
        if(saved!=null && ((combat!=null && combat.IsBattleStateMain()) ||
            (Time.realtimeSinceStartupAsDouble-staged>2 && DbPlayerCore.GetNowGamePartID()!=GamePartID.BATTLE && DungeonMain.GetDungeonMain()?.IsEncounterBattle()==false)))PartyRestore();
        if(saved==null && battleView!=null && DbPlayerCore.GetNowGamePartID()!=GamePartID.BATTLE && DungeonMain.GetDungeonMain()?.IsEncounterBattle()==false)battleView=null;
        BossPhases.Update(owner!);
        var field=DungeonMain.GetDungeonMain();
        if (field==null || Time.timeScale<=0 || !field.IsReadyUI() || DbPlayerCore.GetNowGamePartID()!=GamePartID.DUNGEON ||
            !field.IsEventEnd() || field.dungeon_pause_ || field.IsEncounterBattle()) return;
        uint map=RpgCore.GetDungeonDatabase()?.IdNumber??0;
        if (map!=lastMap) { contact=false; lastMap=map; }
        bool inContact=false, started=false;
        for (int i=0; i<definitions.Count;) {
            var entry=definitions[i];
            try {
                started |= entry.Tick(field,!started && !contact,ref inContact);
                i++;
            } catch (Exception ex) {
                owner?.Info("encounter.failed|"+ex);
                definitions.RemoveAt(i); entry.Clear();
            }
        }
        contact=started || (contact && inContact);
    }

    // Unity releases the active field symbols and battle units after OnApplicationQuit.
    internal static void Stop() { active=false; PartyRestore();battleView=null; BossPhases.Clear(); EncounterDamage.Clear(); facingHooks?.UnpatchSelf(); facingHooks=null; definitions.Clear(); }
}
