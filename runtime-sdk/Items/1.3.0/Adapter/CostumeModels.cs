using System;
using System.Collections.Generic;
using Game.UI.MainMenu.Equip.Local;
using HarmonyLib;
using UnityEngine;

namespace Svs.Items;

internal static class CostumeModels
{
    private static readonly Dictionary<uint, CostumeMesh> recipes = new();
    private sealed record Attachment(uint Item, GameObject Garment, Renderer? Original = null,
        Renderer? Replacement = null, MeshFilter? OriginalFilter = null, Mesh? NativeMesh = null);
    private readonly record struct Mount(int Root, DefDatabase.EquipSlot Slot);
    private static readonly Dictionary<Mount, Attachment> attached = new();
    private static readonly HashSet<Mount> visible = new();
    private static readonly List<Mount> expired = new();
    private sealed record FieldAppearance(uint Character, RpgUnit? Unit, float RetryAt);
    private static readonly Dictionary<uint, FieldAppearance> fieldAppearances = new();
    private static Harmony? hooks;
    private static GameUiMainMenuEquip3DModelView? view;
    private static uint previewCostume, previewArmor, previewWeapon, previewOwner;

    internal static void Bind(uint id, CostumeMesh recipe)
    {
        if (hooks == null) {
            var h = new Harmony(ItemAdapter.Guid + ".costumes");
            try {
                foreach (string method in new[] {"ControlSlotList", "ControlItemList"}) {
                    var target = AccessTools.DeclaredMethod(typeof(GameUiMainMenuEquipController), method)
                        ?? throw new MissingMethodException(method);
                    h.Patch(target, postfix: new HarmonyMethod(typeof(CostumeModels),
                        method == "ControlItemList" ? nameof(ItemCursor) : nameof(SlotCursor)));
                }
                var setup = AccessTools.DeclaredMethod(typeof(RpgUnit), "SetupEventModel",
                    new[] { typeof(DbChara), typeof(DefDatabase.TransLevel) }) ?? throw new MissingMethodException("SetupEventModel");
                h.Patch(setup, postfix: new HarmonyMethod(typeof(CostumeModels), nameof(EventModelCreated)));
                hooks = h;
            } catch { h.UnpatchSelf(); throw; }
        }
        try { recipe.Prepare(); recipes.Add(id, recipe); }
        catch { recipe.Release(); throw; }
    }

    private static void SlotCursor(GameUiMainMenuEquipController __instance) => SetView(__instance, false);
    private static void ItemCursor(GameUiMainMenuEquipController __instance) => SetView(__instance, true);

    private static void SetView(GameUiMainMenuEquipController ctl, bool selecting)
    {
        var access = ctl.Access;
        var status = access?.GetSelectCharaStatus();
        view = access?.ModelView;
        if (status == null || view == null) { previewOwner = previewCostume = previewArmor = previewWeapon = 0; return; }
        previewOwner = status.GetCharaID();
        previewCostume = status.GetEquipItemID(DefDatabase.EquipSlot.COSTUME);
        previewArmor = status.GetEquipItemID(DefDatabase.EquipSlot.ARMOR);
        previewWeapon = status.GetEquipItemID(DefDatabase.EquipSlot.WEAPON);
        if (!selecting) return;
        uint candidate = access!.ItemList?.GetSelectData()?.DatabaseItem?.IdNumber ?? 0;
        switch (access.GetSelectEquipSlot()) {
            case DefDatabase.EquipSlot.COSTUME: previewCostume = candidate; break;
            case DefDatabase.EquipSlot.ARMOR: previewArmor = candidate; break;
            case DefDatabase.EquipSlot.WEAPON: previewWeapon = candidate; break;
        }
    }

