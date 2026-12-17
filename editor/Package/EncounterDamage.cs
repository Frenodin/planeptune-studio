using System;
using System.Collections.Generic;
using System.Text.Json;
using HarmonyLib;
using Planeptune.Rules;
using Svs.Extender;

namespace Svs.Editor;
internal static class EncounterDamage {
    static readonly Dictionary<uint,DamageFormula> rules=new();
    static Harmony? patch;
    static PackageContext? context;
    internal static void Register(PackageContext owner,uint id,JsonElement raw){
        int N(string k)=>raw.GetProperty(k).GetInt32();
        var rule=new DamageFormula{outgoing=N("outgoing"),incoming=N("incoming"),attack=N("attack"),
            defense=N("defense"),minimum=N("minimum"),maximum=N("maximum")};
        if(!rule.Valid())throw new FormatException("Damage formula");
        if(patch==null){
            patch=new Harmony(Encounter.Id+".damage");
            context=owner;
            patch.Patch(AccessTools.DeclaredMethod(typeof(RpgCalculate),"ApplyCalcEffect"),
                prefix:new HarmonyMethod(typeof(EncounterDamage),nameof(Scale)));
        }
        rules.Add(id,rule);
    }
    internal static void Clear(){rules.Clear();patch?.UnpatchSelf();patch=null;context=null;}
    static void Scale(RpgUnit __0,DbCalculateCharaResult __1){
        try{
            if(__0==null || __1==null || __1.Hp>=0 || __1.UseSkill?.SkillEffect!=DefDatabase.SkillEffect.ATTACK ||
               DbPlayerCore.GetNowGamePartID()!=GamePartID.BATTLE)return;
            var attacker=__1.UseCharaStatus;
            var victim=__0.GetCharaStatus();
            if(victim==null)return;
            uint from=attacker?.GetCharaID()??__1.UseChara?.IdNumber??0,to=victim.GetCharaID();
            rules.TryGetValue(from,out var source);
            rules.TryGetValue(to,out var target);
            if(source==null && target==null)return;
            bool magic=__1.UseSkill.AttackType==DefDatabase.AttackType.MAGIC;
            var p=attacker?.GetTotalParameter();
            var q=victim.GetTotalParameter();
            int power=(magic?p?.int_:p?.str_)??0,armor=magic?q.men_:q.vit_;
            int original=__1.Hp==int.MinValue?int.MaxValue:-__1.Hp;
            int value=DamageFormula.Compute(original,power,armor,source!,target!);
            __1.Hp=-value;
            if(Environment.GetEnvironmentVariable("SVS_AUDIT_DAMAGE_RULE")=="1")
                context?.Info($"damage|from={from}|to={to}|power={power}|armor={armor}|base={original}|result={value}");
        }catch(Exception e){context?.Info("damage.failed|"+e.Message);}
    }
}
