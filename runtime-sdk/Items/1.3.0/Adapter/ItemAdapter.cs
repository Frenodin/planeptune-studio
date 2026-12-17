using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.Versioning;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Svs.Extender;
using UnityEngine;

[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.3.0.0")]
[assembly: TargetFramework(".NETCoreApp,Version=v6.0")]

namespace Svs.Items;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Guid, "SVS Item Adapter", "1.3.0")]
[BepInDependency(CorePlugin.Guid, ">=1.0.0 <2.0.0")]
public sealed class ItemAdapter : BasePlugin, IModPackage
{
    public const string Guid = "local.svs.items";
    public override void Load()
    {
        if (ModApi.Register("svs.items", 1, this) && ModApi.GameBuild == "11797782") AddComponent<ItemMonitor>();
    }
    public void Start(PackageContext context)
    {
        ItemApi.Start(context);
        if (context.Build == "11797782") ItemSlotDiagnostics.Start(Log);
    }

    public void Stop()
    {
        ItemSlotDiagnostics.Stop();
        ItemApi.Stop();
    }
}

public sealed class ItemMonitor : MonoBehaviour
{
    public ItemMonitor(IntPtr handle) : base(handle) { }
    private double nextCheck;
    private void LateUpdate() => CostumeModels.RefreshFieldWeapons();

    private void Update()
    {
        double now = Time.realtimeSinceStartupAsDouble;
        if (now < nextCheck) return;
        nextCheck = now + .25;
        ItemApi.Refresh();
        ItemSlotDiagnostics.Check(ItemApi.BoundLibrary);
        CostumeModels.Refresh();
    }
}

public static class ItemApi
{
    private sealed class Entry
    {
        internal readonly string Key;
        internal readonly string? MeshKey;
        internal readonly DefDatabase.EquipSlot? Slot;
        internal int Vitality, Mentality, Strength, Intelligence;
        internal CostumeMesh? Mesh;
        internal uint Id, Prototype, NameId, DescriptionId;
        internal string Name = "", Description = "";
        internal DbItem? Row;
        internal DbString? NameRow, DescriptionRow;
        internal bool Disabled;
        internal Entry(string key, string? meshKey = null, DefDatabase.EquipSlot? slot = null)
        {
            Key = key;
            MeshKey = meshKey;
            Slot = slot;
        }
        internal void Parse(string json)
        {
            using var doc = JsonDocument.Parse(json);
            var value = doc.RootElement;
            if (value.GetProperty("format").GetInt32() != 1) throw new InvalidDataException("Unsupported item format");
            Id = value.GetProperty("id").GetUInt32();
            Prototype = value.GetProperty("prototype").GetUInt32();
            NameId = value.GetProperty("nameId").GetUInt32();
            DescriptionId = value.GetProperty("descriptionId").GetUInt32();
            Name = value.GetProperty("name").GetString() ?? "";
            Description = value.GetProperty("description").GetString() ?? "";
            if (Slot == DefDatabase.EquipSlot.ARMOR) {
                var armor = value.GetProperty("armor");
                Vitality = armor.GetProperty("vit").GetInt32();
                Mentality = armor.GetProperty("men").GetInt32();
            } else if (Slot == DefDatabase.EquipSlot.WEAPON) {
                var weapon = value.GetProperty("weapon");
                Strength = weapon.GetProperty("str").GetInt32();
                Intelligence = weapon.GetProperty("int").GetInt32();
            }
            if (Id == 0 || Prototype == 0 || NameId == 0 || DescriptionId == 0 || NameId == DescriptionId ||
                string.IsNullOrWhiteSpace(Name) || string.IsNullOrWhiteSpace(Description))
                throw new InvalidDataException("Invalid item ID, text ID or text");
        }
    }

    private static readonly Dictionary<string,Entry> entries = new(StringComparer.Ordinal);
    private static PackageContext? context;
    private static DbLibItem? itemLibrary;
    internal static DbLibItem? BoundLibrary => itemLibrary;
    private static DbStringLibrary? textLibrary;
    private static IntPtr itemList, textList;
    private static bool initialized;

    internal static void Start(PackageContext owner)
    {
        if (owner.Build == "11797782") context = owner;
        else owner.Info("items.disabled|unsupported-build");
    }

    public static string RegisterConsumable(PackageContext owner, string key, string resource)
    {
        string id = owner.RegisterText(key, resource);
        entries.Add(id, new Entry(id));
        return id;
    }

    public static string RegisterCostume(PackageContext owner, string key, string resource, string meshResource)
        => RegisterEquipment(owner, key, resource, meshResource, DefDatabase.EquipSlot.COSTUME);

    public static string RegisterArmor(PackageContext owner, string key, string resource, string meshResource)
        => RegisterEquipment(owner, key, resource, meshResource, DefDatabase.EquipSlot.ARMOR);

