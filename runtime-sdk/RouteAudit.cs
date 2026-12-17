using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using SDU.PlatformPC;
using UnityEngine;
using UnityEngine.ResourceManagement.ResourceProviders;

[BepInPlugin("local.svs.audit.routes", "SVS Route Audit", "1.0.0")]
[BepInDependency("local.svsfix.stand.saves")]
[BepInDependency("local.svsfix", BepInDependency.DependencyFlags.SoftDependency)]
public sealed class RouteAudit : BasePlugin
{
    private static string profile = "";
    private static BepInEx.Logging.ManualLogSource output = null!;
    private static readonly HashSet<string> observed = new(StringComparer.OrdinalIgnoreCase);
    private static bool checkedWrite;
    private static StreamWriter? resources;

    public override void Load()
    {
        if (!File.Exists(Path.Combine(Paths.GameRootPath, ".svs-audit-clone")))
            throw new InvalidOperationException("Требуется копия стенда эксперимента.");
        var saveSet = Environment.GetEnvironmentVariable("SVS_STAND_SINGLE_SAVE");
        bool story = saveSet == "benchmark" && (!string.IsNullOrEmpty(Environment.GetEnvironmentVariable("SVS_AUDIT_DIALOGUE")) ||
            !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("SVS_AUDIT_WORLD")));
        bool restart = saveSet == "1" && (!string.IsNullOrEmpty(Environment.GetEnvironmentVariable("SVS_AUDIT_COLD_RESTART")) ||
            !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("SVS_AUDIT_BASE_MOTION")) ||
            !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("SVS_AUDIT_CINEMA")));
        if (saveSet != "ladder" && !story && !restart)
            throw new InvalidOperationException("Для маршрута нужен профиль ladder.");
        profile = Path.GetFullPath(Path.Combine(Paths.GameRootPath, "test-saves-" + (restart ? "route" : saveSet)));
        output = Log;
        var after = new HarmonyMethod(typeof(RouteAudit), nameof(Observe)) {
            after = new[] { "local.svsfix.stand.saves" }, priority = Priority.Last
        };
        var harmony = new Harmony("local.svs.audit.routes");
        foreach (var method in new[] { "GetSaveDirectory", "GetSaveFilePath" })
            harmony.Patch(AccessTools.Method(typeof(SaveDataParamsPC), method), postfix: after);
        output.LogInfo($"PROFILE {profile}");
        var movement = Environment.GetEnvironmentVariable("SVS_AUDIT_MOVEMENT");
        if (!string.IsNullOrEmpty(movement)) MovementTrace.Install(harmony, movement, Log);
        var trace = Environment.GetEnvironmentVariable("SVS_AUDIT_RESOURCE_LOG");
        if (!string.IsNullOrEmpty(trace))
        {
            resources = new StreamWriter(new FileStream(trace, FileMode.CreateNew, FileAccess.Write, FileShare.Read));
            resources.AutoFlush = true;
            resources.WriteLine("frame\tevent\tkey\tinternal_id");
            foreach (var provider in new[] { typeof(AssetBundleProvider), typeof(BundledAssetProvider) })
                harmony.Patch(AccessTools.DeclaredMethod(provider, "Provide"),
                    prefix: new HarmonyMethod(typeof(RouteAudit), nameof(Request)));
            AddComponent<LoadedBundles>();
        }
    }

    private static void Request(ProvideHandle __0)
    {
        var location = __0.Location;
        Record("request", location.PrimaryKey, location.InternalId);
    }

    internal static void Record(string kind, string key, string value)
    {
        if (resources == null) return;
        lock (resources) resources.WriteLine($"{Time.frameCount}\t{kind}\t{key}\t{value}");
    }

    private static void Observe(MethodBase __originalMethod, string __result)
    {
        if (string.IsNullOrEmpty(__result)) return;
        var resolved = Path.GetFullPath(__result);
        var relative = Path.GetRelativePath(profile, resolved);
        if (Path.IsPathRooted(relative) || relative == ".." || relative.StartsWith(".." + Path.DirectorySeparatorChar))
            throw new IOException($"Маршрут вне тестового профиля: {resolved}");
        if (observed.Add(__originalMethod.Name + "|" + resolved))
            output.LogInfo($"ROUTE {__originalMethod.Name} {resolved}");
        if (!checkedWrite && Directory.Exists(resolved))
        {
            var payload = Guid.NewGuid().ToString("N");
            var marker = Path.Combine(resolved, "svs-audit-" + payload + ".probe");
            using (var f = new FileStream(marker, FileMode.CreateNew, FileAccess.Write))
            using (var w = new StreamWriter(f)) w.Write(payload);
            if (File.ReadAllText(marker) != payload) throw new IOException(marker);
            checkedWrite = true;
            output.LogInfo($"WRITE_READ {marker}");
        }
    }
}

public sealed class LoadedBundles : MonoBehaviour
{
    private readonly HashSet<string> listed = new(StringComparer.Ordinal);
    private float next;
    public LoadedBundles(IntPtr handle) : base(handle) { }
    private void Update()
    {
        if (Time.unscaledTime < next) return;
        next = Time.unscaledTime + 2f;
        foreach (var bundle in AssetBundle.GetAllLoadedAssetBundles_Native())
            if (bundle != null && listed.Add(bundle.name)) RouteAudit.Record("loaded", bundle.name, "");
    }
}
