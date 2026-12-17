using System;
using System.IO;
using System.Text.Json;
using System.Collections.Generic;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using Key=DefDatabase.ComboKey;
using Stage=DefDatabase.ComboStage;
using Sp=DefDatabase.TacticalSkillKey;

namespace Planeptune.Combat;

public sealed class FormMonitor:UnityEngine.MonoBehaviour {
    public FormMonitor(IntPtr ptr):base(ptr){}
    public void Update()=>StudioCombatForms.Refresh();
    public void LateUpdate()=>FormMenu.Tick();
    public void OnGUI()=>FormMenu.Draw();
}

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Id,"Planeptune Studio · Battle forms","1.2.0")]
public sealed class StudioCombatForms:BasePlugin {
    const string Id="local.svs.studio.combatforms";
    sealed class Preset {
        internal readonly int[] rates=new int[8];
        internal readonly uint[] skills=new uint[12];
        internal DbParam? view;
        internal readonly bool adjusted;
        internal Preset(JsonElement input){
            var stats=input.GetProperty("rates");
            var moves=input.GetProperty("skills");
            if(stats.GetArrayLength()!=8 || moves.GetArrayLength()!=12)throw new FormatException("Battle form lengths");
            for(int i=0;i<8;i++){
                rates[i]=stats[i].GetInt32();
                if(rates[i] is <1 or >300)throw new FormatException("Battle form rate");
                if(rates[i]!=100)adjusted=true;
            }
            for(int i=0;i<12;i++){
                uint n=moves[i].GetUInt32();
                if(n!=0 && (n<1000 || n>=11000))throw new FormatException("Battle form skill");
                skills[i]=n;
            }
        }
        int Scale(int value,int i)=>value<=0?value:(int)Math.Max(1L,Math.Min(int.MaxValue,((long)value*rates[i]+50)/100));
        internal void Stats(ref DbParam result){
            if(!adjusted || result==null || result.Pointer==view?.Pointer)return;
            var p=view??=new DbParam();
            p.hp_=result.hp_;p.ap_base_=result.ap_base_;p.ap_max_=result.ap_max_;
            p.str_=Scale(result.str_,0);p.vit_=Scale(result.vit_,1);p.int_=Scale(result.int_,2);
            p.men_=Scale(result.men_,3);p.agi_=Scale(result.agi_,4);p.tec_=Scale(result.tec_,5);
            p.spd_=Scale(result.spd_,6);p.luk_=Scale(result.luk_,7);
            result=p;
        }
        internal void Move(int i,ref DbSkill result){
            if(i<0 || i>=12 || skills[i]==0 || result?.IdNumber==skills[i])return;
            var row=DbDataManager.SearchSkill(skills[i]);
            if(row==null || row.IdNumber!=skills[i])return;
            bool ok=i==11?row.SkillType==DefDatabase.SkillType.EXE_DRIVE:
                i>=8?row.SkillType==DefDatabase.SkillType.SP_SKILL:
                DbSkillAccessor.IsSkillTypeCombo(row) && DbSkillAccessor.IsComboStart(row)==(i%4==0);
            if(ok)result=row;
        }
    }

