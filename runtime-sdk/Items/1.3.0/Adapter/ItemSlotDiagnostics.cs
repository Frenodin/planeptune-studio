using System;
using System.IO;
using System.Threading;
using BepInEx.Logging;
using HarmonyLib;
using SDU.PlatformPC;

namespace Svs.Items;

internal static class ItemSlotDiagnostics
{
    private static Harmony? hooks;
    private static ManualLogSource? log;
    private static volatile string? readingSlot;
    private static string? pendingSlot;

    internal static void Start(ManualLogSource output)
    {
        log = output;
        hooks = new Harmony(ItemAdapter.Guid + ".slot");
        try {
            Watch(typeof(ListLoadTaskPC), "ProcReadData", nameof(Reading));
            Watch(typeof(ListLoadTaskPC), "ProcComplete", nameof(Loaded));
            Watch(typeof(ListLoadTaskPC), "ProcError", nameof(Clear));
            Watch(typeof(TitleManager), "OpenTitle", nameof(Clear));
            Watch(typeof(TitleTitleScreenManager), "OpenNewGame", nameof(Clear));
        } catch (Exception ex) {
            output.LogWarning($"items.slot-check-unavailable|{ex.GetType().Name}|{ex.Message}");
            Stop();
        }
    }

    private static void Watch(Type type, string method, string callback)
    {
        var target = AccessTools.DeclaredMethod(type, method) ?? throw new MissingMethodException(type.FullName, method);
        hooks!.Patch(target, prefix: new HarmonyMethod(typeof(ItemSlotDiagnostics), callback));
    }

    private static void Reading(ListLoadTaskPC __instance)
    {
        readingSlot = Path.GetFileName(__instance.load_path_);
        Interlocked.Exchange(ref pendingSlot, null);
    }

    private static void Loaded(ListLoadTaskPC __instance)
    {
        string? filename = Path.GetFileName(__instance.load_path_);
        if (string.IsNullOrEmpty(filename)) filename = readingSlot;
        if (!string.IsNullOrEmpty(filename)) {
            Interlocked.Exchange(ref pendingSlot, filename);
            log?.LogInfo($"items.slot-loaded|slot={filename}");
        }
        readingSlot = null;
    }

    private static void Clear()
    {
        readingSlot = null;
        Interlocked.Exchange(ref pendingSlot, null);
    }

    internal static void Check(DbLibItem? items)
    {
        string? slot = Volatile.Read(ref pendingSlot);
        if (string.IsNullOrEmpty(slot) || items == null) return;
        try {
            var dungeon = DungeonMain.GetDungeonMain();
            bool ready = (dungeon?.unit_control_ != null && dungeon.IsReadyUI() && dungeon.IsEventEnd()) ||
                (WorldManager.GetWorldManager() != null && DbPlayerCore.GetNowGamePartID() == GamePartID.WORLD && RpgCore.IsReadyWorldSystem());
            if (!ready || DbPlayerCore.GetPlayerSave() == null) return;
            var table = DbPlayerCore.GetHaveItemSave();
            if (table == null) return;
            uint count = DbPlayerCore.GetHaveItemCount();
            int unresolved = 0;
            for (int i = 0; i < count; i++) {
                var row = table[i];
                if (row == null || row.ID == 0 || row.Stock == 0 || items.SearchData(row.ID, false) != null) continue;
                unresolved++;
                log!.LogWarning($"items.unresolved-stock|slot={slot}|id={row.ID}|stock={row.Stock}|В инвентаре есть предмет без активного определения. Для доступа к нему верните совместимый пакет с этим ID.");
            }
            log!.LogInfo($"items.slot-checked|slot={slot}|entries={count}|unresolved={unresolved}");
        } catch (Exception ex) {
            log?.LogWarning($"items.slot-check-unavailable|slot={slot}|{ex.GetType().Name}|{ex.Message}");
        }
        Interlocked.CompareExchange(ref pendingSlot, null, slot);
    }

    internal static void Stop()
    {
        hooks?.UnpatchSelf();
        hooks = null;
        log = null;
        Clear();
    }
}