    internal static void Refresh()
    {
        if (recipes.Count == 0 && attached.Count == 0) return;
        visible.Clear();
        var dungeon = DungeonMain.GetDungeonMain();
        if (dungeon != null) {
            VisitUnit(dungeon.unit_control_?.GetRpgUnit(), true);
            var party = dungeon.unit_party_list_;
            if (party != null) foreach (var member in party) VisitUnit(member?.GetRpgUnit(), true);
        }
        if (BattleMain.Exists && BattleMain.Instance.IsBattleStateMain()) {
            VisitUnit(BattleMain.Instance.MainPlayerProduction?.RpgUnit);
            var players = RpgCore.Exists ? RpgCore.GetListRpgUnitPlayer() : null;
            if (players != null) foreach (var player in players) VisitUnit(player);
        }
        if (view != null && view.gameObject.activeInHierarchy) {
            var model = view.GetCharaModel();
            var root = model?.GetModelObject();
            Present(root, previewOwner, previewCostume);
            Present(root, previewOwner, previewArmor);
            PresentWeapon(model, previewOwner, previewWeapon);
        }
        expired.Clear();
        foreach (var pair in attached) if (!visible.Contains(pair.Key)) expired.Add(pair.Key);
        foreach (Mount id in expired) Detach(id);
    }

    private static void VisitUnit(RpgUnit? unit, bool field = false)
    {
        if (unit == null || !unit.gameObject.activeInHierarchy) return;
        var character = unit.GetCharaData();
        if (character == null) return;
        var saved = DbPlayerCore.SearchPartyCharaSave(character.IdNumber);
        if (saved?.EquipSlot == null) return;
        var root = unit.GetModelObject();
        Present(root, character.IdNumber, saved.EquipSlot[(int)DefDatabase.EquipSlot.COSTUME]);
        Present(root, character.IdNumber, saved.EquipSlot[(int)DefDatabase.EquipSlot.ARMOR]);
        uint weapon = saved.EquipSlot[(int)DefDatabase.EquipSlot.WEAPON];
        PresentWeapon(unit.GetModelChara(), character.IdNumber, weapon);
        if (field && recipes.TryGetValue(weapon, out var recipe) && recipe.TransPrefab != null &&
            recipe.Character == character.IdNumber)
            PresentFieldWeapon(character, weapon);
    }

    // SVS Fix creates its field HDD display outside the native party. It uses SetupEventModel
    // on a separate RpgUnit and drives that unit's weapon visibility during field attacks.
    private static void EventModelCreated(RpgUnit __instance, DbChara __0)
    {
        if (__0 == null || __instance.gameObject.name != $"SVS Field HDD {__0.TransModelNum}") return;
        foreach (var recipe in recipes.Values) {
            if (recipe.Slot != DefDatabase.EquipSlot.WEAPON || recipe.TransPrefab == null || recipe.Character != __0.IdNumber) continue;
            fieldAppearances[__0.TransModelNum] = new FieldAppearance(__0.IdNumber, __instance, 0);
            return;
        }
    }

    internal static void RefreshFieldWeapons()
    {
        // A visible field actor is recreated asynchronously when the equipment menu closes.
        // Check its right-hand socket every frame so the very first attack uses its new mesh.
        foreach (var field in fieldAppearances.Values) {
            var unit = field.Unit;
            if (unit == null || !unit.gameObject.activeInHierarchy || !unit.IsModelSetup()) continue;
            var slots = DbPlayerCore.SearchPartyCharaSave(field.Character)?.EquipSlot;
            if (slots == null) continue;
            uint item = slots[(int)DefDatabase.EquipSlot.WEAPON];
            var model = unit.GetModelChara();
            if (model == null) continue;
            if (recipes.TryGetValue(item, out var recipe) && recipe.TransPrefab != null) {
                PresentWeapon(model, field.Character, item);
            } else {
                var host = model.GetAttach(DbModel.ModelAttach.AttachIndex.WEAPON_RIGHT_01)?.GetModelObject();
                if (host == null) continue;
                var mount = new Mount(host.GetInstanceID(), DefDatabase.EquipSlot.WEAPON);
                if (attached.ContainsKey(mount)) Detach(mount);
            }
        }
    }

    private static void PresentFieldWeapon(DbChara owner, uint weapon)
    {
        uint model = owner.TransModelNum;
        if (model == 0) return;
        if (!fieldAppearances.TryGetValue(model, out var cached) || cached.Unit == null) {
            float now = Time.unscaledTime;
            if (cached != null && now < cached.RetryAt) return;
            var display = GameObject.Find($"SVS Field HDD {model}")?.GetComponent<RpgUnit>();
            cached = new FieldAppearance(owner.IdNumber, display, now + 1);
            fieldAppearances[model] = cached;
        }
        var unit = cached.Unit;
        if (unit != null && unit.gameObject.activeInHierarchy && unit.IsModelSetup())
            PresentWeapon(unit.GetModelChara(), owner.IdNumber, weapon);
    }

