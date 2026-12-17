using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using Svs.Extender;
using UnityEngine;

[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.1.0.0")]
namespace Svs.Skills;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Guid, "SVS Skill Adapter", "1.1.0")]
[BepInDependency(CorePlugin.Guid, ">=1.0.0 <2.0.0")]
public sealed class SkillAdapter : BasePlugin, IModPackage
{
    public const string Guid = "local.svs.skills";
    private Harmony? hooks;
    public override void Load()
    {
        if (ModApi.Register("svs.skills", 1, this) && ModApi.GameBuild == "11797782") AddComponent<SkillMonitor>();
    }
    public void Start(PackageContext context)
    {
        SkillApi.Context = context;
        hooks = new Harmony(Guid);
        hooks.Patch(AccessTools.DeclaredMethod(typeof(DbCharaStatus), "UpdateStatusPlayer"),
            postfix: new HarmonyMethod(typeof(SkillApi), nameof(SkillApi.RefreshExeCache)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(DbCharaStatus), "GetExeDriveSkill"),
            postfix: new HarmonyMethod(typeof(SkillApi), nameof(SkillApi.StatusExe)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgUnit), "GetExeDriveSkill"),
            postfix: new HarmonyMethod(typeof(SkillApi), nameof(SkillApi.UnitExe)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattlePlayerProduction), "SetUseSkill"),
            postfix: new HarmonyMethod(typeof(ComboMotion), nameof(ComboMotion.Selected)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattlePlayerProduction), "ResetUseSkillData"),
            postfix: new HarmonyMethod(typeof(ComboMotion), nameof(ComboMotion.Reset)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleDamageCalculate), "Damage"),
            prefix: new HarmonyMethod(typeof(ComboMotion), nameof(ComboMotion.Resolve)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgCalculate), "ApplyCalcEffect"),
            prefix: new HarmonyMethod(typeof(HitRings), nameof(HitRings.Before)),
            postfix: new HarmonyMethod(typeof(HitRings), nameof(HitRings.After)));
    }
    public void Stop() { hooks?.UnpatchSelf(); ComboMotion.Clear(); HitRings.Clear(); SkillApi.Stop(); }
}

public sealed class SkillMonitor : MonoBehaviour
{
    public SkillMonitor(IntPtr ptr) : base(ptr) { }
    private double nextCheck;
    private void OnGUI() => ExeFlash.Draw();
    private void Update()
    {
        HitRings.Tick();
        double now = Time.realtimeSinceStartupAsDouble;
        if (now < nextCheck) return;
        nextCheck = now + .25;
        SkillApi.Refresh();
    }
}

public static partial class SkillApi
{
    private sealed class Entry
    {
        internal readonly string Key;
        internal readonly bool IsExe;
        internal uint PrototypeUnlockId;
        internal DbSkill? Skill;
        internal DbSkill? Prototype;
        internal DbUnlock? Unlock;
        internal DbString? Name, Description;
        internal Color Color;
        internal bool Attempted;
        internal Entry(string key, bool exe) { Key = key; IsExe = exe; }
    }
    private static readonly Dictionary<string, Entry> entries = new();
    private static readonly Dictionary<uint, Entry> effects = new();
    internal static PackageContext? Context;
    private static DbLibSkill? skills;
    private static DbLibUnlock? unlocks;
    private static DbStringLibrary? texts;
    private static IntPtr skillList, unlockList, textList;

    public static string RegisterComboStart(PackageContext owner, string key, string resource) => Register(owner, key, resource, false);
    public static string RegisterExeDrive(PackageContext owner, string key, string resource) => Register(owner, key, resource, true);
    private static string Register(PackageContext owner, string key, string resource, bool exe)
    {
        string id = owner.RegisterText(key, resource);
        entries.Add(id, new Entry(id, exe));
        return id;
    }

