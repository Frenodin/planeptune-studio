using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;

// Animation events can name the actor's original skill even when a different learned
// skill occupies its slot. Bind only the native event for that same actor and action.
[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("local.svs.studio.skillassignments","Planeptune Studio · Skill assignments","1.0.0")]
public sealed class StudioSkillAssignments : BasePlugin
{
    public sealed class Binding
    {
        public uint hero {get;set;}
        public uint skill {get;set;}
        public uint unlock {get;set;}
        public bool exe {get;set;}
        public uint[] originals {get;set;}=Array.Empty<uint>();
    }

    private static readonly Dictionary<(uint,uint),Binding> bindings=new();
    private static readonly Dictionary<IntPtr,BattlePlayerProduction> active=new();
    private static readonly Dictionary<uint,HashSet<uint>> exeSkills=new();

    public override void Load()
    {
        string path=Path.Combine(Path.GetDirectoryName(typeof(StudioSkillAssignments).Assembly.Location)!, "assignments.json");
        foreach (var binding in JsonSerializer.Deserialize<Binding[]>(File.ReadAllText(path))!) {
            bindings.Add((binding.hero,binding.skill),binding);
            if (!binding.exe) continue;
            if (!exeSkills.TryGetValue(binding.hero,out var ids)) exeSkills.Add(binding.hero,ids=new HashSet<uint>());
            ids.UnionWith(binding.originals); ids.Add(binding.skill);
        }
        var hooks=new Harmony("local.svs.studio.skillassignments");
        HarmonyMethod Hook(string method)=>new HarmonyMethod(typeof(StudioSkillAssignments),method);
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattlePlayerProduction),"SetUseSkill"),postfix:Hook(nameof(Selected)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattlePlayerProduction),"ResetUseSkillData"),postfix:Hook(nameof(Reset)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleDamageCalculate),"Damage"),prefix:Hook(nameof(Resolve)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleMain),"EndBattle"),postfix:Hook(nameof(Clear)));
        if (exeSkills.Count!=0) {
            hooks.Patch(AccessTools.DeclaredMethod(typeof(DbCharaStatus),"UpdateStatusPlayer"),postfix:Hook(nameof(RefreshExe)));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(DbCharaStatus),"GetExeDriveSkill"),postfix:Hook(nameof(StatusExe)));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgUnit),"GetExeDriveSkill"),postfix:Hook(nameof(UnitExe)));
        }
    }

    private static void Selected(BattlePlayerProduction __instance,DbSkill __0)
    {
        var unit=__instance.RpgUnit;
        if (unit==null) return;
        if (__0!=null && bindings.TryGetValue((unit.GetCharaData().IdNumber,__0.IdNumber),out var binding) && !binding.exe) active[unit.Pointer]=__instance;
        else active.Remove(unit.Pointer);
    }

    private static void Reset(BattlePlayerProduction __instance)
    {
        if (__instance.RpgUnit is {} unit) active.Remove(unit.Pointer);
    }

    private static void Clear()=>active.Clear();

    // The slot stores a learned unlock. Character status caches may be rebuilt when entering battle.
    private static DbSkill? SelectedExe(DbCharaStatus? status,DbSkill? native)
    {
        if (status==null || native==null || !exeSkills.TryGetValue(status.GetCharaID(),out var ids) || !ids.Contains(native.IdNumber)) return native;
        var save=status.GetCharaSave();
        if (save==null) return native;
        for (uint i=0;i<save.UnlockCount;i++) {
            var skill=DbCharaSaveAccessor.GetUnlockSkill(save,i);
            if (skill?.SkillType!=DefDatabase.SkillType.EXE_DRIVE) continue;
            if (!ids.Contains(skill.IdNumber)) return native;
            if (bindings.TryGetValue((status.GetCharaID(),skill.IdNumber),out var binding) &&
                binding.unlock!=DbCharaSaveAccessor.GetUnlockID(save,i)) return native;
            return skill;
        }
        return native;
    }

    private static void RefreshExe(DbCharaStatus __instance)
    {
        var native=__instance.database_exedrive_skill_;
        var selected=SelectedExe(__instance,native);
        if (selected!=null && selected.Pointer!=native?.Pointer) __instance.database_exedrive_skill_=selected;
    }

    private static void StatusExe(DbCharaStatus __instance,ref DbSkill __result)
    {
        __result=SelectedExe(__instance,__result)!;
    }
    private static void UnitExe(RpgUnit __instance,ref DbSkill __result)
    {
        if (__result!=null) __result=SelectedExe(__instance.GetCharaStatus(),__result)!;
    }

    private static void Resolve(RpgUnit __0,ref DbSkill __2)
    {
        if (__0==null || __2==null || !active.TryGetValue(__0.Pointer,out var owner) || owner==null ||
            owner.RpgUnit?.Pointer!=__0.Pointer || owner.NowSkill is not {} selected || selected.Pointer==__2.Pointer) return;
        if (!bindings.TryGetValue((__0.GetCharaData().IdNumber,selected.IdNumber),out var binding) ||
            Array.IndexOf(binding.originals,__2.IdNumber)<0 || selected.ActionName!=__2.ActionName) return;
        var grant=DbDataManager.SearchUnlock(binding.unlock);
        var save=__0.GetCharaStatus()?.GetCharaSave();
        if (grant!=null && grant.data_id_==selected.IdNumber && grant.key_chara_id_==binding.hero &&
            save!=null && DbCharaSaveAccessor.CheckUnlock(save,grant)) __2=selected;
    }
}
