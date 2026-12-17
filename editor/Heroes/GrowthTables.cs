using System;
using System.Collections.Generic;
using System.Text.Json;
using HarmonyLib;

namespace Planeptune.Characters;

internal static partial class HeroProgression {
    static readonly Dictionary<uint,DbCharaLevelUp[]> tables=new();
    static uint GrowthTable(uint hero)=>75000000+hero;
    static void RegisterGrowth(uint hero,JsonElement data,Harmony hooks){
        if(data.GetArrayLength()!=99)throw new FormatException("Level count");
        var rows=new DbCharaLevelUp[99];
        long last=-1;
        int i=0;
        foreach(var row in data.EnumerateArray()){
            int At(int j){
                int v=row[j].GetInt32();
                return v>=0 && v<=99999?v:throw new FormatException("Growth stat");
            }
            long xp=row[0].GetInt64();
            if(row.GetArrayLength()!=10 || xp<=last || xp>int.MaxValue || (i==0 && xp!=0))throw new FormatException("Growth XP");
            last=xp;
            var param=new DbParam{hp_=At(1),str_=At(2),vit_=At(3),int_=At(4),men_=At(5),agi_=At(6),tec_=At(7),spd_=At(8),luk_=At(9)};
            rows[i]=new DbCharaLevelUp{id_=(uint)i+1,exp_=xp,param_=param};i++;
        }
        if(tables.Count==0){
            void Patch(string key,string method)=>hooks.Patch(AccessTools.DeclaredMethod(typeof(DbDataManager),key),
                prefix:new HarmonyMethod(typeof(HeroProgression),method));
            Patch("GetCharaLevelUpMax",nameof(LevelCount));
            Patch("GetCharaLevelUp",nameof(LevelAt));
            Patch("SearchCharaLevelUp",nameof(FindLevel));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(DbList),"CreateCharaLevelUpList",new[]{typeof(uint)}),
                prefix:new HarmonyMethod(typeof(HeroProgression),nameof(LevelTable)));
        }
        tables.Add(GrowthTable(hero),rows);
    }
    static bool LevelCount(uint __0,ref int __result){
        if(!tables.TryGetValue(__0,out var rows))return true;
        __result=rows.Length;return false;
    }
    static bool LevelAt(uint __0,int __1,ref DbCharaLevelUp? __result){
        if(!tables.TryGetValue(__0,out var rows))return true;
        __result=(uint)__1<rows.Length?rows[__1]:null;return false;
    }
    static bool FindLevel(uint __0,uint __1,ref DbCharaLevelUp? __result){
        if(!tables.TryGetValue(__0,out var rows))return true;
        __result=__1>=1 && __1<=rows.Length?rows[__1-1]:null;return false;
    }
    static bool LevelTable(uint __0,ref Il2CppSystem.Collections.Generic.List<DbCharaLevelUp>? __result){
        if(!tables.TryGetValue(__0,out var rows))return true;
        var list=new Il2CppSystem.Collections.Generic.List<DbCharaLevelUp>(rows.Length);
        foreach(var row in rows)list.Add(row);
        __result=list;return false;
    }
}