    public static string RegisterWeapon(PackageContext owner, string key, string resource, string meshResource)
        => RegisterEquipment(owner, key, resource, meshResource, DefDatabase.EquipSlot.WEAPON);

    private static string RegisterEquipment(PackageContext owner, string key, string resource, string meshResource, DefDatabase.EquipSlot slot)
    {
        string id = owner.RegisterText(key, resource);
        string meshKey = owner.RegisterText(key + ".mesh", meshResource);
        entries.Add(id, new Entry(id, meshKey, slot));
        return id;
    }

    private static void Reject(Entry entry, Exception reason)
    {
        entry.Disabled = true;
        context?.Info($"items.rejected|{entry.Key}|{reason.GetType().Name}|{reason.Message}");
    }

    private static void ReadDefinitions()
    {
        // All packages have completed Start before the first Unity update.
        var items = new Dictionary<uint,Entry>();
        var texts = new Dictionary<uint,Entry>();
        void Reserve(Dictionary<uint,Entry> ids, uint id, Entry e)
        {
            if (ids.TryAdd(id, e)) return;
            var reason = new InvalidDataException($"ID {id} requested by {ids[id].Key} and {e.Key}");
            Reject(ids[id], reason);
            Reject(e, reason);
        }
        foreach (var e in entries.Values) {
            try {
                if (!ModApi.TryGetText(e.Key, out string json)) throw new InvalidDataException("Inactive package");
                e.Parse(json);
                if (e.MeshKey != null) {
                    if (!ModApi.TryGetText(e.MeshKey, out string mesh)) throw new InvalidDataException("Missing equipment mesh");
                    e.Mesh = new CostumeMesh(e.Key, mesh, e.Slot!.Value);
                }
                Reserve(items, e.Id, e);
                Reserve(texts, e.NameId, e);
                Reserve(texts, e.DescriptionId, e);
            } catch (Exception ex) { Reject(e, ex); }
        }
        initialized = true;
    }

    private static DbString Text(uint id, string value) => new() {
        id_ = id, jpText_ = value, enText_ = value, chText_ = value, chs_text_ = value, krText_ = value
    };

    private static void Append<T>(DbLibrary<T> library, T row) where T : DbStructBase, new()
    {
        var list = library.GetList();
        list.Add(row);
        try {
            if (library.is_create_dictionary_) library.datas_dictionary_.Add(row.IdNumber, row);
        } catch { list.Remove(row); throw; }
    }

    private static void Remove<T>(DbLibrary<T>? library, T? row) where T : DbStructBase, new()
    {
        if (library == null || row == null) return;
        var dictionary = library.datas_dictionary_;
        if (dictionary != null && dictionary.ContainsKey(row.IdNumber) && dictionary[row.IdNumber].Pointer == row.Pointer)
            dictionary.Remove(row.IdNumber);
        library.GetList()?.Remove(row);
    }

