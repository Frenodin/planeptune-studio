namespace Svs.Skills;

public static partial class SkillApi
{
    // Keep the preferred EXE first among the learned unlocks of this family.
    // Only the two EXE entries trade places. The game serializes this vector.
    private static int PreferredIndex(DbCharaSave save, Entry family)
    {
        var ids = save.Unlock;
        if (ids == null || save.UnlockCount > ids.Length) return -1;
        for (int i = 0; i < save.UnlockCount; i++) {
            uint id = ids[i];
            if (id == family.PrototypeUnlockId || Variant(family, id) != null) return i;
        }
        return -1;
    }

    private static Entry? Variant(Entry family, uint id)
    {
        foreach (var e in entries.Values)
            if (e.IsExe && e.Unlock?.IdNumber == id && e.PrototypeUnlockId == family.PrototypeUnlockId &&
                e.Unlock.key_chara_id_ == family.Unlock!.key_chara_id_) return e;
        return null;
    }

    private static DbSkill? Preferred(DbCharaStatus? status, DbSkill? native)
    {
        if (status == null || native == null) return native;
        foreach (var e in entries.Values) {
            if (!e.IsExe || e.Unlock == null || e.Prototype == null || e.Unlock.key_chara_id_ != status.GetCharaID() ||
                (native.Pointer != e.Prototype.Pointer && native.Pointer != e.Skill?.Pointer)) continue;
            var save = status.GetCharaSave();
            if (save == null) return native;
            int i = PreferredIndex(save, e);
            if (i < 0) return native;
            uint id = save.Unlock[i];
            return id == e.PrototypeUnlockId ? e.Prototype : Variant(e, id)?.Skill ?? native;
        }
        return native;
    }

    internal static void RefreshExeCache(DbCharaStatus __instance)
    {
        var cached = __instance.database_exedrive_skill_;
        var wanted = Preferred(__instance, cached);
        if (wanted != null && wanted.Pointer != cached?.Pointer) __instance.database_exedrive_skill_ = wanted;
    }

    internal static void StatusExe(DbCharaStatus __instance, ref DbSkill __result)
    {
        var wanted = Preferred(__instance, __result);
        if (wanted != null) __result = wanted;
    }

    internal static void UnitExe(RpgUnit __instance, ref DbSkill __result)
    {
        if (__result == null || !DbSkillAccessor.IsSkillTypeExeDrive(__result)) return;
        var wanted = Preferred(__instance.GetCharaStatus(), __result);
        if (wanted != null) __result = wanted;
    }

    public static bool SelectExeDrive(string key, bool useCustom)
    {
        Refresh();
        if (!entries.TryGetValue(key, out var e) || !e.IsExe || e.Unlock == null || e.Skill == null || e.Prototype == null) return false;
        var status = DbPlayerCore.GetPartyCharaStatus(e.Unlock.key_chara_id_);
        var save = status?.GetCharaSave();
        if (save == null) return false;
        int first = PreferredIndex(save, e);
        if (first < 0) return false;
        uint desired = useCustom ? e.Unlock.IdNumber : e.PrototypeUnlockId;
        var ids = save.Unlock;
        int at = first;
        while (at < save.UnlockCount && ids[at] != desired) at++;
        if (at == save.UnlockCount) return false;
        uint old = ids[first];
        var oldCache = status!.database_exedrive_skill_;
        bool committed = false;
        try {
            if (at != first) { ids[first] = desired; ids[at] = old; }
            var skill = useCustom ? e.Skill : e.Prototype;
            status.database_exedrive_skill_ = skill;
            committed = status.GetExeDriveSkill()?.Pointer == skill.Pointer;
            return committed;
        } finally {
            if (!committed) {
                if (at != first) { ids[first] = old; ids[at] = desired; }
                status.database_exedrive_skill_ = oldCache;
            }
        }
    }
}
