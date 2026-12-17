using System;
using System.IO;
using System.Collections.Generic;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;

namespace Planeptune.Fields;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("local.svs.studio.fields","Planeptune Studio · Record fields","1.1.0")]
public sealed class StudioFields : BasePlugin
{
    public sealed class Edit
    {
        public int format {get;set;}
        public string table {get;set;}="";
        public uint record {get;set;}
        public string field {get;set;}="";
        public int original {get;set;}
        public int value {get;set;}
    }
    private static readonly Dictionary<(string,uint),Dictionary<string,Edit>> rows=new();

    public override void Load()
    {
        var dir=Path.Combine(Path.GetDirectoryName(typeof(StudioFields).Assembly.Location)!,"Changes");
        if(!Directory.Exists(dir))return;
        foreach(var folder in Directory.GetDirectories(dir)) {
            foreach(var file in Directory.GetFiles(folder,"*.svsfield.json")) {
                if(new FileInfo(file).Length>16384)throw new InvalidDataException(file);
                var e=JsonSerializer.Deserialize<Edit>(File.ReadAllText(file));
                if(e==null || e.format!=1 || e.record==0 || e.value<0 || (e.field=="param_.hp_" && e.value==0)
                    || !Valid(e))throw new InvalidDataException(file);
                var key=(e.table,e.record);
                if(!rows.TryGetValue(key,out var fields))rows[key]=fields=new();
                // Fail closed on conflicting raw installs outside a resolved profile.
                if(fields.TryGetValue(e.field,out var previous) && (previous.value!=e.value || previous.original!=e.original))
                    throw new InvalidDataException($"Unresolved field {key} {e.field}");
                fields[e.field]=e;
            }
        }
        var harmony=new Harmony("local.svs.studio.fields");
        void Hook(string method,Type lib,string patch) {
            var post=new HarmonyMethod(typeof(StudioFields),patch);
            harmony.Patch(AccessTools.DeclaredMethod(typeof(DbDataManager),method,new[]{typeof(uint),typeof(bool)}),postfix:post);
            harmony.Patch(AccessTools.DeclaredMethod(typeof(DbDataManager),method,new[]{lib,typeof(uint),typeof(bool)}),postfix:post);
        }
        Hook("SearchCharaPlayer",typeof(DbLibCharaPlayer),nameof(Player));
        Hook("SearchCharaEnemy",typeof(DbLibCharaEnemy),nameof(Enemy));
        void Simple(string method,Type lib,string patch){
            var post=new HarmonyMethod(typeof(StudioFields),patch);
            foreach(var args in new[]{new[]{typeof(uint)},new[]{lib,typeof(uint)}})
                harmony.Patch(AccessTools.DeclaredMethod(typeof(DbDataManager),method,args),postfix:post);
        }
        Simple("SearchItem",typeof(DbLibItem),nameof(Item));
        Simple("SearchSkill",typeof(DbLibSkill),nameof(Skill));
    }
    static bool Valid(Edit e)=>e.table switch {
        "DbItem"=>e.field switch {
            "money_buy_" or "money_sell_"=>e.value<=99999999,
            "stock_max_"=>e.value is >=1 and <=999,
            _=>false},
        "DbSkill"=>e.field switch {
            "skill_power_" or "break_power_" or "cost_"=>true,
            "hit_count_"=>e.value>=1,
            _=>false},
        "DbCharaPlayer" or "DbCharaEnemy"=>e.field is "param_.hp_" or "param_.ap_base_" or "param_.ap_max_" or
            "param_.str_" or "param_.vit_" or "param_.int_" or "param_.men_" or "param_.agi_" or "param_.tec_" or "param_.spd_" or "param_.luk_",
        _=>false
    };
    static void Item(DbItem __result){
        if(__result==null || !rows.TryGetValue(("DbItem",__result.IdNumber),out var fields))return;
        foreach(var e in fields.Values)switch(e.field){
            case "money_buy_" when __result.money_buy_==e.original:__result.money_buy_=e.value;break;
            case "money_sell_" when __result.money_sell_==e.original:__result.money_sell_=e.value;break;
            case "stock_max_" when __result.stock_max_==e.original:__result.stock_max_=(uint)e.value;break;
        }
    }
    static void Skill(DbSkill __result){
        if(__result==null || !rows.TryGetValue(("DbSkill",__result.IdNumber),out var fields))return;
        foreach(var e in fields.Values)switch(e.field){
            case "skill_power_" when __result.skill_power_==e.original:__result.skill_power_=(uint)e.value;break;
            case "break_power_" when __result.break_power_==e.original:__result.break_power_=(uint)e.value;break;
            case "hit_count_" when __result.hit_count_==e.original:__result.hit_count_=(uint)e.value;break;
            case "cost_" when __result.cost_==e.original:__result.cost_=(uint)e.value;break;
        }
    }
    private static void Player(DbChara __result)=>Apply("DbCharaPlayer",__result);
    private static void Enemy(DbChara __result)=>Apply("DbCharaEnemy",__result);
    private static void Apply(string table,DbChara? row)
    {
        if(row==null || !rows.TryGetValue((table,row.IdNumber),out var fields))return;
        var p=row.Param;
        if(p==null)return;
        foreach(var e in fields.Values) {
            switch(e.field) {
                case "param_.hp_": if(p.hp_==e.original)p.hp_=e.value; break;
                case "param_.ap_base_": if(p.ap_base_==e.original)p.ap_base_=e.value; break;
                case "param_.ap_max_": if(p.ap_max_==e.original)p.ap_max_=e.value; break;
                case "param_.str_": if(p.str_==e.original)p.str_=e.value; break;
                case "param_.vit_": if(p.vit_==e.original)p.vit_=e.value; break;
                case "param_.int_": if(p.int_==e.original)p.int_=e.value; break;
                case "param_.men_": if(p.men_==e.original)p.men_=e.value; break;
                case "param_.agi_": if(p.agi_==e.original)p.agi_=e.value; break;
                case "param_.tec_": if(p.tec_==e.original)p.tec_=e.value; break;
                case "param_.spd_": if(p.spd_==e.original)p.spd_=e.value; break;
                case "param_.luk_": if(p.luk_==e.original)p.luk_=e.value; break;
            }
        }
    }
}
