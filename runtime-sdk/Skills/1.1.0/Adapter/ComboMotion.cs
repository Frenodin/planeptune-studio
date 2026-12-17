using System;
using System.Collections.Generic;

namespace Svs.Skills;

internal static class ComboMotion
{
    // Stock melee animation events carry the prototype skill. Scope the replacement
    // to the current move of its actual performer, including each hit in that move.
    private static readonly Dictionary<IntPtr, BattlePlayerProduction> active = new();
    internal static void Selected(BattlePlayerProduction __instance, DbSkill __0)
    {
        var unit = __instance.RpgUnit;
        if (unit == null) return;
        if (SkillApi.Ring(__0, out _)) active[unit.Pointer] = __instance;
        else active.Remove(unit.Pointer);
    }
    internal static void Reset(BattlePlayerProduction __instance)
    {
        var unit = __instance.RpgUnit;
        if (unit != null) active.Remove(unit.Pointer);
    }
    internal static void Resolve(RpgUnit __0, ref DbSkill __2)
    {
        if (__0 == null || __2 == null || !active.TryGetValue(__0.Pointer, out var owner)) return;
        if (owner == null || owner.RpgUnit?.Pointer != __0.Pointer) { active.Remove(__0.Pointer); return; }
        var skill = SkillApi.ResolveMotionHit(owner.NowSkill, __2, __0.GetCharaData().IdNumber);
        if (skill != null) __2 = skill;
    }
    internal static void Clear() => active.Clear();
}