    private static void Bind(Entry e, DbLibItem items, DbStringLibrary texts)
    {
        var prototype = items.SearchData(e.Prototype, false);
        if (prototype == null) throw new InvalidDataException($"Missing item prototype {e.Prototype}");
        if (e.Mesh == null) {
            if (!DbItemAccessor.IsCategoryTool(prototype)) throw new InvalidDataException($"Invalid consumable prototype {e.Prototype}");
        } else if (e.Slot == DefDatabase.EquipSlot.WEAPON) {
            if (!DbItemAccessor.IsCategoryWeapon(prototype) || DbItemAccessor.GetEquipCharaID(prototype) != e.Mesh.Character)
                throw new InvalidDataException($"Weapon prototype {e.Prototype} does not match the mesh character");
            var parts = DbItemAccessor.GetAttach(prototype)?.Parts;
            if (parts == null || parts.Length == 0 || parts[0].model_ != e.Mesh.BodyModel ||
                parts[0].locate_ != DbModel.LocateID.WEAPON_RIGHT_01)
                throw new InvalidDataException("Expected a matching right-hand weapon attachment");
        } else if (e.Slot == DefDatabase.EquipSlot.ARMOR) {
            if (!DbItemAccessor.IsCategoryArmor(prototype) || DbItemAccessor.GetEquipCharaID(prototype) != e.Mesh.Character)
                throw new InvalidDataException($"Armor prototype {e.Prototype} does not match the mesh character");
        } else if (!DbItemAccessor.IsCategoryCostume(prototype) || DbItemAccessor.GetEquipCharaID(prototype) != e.Mesh.Character ||
                   DbItemAccessor.GetCostumeModel(prototype) != e.Mesh.BodyModel) {
            throw new InvalidDataException($"Costume prototype {e.Prototype} does not match the mesh character and body");
        }
        if (items.SearchData(e.Id, false) != null || texts.SearchData(e.NameId, false) != null ||
            texts.SearchData(e.DescriptionId, false) != null) throw new InvalidDataException("Item or text ID is occupied");
        var item = new DbItem(prototype) { id_ = e.Id, name_id_ = e.NameId, description_id_ = e.DescriptionId };
        if (e.Slot is DefDatabase.EquipSlot.ARMOR or DefDatabase.EquipSlot.WEAPON) {
            var p = prototype.Param ?? throw new InvalidDataException("Equipment prototype has no parameters");
            bool armor = e.Slot == DefDatabase.EquipSlot.ARMOR;
            // DbParam is a reference. Own a separate record before changing bonuses.
            item.param_ = new DbParam {
                hp_ = p.hp_, ap_base_ = p.ap_base_, ap_max_ = p.ap_max_,
                str_ = armor ? p.str_ : e.Strength, int_ = armor ? p.int_ : e.Intelligence,
                vit_ = armor ? e.Vitality : p.vit_, men_ = armor ? e.Mentality : p.men_, agi_ = p.agi_,
                tec_ = p.tec_, spd_ = p.spd_, luk_ = p.luk_
            };
        }
        var name = Text(e.NameId, e.Name);
        var description = Text(e.DescriptionId, e.Description);
        int originalCount = items.DataCount;
        try {
            if (e.Mesh != null) CostumeModels.Bind(e.Id, e.Mesh);
            Append(texts, name);
            Append(texts, description);
            Append(items, item);
            if (DbDataManager.SearchItem(e.Id)?.Pointer != item.Pointer ||
                DbItemAccessor.GetDataName(item) != e.Name || DbItemAccessor.GetDataDescription(item) != e.Description)
                throw new InvalidDataException("Native item or text lookup failed");
        } catch {
            if (e.Mesh != null) CostumeModels.Unbind(e.Id);
            Remove(items, item); Remove(texts, description); Remove(texts, name);
            throw;
        }
        e.Row = item; e.NameRow = name; e.DescriptionRow = description;
        context!.Info($"items.bound|{e.Key}|id={e.Id}|prototype={e.Prototype}|rows={originalCount}->{items.DataCount}|name={e.Name}");
    }

    internal static void Refresh()
    {
        if (context == null) return;
        if (!initialized) ReadDefinitions();
        if (!DbDataManager.Exists || !DbStrManager.Exists || !DbDataManager.Instance.isSetup() || !DbStrManager.Instance.isSetup()) return;
        var items = DbDataManager.GetLibItem();
        var texts = DbStrManager.GetLibDataComponent(DbStrManager.ComponentList.DATABASE);
        if (items == null || texts == null || !items.IsUsable() || !texts.IsUsable()) return;
        var il = items.GetList();
        var tl = texts.GetList();
        if (il == null || tl == null || il.Count == 0 || tl.Count == 0) return;
        if (itemList == il.Pointer && textList == tl.Pointer) return;
        Unbind();
        itemLibrary = items; textLibrary = texts; itemList = il.Pointer; textList = tl.Pointer;
        foreach (var e in entries.Values) {
            if (e.Disabled) continue;
            try { Bind(e, items, texts); }
            catch (Exception ex) { Reject(e, ex); }
        }
    }

    public static bool Give(string key, int quantity)
    {
        if (!ModApi.TryGetText(key, out _) || quantity <= 0 || DbPlayerCore.GetPlayerSave() == null) return false;
        Refresh();
        if (!entries.TryGetValue(key, out var e) || e.Disabled || e.Row == null ||
            DbDataManager.SearchItem(e.Id)?.Pointer != e.Row.Pointer) return false;
        uint before = DbPlayerCore.GetHaveItemStock(e.Id);
        if ((long)before + quantity > e.Row.StockMax) return false;
        bool accepted = DbPlayerCore.AddHaveItem(e.Row, quantity, false);
        uint after = DbPlayerCore.GetHaveItemStock(e.Id);
        context!.Info($"items.give|{key}|id={e.Id}|quantity={quantity}|before={before}|after={after}|accepted={accepted}");
        return accepted && after == (long)before + quantity;
    }

    private static void Unbind()
    {
        foreach (var e in entries.Values) {
            if (e.Mesh != null) CostumeModels.Unbind(e.Id);
            Remove(itemLibrary, e.Row); Remove(textLibrary, e.NameRow); Remove(textLibrary, e.DescriptionRow);
            e.Row = null; e.NameRow = null; e.DescriptionRow = null;
        }
        itemLibrary = null; textLibrary = null; itemList = IntPtr.Zero; textList = IntPtr.Zero;
    }

    internal static void Stop() { Unbind(); CostumeModels.Stop(); entries.Clear(); context = null; initialized = false; }
}
