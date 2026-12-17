using System;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.Versioning;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using UnityEngine;

[assembly: AssemblyVersion("1.0.0.0")]
[assembly: TargetFramework(".NETCoreApp,Version=v6.0")]

namespace Svs.Extender;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Guid, "SVS Extender", Version)]
public sealed class CorePlugin : BasePlugin
{
    public const string Guid = "local.svs.extender";
    public const string Version = "1.0.0";

    public override void Load()
    {
        ModApi.Open(Log);
        ModApi.GameBuild = BuildProfile.Identify(Log);
        AddComponent<FieldMonitor>();
        IL2CPPChainloader.Instance.Finished += Finished;
    }

    private void Finished()
    {
        IL2CPPChainloader.Instance.Finished -= Finished;
        ModApi.StartPackages();
    }
}

public sealed class FieldMonitor : MonoBehaviour
{
    public FieldMonitor(IntPtr handle) : base(handle) { }
    private uint? lastMap;

    private void Update()
    {
        if (!ModApi.Listening) return;
        try {
            uint? map = ReadMap();
            if (map == lastMap) return;
            lastMap = map;
            if (map.HasValue) ModApi.PublishField(map.Value);
        } catch (Exception ex) {
            ModApi.DisableField(ex);
        }
    }

    // Keep game-specific calls off the execution path on an unrecognised build.
    [MethodImpl(MethodImplOptions.NoInlining)]
    private static uint? ReadMap()
    {
        var dungeon = DungeonMain.GetDungeonMain();
        if (dungeon == null || dungeon.unit_control_ == null) return null;
        var map = RpgCore.GetDungeonDatabase();
        return map != null && map.IdNumber > 0 ? map.IdNumber : null;
    }

    private void OnApplicationQuit() => ModApi.StopPackages();
}