    private static Transform? Find(Transform parent, string name, bool prefab = false)
    {
        if (parent.name == name || (prefab && parent.name == name + "(Clone)")) return parent;
        for (int i = 0; i < parent.childCount; i++) {
            var found = Find(parent.GetChild(i), name, prefab);
            if (found != null) return found;
        }
        return null;
    }

    private static void Present(GameObject? root, uint character, uint item)
    {
        if (root == null || !root.activeInHierarchy || !recipes.TryGetValue(item, out var recipe) || recipe.Character != character) return;
        var id = new Mount(root.GetInstanceID(), recipe.Slot);
        visible.Add(id);
        if (attached.TryGetValue(id, out var old)) {
            if (old.Item == item && old.Garment != null && old.Garment.transform.IsChildOf(root.transform)) return;
            Detach(id);
        }
        var body = Find(root.transform, recipe.Prefab, true);
        var joint = body == null ? null : Find(body, recipe.Bone);
        if (joint == null) return;
        int layer = body!.GetComponentInChildren<SkinnedMeshRenderer>(true)?.gameObject.layer ?? body.gameObject.layer;
        attached.Add(id, new Attachment(item, recipe.Attach(joint, layer)));
    }

    private static void PresentWeapon(DbModelChara? model, uint character, uint item)
    {
        if (model == null || !recipes.TryGetValue(item, out var recipe) || recipe.Character != character ||
            recipe.Slot != DefDatabase.EquipSlot.WEAPON) return;
        var host = model.GetAttach(DbModel.ModelAttach.AttachIndex.WEAPON_RIGHT_01)?.GetModelObject();
        if (host == null) return;
        var id = new Mount(host.GetInstanceID(), recipe.Slot);
        visible.Add(id);
        if (attached.TryGetValue(id, out var old)) {
            if (old.Item == item && old.Garment != null && old.Original != null && old.Replacement != null &&
                old.OriginalFilter != null && old.OriginalFilter.sharedMesh == null &&
                old.Garment.transform.IsChildOf(host.transform)) {
                old.Replacement.enabled = old.Original.enabled;
                old.Replacement.forceRenderingOff = old.Original.forceRenderingOff;
                return;
            }
            Detach(id);
        }
        var prefab = Find(host.transform, recipe.Prefab, true);
        if (prefab == null && !string.IsNullOrEmpty(recipe.TransPrefab))
            prefab = Find(host.transform, recipe.TransPrefab!, true);
        var target = prefab == null ? null : Find(prefab, recipe.Bone);
        var original = target?.GetComponent<MeshRenderer>();
        var filter = target?.GetComponent<MeshFilter>();
        var nativeMesh = filter?.sharedMesh;
        if (original == null || filter == null || nativeMesh == null) return;
        var visual = recipe.Attach(target!, original.gameObject.layer);
        var replacement = visual.GetComponent<MeshRenderer>();
        replacement.enabled = original.enabled;
        replacement.forceRenderingOff = original.forceRenderingOff;
        // The game changes rendering flags even on hidden field props. Leave those flags
        // under game control and suppress only the native geometry of this instance.
        attached.Add(id, new Attachment(item, visual, original, replacement, filter, nativeMesh));
        filter.sharedMesh = null;
    }

    private static void Detach(Mount id)
    {
        var entry = attached[id];
        var obj = entry.Garment;
        if (obj != null) { obj.SetActive(false); UnityEngine.Object.Destroy(obj); }
        if (entry.OriginalFilter != null && entry.OriginalFilter.sharedMesh == null)
            entry.OriginalFilter.sharedMesh = entry.NativeMesh;
        attached.Remove(id);
    }

    internal static void Unbind(uint id)
    {
        if (!recipes.Remove(id, out var recipe)) return;
        expired.Clear();
        foreach (var pair in attached) if (pair.Value.Item == id) expired.Add(pair.Key);
        foreach (Mount key in expired) Detach(key);
        recipe.Release();
    }

    internal static void Stop()
    {
        hooks?.UnpatchSelf();
        hooks = null;
        fieldAppearances.Clear();
        view = null;
        previewOwner = previewCostume = previewArmor = previewWeapon = 0;
    }
}
