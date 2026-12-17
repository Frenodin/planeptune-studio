using System;
using System.Collections.Generic;
using System.Text.Json;
using HarmonyLib;
using Svs.Heroes;
using Svs.Extender;

namespace Planeptune.Characters;

internal static partial class HeroProgression {
    sealed class Install {
        internal JsonElement Data,Growth,Resources;
        internal IntPtr Row;
    }
    static readonly Dictionary<uint,Install> pending=new();
    static Harmony? hooks;
    static PackageContext? context;

    internal static void Add(PackageContext owner,uint n,JsonElement hero){
        bool imported=hero.TryGetProperty("progression",out var p);
        bool levels=hero.TryGetProperty("growth",out var growth);
        bool resources=hero.TryGetProperty("resources",out var gauges);
        if(!imported && !levels && !resources)return;
        if(imported && (p.GetProperty("game").GetInt32() is not (6 or 18 or 19) || p.GetProperty("owner").GetUInt32()!=hero.GetProperty("prototype").GetUInt32()
            || hero.GetProperty("firstUnlock").GetUInt32()!=74000000+n*10000))throw new FormatException("progression");
        context=owner;
        if(hooks==null){
            hooks=new Harmony(StudioHeroes.Id+".levels");
            hooks.Patch(AccessTools.DeclaredMethod(typeof(HeroApi),"Refresh"),
                postfix:new HarmonyMethod(typeof(HeroProgression),nameof(AfterRefresh)));
        }
        if(imported && p.GetProperty("game").GetInt32() is 18 or 19)
            RegisterGrowth(n,p.GetProperty("levels"),hooks);
        if(levels && !hasXp){
            hooks.Patch(AccessTools.DeclaredMethod(typeof(DbCharaStatus),"AddExp"),
                prefix:new HarmonyMethod(typeof(HeroProgression),nameof(OnStatus)),
                finalizer:new HarmonyMethod(typeof(HeroProgression),nameof(Leave)));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(DbCharaSaveAccessor),"AddExp"),
                prefix:new HarmonyMethod(typeof(HeroProgression),nameof(OnSave)),
                finalizer:new HarmonyMethod(typeof(HeroProgression),nameof(Leave)));
            hasXp=true;
        }
        pending.Add(n,new Install{Data=imported?p.Clone():default,Growth=levels?growth.Clone():default,Resources=resources?gauges.Clone():default});
    }
    static bool hasXp;
    [ThreadStatic] static uint adjusting;
    static uint Range(JsonElement data,string key,uint max){
        uint x=data.GetProperty(key).GetUInt32();
        return x>=1 && x<=max?x:throw new FormatException(key);
    }
    static void Scale(uint id,uint level,ref long xp){
        if(xp<=0 || id==adjusting || !pending.TryGetValue(id,out var entry) || entry.Row==IntPtr.Zero ||
           entry.Growth.ValueKind!=JsonValueKind.Object)return;
        uint rate=Range(entry.Growth,level<30?"early":level<60?"middle":"late",1000);
        xp=(long)Math.Min((decimal)long.MaxValue,Math.Max(1m,decimal.Floor(((decimal)xp*rate+50m)/100m)));
        adjusting=id;
    }
    static void OnStatus(DbCharaStatus __instance,ref long __0,out uint __state){
        __state=adjusting;
        if(__instance!=null)Scale(__instance.GetCharaID(),__instance.GetLevel(),ref __0);
    }
    static void OnSave(DbCharaSave __0,ref long __1,out uint __state){
        __state=adjusting;
        if(__0!=null)Scale(__0.ID,__0.Level,ref __1);
    }
    static void Leave(uint __state){adjusting=__state;}
    static void Settings(DbChara row,Install entry){
        if(entry.Growth.ValueKind==JsonValueKind.Object){
            foreach(var k in new[]{"early","middle","late"})Range(entry.Growth,k,1000);
            row.level_=Range(entry.Growth,"start",99);
        }
        if(entry.Resources.ValueKind!=JsonValueKind.Object)return;
        var r=entry.Resources;
        int ap=(int)Range(r,"ap",999),max=(int)Range(r,"cap",999);
        uint gauge=Range(r,"exe",1000000), tactical=Range(r,"tactical",100000);
        uint regen=Range(r,"recovery",10000),gain=Range(r,"gain",1000),drain=Range(r,"drain",1000);
        if(ap>max || gauge<100)throw new FormatException("AP / EXE");
        var p=row.param_;
        row.param_=new DbParam{hp_=p.hp_,str_=p.str_,vit_=p.vit_,int_=p.int_,men_=p.men_,
            agi_=p.agi_,tec_=p.tec_,spd_=p.spd_,luk_=p.luk_,ap_base_=ap,ap_max_=max};
        row.TacticalGaugeMax=tactical;
        row.TacticalGaugeHeal=regen/100f;
        row.ExeDriveGaugeMax=gauge;
        row.ExeDriveGaugeUpCorrection=gain;
        row.ExeDriveGaugeDownCorrection=drain;
    }
    internal static void Clear(){
        hooks?.UnpatchSelf();hooks=null;pending.Clear();tables.Clear();hasXp=false;adjusting=0;context=null;
    }
    static void AfterRefresh(){
        foreach(var pair in pending){
            var n=pair.Key;
            var entry=pair.Value;
            try{
                var row=DbDataManager.GetLibCharaPlayer()?.SearchData(n,false);
                if(row==null || entry.Row==row.Pointer || row.name_id_!=7300000+n*2)continue;
                var p=entry.Data;
                if(p.ValueKind!=JsonValueKind.Object){
                    Settings(row,entry);entry.Row=row.Pointer;continue;
                }
                var stats=p.GetProperty("stats");
                int Stat(string name){
                    int value=stats.GetProperty(name).GetInt32();
                    if(value<1 || value>99999)throw new FormatException(name);
                    return value;
                }
                var param=new DbParam{hp_=Stat("hp"),str_=Stat("str"),vit_=Stat("vit"),int_=Stat("int"),men_=Stat("men"),
                    agi_=Stat("agi"),tec_=Stat("tec"),spd_=Stat("spd"),luk_=Stat("luk"),
                    ap_base_=row.param_.ap_base_,ap_max_=row.param_.ap_max_};
                var level=p.GetProperty("level").GetUInt32();
                if(level<1 || level>99)throw new FormatException("level");
                var assignments=new Dictionary<uint,(DbUnlock,uint)>();
                var table=DbDataManager.GetLibUnlock();
                foreach(var e in p.GetProperty("skills").EnumerateArray()){
                    uint code=e.GetProperty("unlock").GetUInt32(), at=e.GetProperty("level").GetUInt32();
                    if(code>=10000 || at<1 || at>99)throw new FormatException("unlock");
                    var r=table.SearchData(74000000+n*10000+code,false);
                    if(r==null || r.key_chara_id_!=n || r.data_id_!=e.GetProperty("target").GetUInt32())
                        throw new FormatException("DbUnlock "+code);
                    assignments.Add(code,(r,at));
                }
                if(tables.ContainsKey(GrowthTable(n)))row.status_table_id_=GrowthTable(n);
                row.param_=param;row.level_=level;
                foreach(var a in assignments.Values)a.Item1.key_level_=a.Item2;
                Settings(row,entry);
                entry.Row=row.Pointer;
                context?.Info($"progression|id={n}|level={level}|skills={assignments.Count}");
            }catch(Exception e){
                context?.Info($"progression.failed|id={n}|{e.Message}");
                pending.Remove(n);return;
            }
        }
    }
}
