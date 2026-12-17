using System;
using System.Reflection;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Svs.Extender;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

[assembly: AssemblyVersion("1.0.0.0")]

namespace Svs.FieldShadows;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Id,"Planeptune Studio · Field shadows 60 m","1.0.0")]
[BepInDependency(CorePlugin.Guid,">=1.0.0 <2.0.0")]
public sealed class FieldShadows : BasePlugin, IModPackage
{
    internal const string Id="local.svs.fieldshadows";
    internal static PackageContext? Context;
    public override void Load()
    {
        if(ModApi.Register(Id,1,this) && ModApi.GameBuild=="11797782")AddComponent<ShadowController>();
    }
    public void Start(PackageContext context)
    {
        if(context.Build=="11797782")Context=context;
    }
    public void Stop()
    {
        ShadowController.Restore();
        Context=null;
    }
}

public sealed class ShadowController : MonoBehaviour
{
    const float Distance=60f;
    static UniversalRenderPipelineAsset? applied;
    static float original;
    float next;
    bool failed;
    public ShadowController(IntPtr ptr):base(ptr){}

    internal static void Restore()
    {
        var current=applied;
        applied=null;
        if(current==null || current.shadowDistance!=Distance)return;
        current.shadowDistance=original;
        FieldShadows.Context?.Info($"field-shadows.restored|distance={current.shadowDistance}");
    }

    private void LateUpdate()
    {
        var context=FieldShadows.Context;
        if(context==null || failed || Time.unscaledTime<next)return;
        next=Time.unscaledTime+.15f;
        try {
            var field=DungeonMain.GetDungeonMain();
            if(field==null || BattleMain.Exists || TitleManager.GetTitleManager()!=null ||
                !field.IsReadyUI() || !field.IsEventEnd() || field.dungeon_pause_){
                Restore();
                return;
            }
            var asset=GraphicsSettings.currentRenderPipeline?.TryCast<UniversalRenderPipelineAsset>();
            if(applied!=null && applied!=asset)Restore();
            if(asset==null)return;
            if(applied!=null){
                // If another setting takes ownership, leave its value untouched.
                if(asset.shadowDistance!=Distance){
                    applied=null;
                    failed=true;
                    context.Info("field-shadows.disabled|changed externally");
                }
                return;
            }
            if(asset.shadowDistance<=Distance)return;
            original=asset.shadowDistance;
            applied=asset;
            asset.shadowDistance=Distance;
            context.Info($"field-shadows.applied|map={RpgCore.GetDungeonDatabase()?.IdNumber}|from={original}|distance={asset.shadowDistance}");
        }catch(Exception e){
            failed=true;
            Restore();
            context.Info("field-shadows.disabled|"+e.Message);
        }
    }
}