    static readonly Dictionary<uint,Preset[]> rules=new();
    sealed class Entry {
        internal readonly int level,threshold,fee;
        internal Entry(JsonElement rule){
            level=rule.GetProperty("level").GetInt32();
            threshold=rule.GetProperty("threshold").GetInt32();
            fee=rule.GetProperty("fee").GetInt32();
            if(level is <1 or >99 || threshold is <1 or >100 || fee<0 || fee>=threshold)
                throw new FormatException("HDD entry");
        }
        internal int Points(DbCharaStatus s,int percent)=>
            (int)Math.Min(int.MaxValue,((long)s.GetMaxExeDriveGauge()*percent+99)/100);
        internal bool Ready(DbCharaStatus s)=>s.GetLevel()>=level && s.GetMaxExeDriveGauge()>0 &&
            s.GetNowExeDriveGauge()>=Points(s,threshold);
    }
    static readonly Dictionary<uint,Entry> gates=new();
    sealed class Member {
        internal Entry? gate;
        internal bool wasHdd;
        internal DbCharaStatus status=null!;
        internal Preset[] pair=null!;
        internal DbParam? original,applied;
        internal void Restore(){
            if(applied!=null && original!=null && status.param_total_?.Pointer==applied.Pointer)
                status.param_total_=original;
            original=applied=null;
        }
        internal void Sync(){
            // A rejected or cancelled request never crosses this edge. Never
            // debit the status during construction, on a redraw, or on exit.
            if(wasHdd!=status.state_trans_){
                wasHdd=status.state_trans_;
                if(wasHdd && gate is {fee:>0}){
                    int amount=gate.Points(status,gate.fee);
                    var before=status.GetNowExeDriveGauge();
                    status.SetNowExeDriveGauge((uint)Math.Max(0L,(long)before-amount));
                    UnityEngine.Debug.Log($"StudioCombatForms HDD fee={amount} before={before} after={status.GetNowExeDriveGauge()}");
                }
            }
            var current=status.param_total_;
            if(current==null)return;
            var preset=pair[status.state_trans_?1:0];
            if(applied!=null && current.Pointer==applied.Pointer){
                if(applied.Pointer==preset.view?.Pointer)return;
                Restore();current=status.param_total_;
            }
            original=current;applied=null;
            if(!preset.adjusted)return;
            preset.Stats(ref current);
            status.param_total_=applied=current;
        }
    }
    static readonly Dictionary<IntPtr,Member> members=new();
    static readonly Dictionary<IntPtr,BattlePlayerProduction> actions=new();
    static readonly Harmony hooks=new(Id);
    public override void Load(){
        string path=Path.Combine(Path.GetDirectoryName(typeof(StudioCombatForms).Assembly.Location)!,"forms.json");
        if(!File.Exists(path))return;
        try{
            if(new FileInfo(path).Length>16384)throw new FormatException("Combat forms size");
            using var json=JsonDocument.Parse(File.ReadAllText(path));
            var root=json.RootElement;
            if(root.GetProperty("format").GetInt32()!=1 || root.GetProperty("build").GetString()!="11797782")
                throw new FormatException("Battle forms build");
            foreach(var pair in root.GetProperty("forms").EnumerateObject()){
                if(!uint.TryParse(pair.Name,out var hero) || hero<1 || hero>8)throw new FormatException("HDD hero");
                rules.Add(hero,new[]{new Preset(pair.Value.GetProperty("normal")),new Preset(pair.Value.GetProperty("hdd"))});
                if(pair.Value.TryGetProperty("entry",out var entry))gates.Add(hero,new Entry(entry));
            }
            if(rules.Count==0)return;
            void After(Type type,string method,string handler,params Type[] args){
                var patch=new HarmonyMethod(typeof(StudioCombatForms),handler){priority=Priority.Last};
                hooks.Patch(AccessTools.DeclaredMethod(type,method,args),postfix:patch);
            }
            foreach(var type in new[]{typeof(DbCharaStatus),typeof(RpgUnit)}){
                bool unit=type==typeof(RpgUnit);
                After(type,"GetComboStartSkill",unit?nameof(UnitStart):nameof(Start),typeof(Key));
                After(type,"GetComboSlotSkill",unit?nameof(UnitChain):nameof(Chain),typeof(Key),typeof(Stage));
                After(type,"GetTacticalSkillSlotSkill",unit?nameof(UnitSp):nameof(Tactical),typeof(Sp));
                After(type,"GetExeDriveSkill",unit?nameof(UnitExe):nameof(Exe));
            }
            After(typeof(DbCharaStatus),"GetComboStartSkill",nameof(DefaultStart));
            HarmonyMethod Hook(string name)=>new HarmonyMethod(typeof(StudioCombatForms),name);
            if(gates.Count>0){
                After(typeof(DbCharaStatus),"GetExeDriveGaugeTransCost",nameof(Cost));
                hooks.Patch(AccessTools.DeclaredMethod(typeof(DbCharaStatus),"IsUseTrans"),
                    prefix:Hook(nameof(CheckStatus)),finalizer:Hook(nameof(RestoreGauge)));
                hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgUnit),"IsUseTrans"),
                    prefix:Hook(nameof(CheckUnit)),finalizer:Hook(nameof(RestoreGauge)));
                hooks.Patch(AccessTools.DeclaredMethod(typeof(BattlePlayerProduction),"TransStart"),prefix:Hook(nameof(AllowStart)));
            }
            hooks.Patch(AccessTools.DeclaredMethod(typeof(BattlePlayerProduction),"SetUseSkill"),postfix:Hook(nameof(Selected)));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(BattlePlayerProduction),"ResetUseSkillData"),postfix:Hook(nameof(Reset)));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleDamageCalculate),"Damage"),prefix:Hook(nameof(Resolve)));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleMain),"EndBattle"),prefix:Hook(nameof(Clear)));
            AddComponent<FormMonitor>();
            FormMenu.Attach(MenuRule);
            Log.LogInfo("Combat forms loaded "+rules.Count);
        }catch(Exception e){
            hooks.UnpatchSelf();Clear();rules.Clear();gates.Clear();Log.LogError("Combat forms disabled "+e);
        }
    }
    static void Clear(){
        FormMenu.Reset();
        foreach(var member in members.Values)member.Restore();
        members.Clear();
        actions.Clear();
        foreach(var pair in rules.Values)foreach(var preset in pair)preset.view=null;
    }
    public override bool Unload(){
        FormMenu.Detach();
        hooks.UnpatchSelf();Clear();rules.Clear();gates.Clear();return true;
    }
    static void Bind(RpgUnit? unit){
        if(unit?.chara_status_ is not {} status || members.ContainsKey(status.Pointer) ||
            status.database_chara_ is not {} row || !rules.TryGetValue(row.IdNumber,out var pair) ||
            status.database_chara_save_?.ID!=row.IdNumber)return;
        gates.TryGetValue(row.IdNumber,out var gate);
        members.Add(status.Pointer,new Member{status=status,pair=pair,gate=gate,wasHdd=status.state_trans_});
    }
    static Entry? Gate(DbCharaStatus? s)=>s!=null && members.TryGetValue(s.Pointer,out var m)?m.gate:null;
    static int[]? MenuRule(RpgUnit unit){
        if(unit.chara_status_ is not {} s || !members.TryGetValue(s.Pointer,out var member))return null;
        if(member.gate is not {} g)return new[]{1,s.GetExeDriveGaugeTransCost(),0};
        return new[]{g.level,g.Points(s,g.threshold),g.Points(s,g.fee)};
    }
    static void Cost(DbCharaStatus __instance,ref int __result){
        if(Gate(__instance) is {} gate)__result=gate.Points(__instance,gate.threshold);
    }
    // The native predicate on 11797782 compares against a full bar directly.
    // Only its synchronous read gets a full bar. Keep all other native vetoes
    // and restore the exact value even when an inner predicate throws.
    sealed class GaugeRead {
        internal DbCharaSave save=null!;
        internal uint value;
    }
    static bool Check(DbCharaStatus? s,ref bool result,ref GaugeRead? read){
        if(s==null || Gate(s) is not {} gate || s.state_trans_)return true;
        if(!gate.Ready(s)){result=false;return false;}
        var save=s.database_chara_save_;
        uint max=s.GetMaxExeDriveGauge();
        if(save!=null && save.now_exe_drive_gauge_<max && save.now_exe_drive_gauge_==s.GetNowExeDriveGauge()){
            read=new GaugeRead{save=save,value=save.now_exe_drive_gauge_};
            save.now_exe_drive_gauge_=max;
        }
        return true;
    }
    static bool CheckStatus(DbCharaStatus __instance,ref bool __result,ref GaugeRead? __state)=>
        Check(__instance,ref __result,ref __state);
    static bool CheckUnit(RpgUnit __instance,ref bool __result,ref GaugeRead? __state)=>
        Check(__instance.chara_status_,ref __result,ref __state);
    static void RestoreGauge(GaugeRead? __state){
        if(__state!=null)__state.save.now_exe_drive_gauge_=__state.value;
    }
    static bool AllowStart(BattlePlayerProduction __instance,DefDatabase.TransLevel __0){
        // On exit state_trans_ may already be false while the HDD model is
        // still on screen. Only the requested target identifies entry.
        if(__0!=DefDatabase.TransLevel.Level_1)return true;
        var s=__instance.RpgUnit?.chara_status_;
        return s==null || Gate(s) is not {} gate || s.state_trans_ || gate.Ready(s);
    }
    internal static void Refresh(){
        if(rules.Count==0)return;
        if(!BattleMain.Exists || BattleMain.Instance==null){
            if(members.Count>0)Clear();
            return;
        }
        if(!BattleMain.Instance.IsBattleStateMain())return;
        Bind(BattleMain.Instance.MainPlayerProduction?.RpgUnit);
        if(RpgCore.Exists && RpgCore.GetListRpgUnitPlayer() is {} players)
            foreach(var player in players)Bind(player);
        foreach(var member in members.Values)member.Sync();
    }
    static DbParam? BaseParameter(DbCharaStatus status)=>members.TryGetValue(status.Pointer,out var m)?m.original:null;
    static Preset? Active(DbCharaStatus? status)=>status!=null && members.TryGetValue(status.Pointer,out var m)
        ?m.pair[status.state_trans_?1:0]:null;
    static void Exe(DbCharaStatus __instance,ref DbSkill __result)=>Active(__instance)?.Move(11,ref __result);
    static void UnitExe(RpgUnit __instance,ref DbSkill __result)=>Exe(__instance.chara_status_,ref __result);
    static void Tactical(DbCharaStatus __instance,Sp __0,ref DbSkill __result){
        if((uint)__0<3)Active(__instance)?.Move(8+(int)__0,ref __result);
    }
    static void UnitSp(RpgUnit __instance,Sp __0,ref DbSkill __result)=>Tactical(__instance.chara_status_,__0,ref __result);
    static void Start(DbCharaStatus __instance,Key __0,ref DbSkill __result){
        if((uint)__0<2)Active(__instance)?.Move((int)__0*4,ref __result);
    }
    static void DefaultStart(DbCharaStatus __instance,ref DbSkill __result)=>Start(__instance,Key.KEY_1,ref __result);
    static void UnitStart(RpgUnit __instance,Key __0,ref DbSkill __result)=>Start(__instance.chara_status_,__0,ref __result);
    static void Chain(DbCharaStatus __instance,Key __0,Stage __1,ref DbSkill __result){
        if((uint)__0<2 && (uint)__1<3)Active(__instance)?.Move((int)__0*4+1+(int)__1,ref __result);
    }
    static void UnitChain(RpgUnit __instance,Key __0,Stage __1,ref DbSkill __result)=>Chain(__instance.chara_status_,__0,__1,ref __result);

    // Events of borrowed moves can carry the hero's native ID. Scope replacement
    // to the chosen move on the same actor and the same animation.
    static void Selected(BattlePlayerProduction __instance,DbSkill __0){
        var unit=__instance.RpgUnit;
        if(unit==null)return;
        var preset=Active(unit.chara_status_);
        if(preset!=null && __0!=null && Array.IndexOf(preset.skills,__0.IdNumber)>=0)actions[unit.Pointer]=__instance;
        else actions.Remove(unit.Pointer);
    }
    static void Reset(BattlePlayerProduction __instance){
        if(__instance.RpgUnit is {} unit)actions.Remove(unit.Pointer);
    }
    static void Resolve(RpgUnit __0,ref DbSkill __2){
        if(__0==null || __2==null || !actions.TryGetValue(__0.Pointer,out var owner) || owner==null ||
           owner.RpgUnit?.Pointer!=__0.Pointer || owner.NowSkill is not {} skill || skill.IdNumber==__2.IdNumber ||
           __2.IdNumber/1000!=__0.GetCharaData()?.IdNumber || skill.ActionName!=__2.ActionName ||
           skill.SkillType!=__2.SkillType)return;
        var preset=Active(__0.GetCharaStatus());
        if(preset!=null && Array.IndexOf(preset.skills,skill.IdNumber)>=0)__2=skill;
    }
}