    private static void Append<T>(DbLibrary<T> lib, T row) where T : DbStructBase, new()
    {
        var list = lib.GetList();
        list.Add(row);
        try { if (lib.is_create_dictionary_) lib.datas_dictionary_.Add(row.IdNumber, row); }
        catch { list.Remove(row); throw; }
    }
    private static void Remove<T>(DbLibrary<T>? lib, T? row) where T : DbStructBase, new()
    {
        if (lib == null || row == null) return;
        var dict = lib.datas_dictionary_;
        if (dict != null && dict.ContainsKey(row.IdNumber) && dict[row.IdNumber].Pointer == row.Pointer)
            dict.Remove(row.IdNumber);
        lib.GetList()?.Remove(row);
    }
    private static DbString Text(uint id, string s) => new() {
        id_ = id, jpText_ = s, enText_ = s, chText_ = s, chs_text_ = s, krText_ = s
    };
    private static void Detach(Entry e)
    {
        if (e.Skill != null) effects.Remove(e.Skill.IdNumber);
        Remove(unlocks, e.Unlock); Remove(skills, e.Skill); Remove(texts, e.Description); Remove(texts, e.Name);
        e.Unlock = null; e.Skill = e.Prototype = null; e.Name = e.Description = null;
    }
    private static void Bind(Entry e, string json, DbLibSkill sl, DbLibUnlock ul, DbStringLibrary tl)
    {
        using var doc = JsonDocument.Parse(json);
        var j = doc.RootElement;
        uint Id(string key) { uint n = j.GetProperty(key).GetUInt32(); return n > 0 ? n : throw new InvalidDataException(key); }
        string Value(string key) => j.GetProperty(key).GetString() is string s && s.Trim().Length != 0 ? s : throw new InvalidDataException(key);
        uint sid = Id("skill"), uid = Id("unlock"), nid = Id("nameId"), did = Id("descriptionId");
        uint power = Id("power"), cost = j.GetProperty("cost").GetUInt32();
        if (e.IsExe ? cost != 0 : cost == 0) throw new InvalidDataException("Invalid AP cost for skill kind");
        var sourceUnlock = ul.SearchData(Id("prototypeUnlock"), false);
        if (sourceUnlock == null) throw new InvalidDataException("Missing prototype unlock");
        var source = DbUnlockAccessor.GetSkill(sourceUnlock);
        if (source == null || !(e.IsExe ? DbSkillAccessor.IsSkillTypeExeDrive(source) : DbSkillAccessor.IsComboStart(source)))
            throw new InvalidDataException("Prototype does not match the skill kind");
        e.PrototypeUnlockId = sourceUnlock.IdNumber;
        if (nid == did || sl.SearchData(sid, false) != null || ul.SearchData(uid, false) != null ||
            tl.SearchData(nid, false) != null || tl.SearchData(did, false) != null)
            throw new InvalidDataException("Occupied skill, unlock or text ID");
        string name = Value("name"), description = Value("description"), rgb = Value("ringRgb");
        if (rgb.Length != 6 || !uint.TryParse(rgb, System.Globalization.NumberStyles.AllowHexSpecifier,
            System.Globalization.CultureInfo.InvariantCulture, out uint color)) throw new InvalidDataException("Expected six RGB digits");
        e.Color = new Color(((color >> 16) & 255) / 255f, ((color >> 8) & 255) / 255f, (color & 255) / 255f);
        var skill = new DbSkill(source) { id_ = sid, name_id_ = nid, description_id_ = did, skill_power_ = power, cost_ = cost };
        var unlock = new DbUnlock(sourceUnlock) { id_ = uid, data_id_ = sid };
        var nameRow = Text(nid, name); var descRow = Text(did, description);
        try {
            Append(tl, nameRow); e.Name = nameRow;
            Append(tl, descRow); e.Description = descRow;
            Append(sl, skill); e.Skill = skill;
            Append(ul, unlock); e.Unlock = unlock;
            e.Prototype = source;
            if (DbDataManager.SearchSkill(sid)?.Pointer != skill.Pointer || DbUnlockAccessor.GetSkill(unlock)?.Pointer != skill.Pointer ||
                DbSkillAccessor.GetName(skill) != name || DbSkillAccessor.GetDescription(skill) != description)
                throw new InvalidDataException("Native skill, unlock or text lookup failed");
            effects.Add(sid, e);
            Context!.Info($"skills.bound|{e.Key}|skill={sid}|unlock={uid}|owner={unlock.key_chara_id_}|action={skill.ActionName}|cost={cost}|power={power}");
        } catch { Detach(e); throw; }
    }
    internal static void Refresh()
    {
        if (Context == null) return;
        var sl = DbDataManager.GetLibSkill(); var ul = DbDataManager.GetLibUnlock();
        var tl = DbStrManager.GetLibDataComponent(DbStrManager.ComponentList.DATABASE);
        var s = sl?.GetList(); var u = ul?.GetList(); var t = tl?.GetList();
        if (s == null || u == null || t == null || s.Count == 0 || u.Count == 0 || t.Count == 0) return;
        if (s.Pointer != skillList || u.Pointer != unlockList || t.Pointer != textList) {
            foreach (var e in entries.Values) { Detach(e); e.Attempted = false; }
            skills = sl; unlocks = ul; texts = tl;
            skillList = s.Pointer; unlockList = u.Pointer; textList = t.Pointer;
        }
        foreach (var e in entries.Values) {
            if (e.Attempted || !ModApi.TryGetText(e.Key, out string json)) continue;
            e.Attempted = true;
            try { Bind(e, json, sl!, ul!, tl!); }
            catch (Exception ex) { Context.Info($"skills.rejected|{e.Key}|{ex.Message}"); }
        }
    }
    public static bool Learn(string key)
    {
        Refresh();
        if (!entries.TryGetValue(key, out var e) || e.Unlock == null) return false;
        var save = DbPlayerCore.SearchPartyCharaSave(e.Unlock.key_chara_id_);
        if (save == null) return false;
        if (DbCharaSaveAccessor.CheckUnlock(save, e.Unlock)) return true;
        bool added = DbCharaSaveAccessor.AddUnlock(save, e.Unlock, true, false);
        return added && DbCharaSaveAccessor.CheckUnlock(save, e.Unlock);
    }
    internal static bool Ring(DbSkill? skill, out Color color)
    {
        color = default;
        if (skill == null || !effects.TryGetValue(skill.IdNumber, out var e) || skill.Pointer != e.Skill?.Pointer) return false;
        color = e.Color; return true;
    }
    internal static DbSkill? ResolveMotionHit(DbSkill? selected, DbSkill baked, uint character)
    {
        if (selected == null || !effects.TryGetValue(selected.IdNumber, out var e) || e.IsExe ||
            selected.Pointer != e.Skill?.Pointer || baked.Pointer != e.Prototype?.Pointer ||
            character != e.Unlock?.key_chara_id_) return null;
        return selected;
    }
    internal static void Stop()
    {
        foreach (var e in entries.Values) Detach(e);
        entries.Clear(); effects.Clear(); skills = null; unlocks = null; texts = null;
        skillList = unlockList = textList = IntPtr.Zero; Context = null;
    }
}
