using System;
using System.IO;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.Rendering.Universal.Internal;

[assembly: AssemblyVersion("1.5.0.0")]
namespace Svs.Graphics;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("local.svs.graphics","Planeptune Studio Graphics","1.5.0")]
public sealed class StudioGraphics : BasePlugin
{
    internal static StudioGraphics? Owner;
    internal static Profile Field=null!,Battle=null!;
    internal sealed class Profile {
        internal readonly int shadow,msaa,scale,fps,aa,sharpness;
        internal readonly bool easu,adaptive;
        internal readonly int minScale,minShadow;
        internal readonly string mode;
        internal bool Custom => shadow+msaa+scale+fps+aa!=0;
        internal Profile(JsonElement settings,bool battle) {
            mode=battle?"battle":"field";
            var prefix=battle?"Battle":"";
            int Read(string key,params int[] list){
                if(!settings.TryGetProperty(prefix+key,out var item))return 0;
                if(!int.TryParse(item.GetString(),out int value)||Array.IndexOf(list,value)<0)
                    throw new InvalidDataException(prefix+key);
                return value;
            }
            shadow=Read("GraphicsShadow",0,40,60,100,150,200);
            msaa=Read("GraphicsMsaa",0,1,2,4,8);
            scale=Read("GraphicsScale",0,50,59,67,77,85,100);
            fps=Read("GraphicsFps",0,30,45,60,75,90,120,144,165,240);
            adaptive=Read("GraphicsDynamic",0,1)==1 && fps>0;
            minScale=Read("GraphicsMinScale",0,50,59,67,77,85,100);
            minShadow=Read("GraphicsMinShadow",0,40,60,100,150,200);
            aa=Read("GraphicsAA",0,1,2);
            easu=Read("GraphicsFsr",0,1)==1 && scale>0 && scale<100;
            if(easu && settings.TryGetProperty(prefix+"GraphicsRcas",out var strength) &&
               (!int.TryParse(strength.GetString(),out sharpness) || sharpness<0 || sharpness>100))
                throw new InvalidDataException(prefix+"GraphicsRcas");
        }
    }
    public override void Load()
    {
        try {
            var language=Environment.GetEnvironmentVariable("SVS_EDITOR_LANGUAGE_FILE");
            var directory=string.IsNullOrEmpty(language)?
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"SvsModManager"):
                Path.GetDirectoryName(language);
            string file=Path.Combine(directory!,"manager-settings.json");
            if(!File.Exists(file))return;
            using var doc=JsonDocument.Parse(File.ReadAllText(file));
            var settings=doc.RootElement;
            if(settings.GetProperty("format").GetString()!="1")return;
            Owner=this;
            try {
                bool Flag(string key)=>settings.TryGetProperty(key,out var v) && v.GetString()=="1";
                bool show=Flag("MonitorOverlay"), record=Flag("MonitorRecord");
                if(show || record){
                    PerformanceOverlay.Configure(directory!,show,record,
                        settings.TryGetProperty("language",out var lang) && lang.GetString()=="en");
                    AddComponent<PerformanceOverlay>();
                    Note($"monitor.active|overlay={show}|record={record}");
                }
            }catch(Exception e){Log.LogWarning("monitor.inactive|"+e.Message);}
            Field=new Profile(settings,false);
            Battle=new Profile(settings,true);
            if(!Field.Custom && !Battle.Custom){Log.LogInfo("graphics.stock");return;}
            AddComponent<GraphicsController>();
            Note($"graphics.request|field={Field.Custom}|battle={Battle.Custom}");
        }catch(Exception e){Log.LogWarning("graphics.inactive|"+e.Message);}
    }
    internal static void Note(string line)=>Owner?.Log.LogInfo(line);
}

public sealed class GraphicsController : MonoBehaviour
{
    public GraphicsController(IntPtr ptr):base(ptr){}
    StudioGraphics.Profile profile=null!;
    UniversalRenderPipelineAsset? asset;
    UniversalAdditionalCameraData? camera;
    FinalBlitPass? blit;
    Material? original,upscale;
    AssetBundle? bundle;
    float oldScale,oldShadow,next;
    int oldMsaa,oldFps,oldSync;
    AntialiasingMode oldAA;
    bool failed,fallback,logged;
    readonly float proof=Environment.GetEnvironmentVariable("SVS_STARTUP_TRACE")!=null &&
        Environment.GetEnvironmentVariable("SVS_FSR_PROOF")=="1"?1f:0f;
    internal static int ActiveRcas=-1,DynamicTarget;
    AdaptiveQuality? adaptive;
    double previous;
    void BeginQuality(){
        adaptive=null;
        DynamicTarget=0;
        if(!profile.adaptive)return;
        var topScale=profile.scale!=0?profile.scale:Math.Round(oldScale*100d,4);
        var topShadow=profile.shadow!=0?profile.shadow:oldShadow;
        adaptive=new AdaptiveQuality(profile.fps,topScale,topShadow,
            profile.minScale==0?59:profile.minScale,profile.minShadow==0?40:profile.minShadow);
        DynamicTarget=profile.fps;
        previous=Time.realtimeSinceStartupAsDouble;
    }
    void RestoreCamera(){
        ActiveRcas=-1;
        if(blit!=null && original!=null && blit.m_BlitMaterial==upscale)blit.m_BlitMaterial=original;
        if(camera!=null && profile.aa!=0)camera.antialiasing=oldAA;
        camera=null;blit=null;original=null;
    }
    void Restore(){
        RestoreCamera();
        adaptive=null;DynamicTarget=0;
        if(asset!=null){
            if(profile.scale!=0 || profile.adaptive)asset.renderScale=oldScale;
            if(profile.shadow!=0 || profile.adaptive)asset.shadowDistance=oldShadow;
            if(profile.msaa!=0)asset.msaaSampleCount=oldMsaa;
            if(profile.fps!=0){
                QualitySettings.vSyncCount=oldSync;
                Application.targetFrameRate=oldFps;
            }
            StudioGraphics.Note($"graphics.restored|scale={asset.renderScale}|shadow={asset.shadowDistance}|msaa={asset.msaaSampleCount}|mode={profile.mode}|fps={Application.targetFrameRate}|sync={QualitySettings.vSyncCount}");
        }
        asset=null;logged=false;
    }
    void BindFsr(UniversalAdditionalCameraData data){
        if(!profile.easu || fallback)return;
        try {
            if(SystemInfo.graphicsDeviceType!=GraphicsDeviceType.Direct3D11)throw new NotSupportedException("DX11 required");
            if(upscale==null){
                string path=Path.Combine(Path.GetDirectoryName(typeof(StudioGraphics).Assembly.Location)!,"Resources","studio-fsr.bundle");
                // Scene transitions can discard the detached material while the bundle remains loaded.
                if(bundle==null)bundle=AssetBundle.LoadFromFile(path);
                if(bundle==null)throw new IOException("Cannot open FSR bundle");
                var shader=bundle.LoadAsset<Shader>("assets/studioeasu.shader");
                if(shader==null||!shader.isSupported)throw new NotSupportedException("EASU shader unavailable");
                upscale=new Material(shader){hideFlags=HideFlags.HideAndDontSave};
            }
            var renderer=data.scriptableRenderer.TryCast<UniversalRenderer>();
            if(renderer==null || renderer.m_FinalBlitPass==null)throw new NotSupportedException("URP final blit unavailable");
            var pass=renderer.m_FinalBlitPass;
            if(blit==null || blit.Pointer!=pass.Pointer){
                if(blit!=null && blit.m_BlitMaterial==upscale)blit.m_BlitMaterial=original;
                blit=pass;
                original=pass.m_BlitMaterial;
                if(original==null)throw new NotSupportedException("No original material");
            }
            upscale.SetVector("_StudioOutput",new Vector4(Screen.width,Screen.height,proof,profile.sharpness/100f));
            blit.m_BlitMaterial=upscale;
        }catch(Exception ex){
            fallback=true;
            if(blit!=null && original!=null && blit.m_BlitMaterial==upscale)blit.m_BlitMaterial=original;
            StudioGraphics.Note("graphics.fsr-fallback|"+ex);
        }
    }
    static StudioGraphics.Profile? SelectProfile(){
        if(TitleManager.GetTitleManager()!=null)return null;
        if(BattleMain.Exists){
            var battle=BattleMain.Instance;
            return StudioGraphics.Battle.Custom && battle!=null && battle.IsBattleStateMain()
                ? StudioGraphics.Battle : null;
        }
        var field=DungeonMain.GetDungeonMain();
        return StudioGraphics.Field.Custom && field!=null && field.IsReadyUI() &&
            field.IsEventEnd() && !field.dungeon_pause_ ? StudioGraphics.Field : null;
    }
    private void LateUpdate(){
        if(failed)return;
        try {
            bool adjusted=false;
            if(adaptive!=null){
                double now=Time.realtimeSinceStartupAsDouble;
                adjusted=adaptive.Sample(now-previous,Application.isFocused && Time.timeScale>0);
                previous=now;
            }
            if(!adjusted && Time.unscaledTime<next)return;
            next=Time.unscaledTime+.15f;
            // Restore with the outgoing profile before touching the shared URP asset.
            var wanted=SelectProfile();
            var main=Camera.main;
            if(asset!=null && (profile!=wanted || main==null))Restore();
            if(wanted==null || main==null)return;
            profile=wanted;
            var current=GraphicsSettings.currentRenderPipeline?.TryCast<UniversalRenderPipelineAsset>();
            var data=main.GetComponent<UniversalAdditionalCameraData>();
            if(current!=asset)Restore();
            if(current==null || data==null){Restore();return;}
            if(asset==null){
                asset=current;
                oldScale=asset.renderScale;oldShadow=asset.shadowDistance;oldMsaa=asset.msaaSampleCount;
                oldFps=Application.targetFrameRate;oldSync=QualitySettings.vSyncCount;
            }
            if(!logged || camera!=data){
                RestoreCamera();camera=data;oldAA=data.antialiasing;logged=false;
                BeginQuality();adjusted=false;
            }
            float distance=adaptive==null?profile.shadow:(float)adaptive.Shadow;
            if((adaptive!=null || profile.shadow!=0) && asset.shadowDistance!=distance)asset.shadowDistance=distance;
            if(profile.msaa!=0 && asset.msaaSampleCount!=profile.msaa)asset.msaaSampleCount=profile.msaa;
            if(profile.aa!=0)
                data.antialiasing=profile.aa==1?AntialiasingMode.None:AntialiasingMode.SubpixelMorphologicalAntiAliasing;
            if(profile.fps!=0){
                if(QualitySettings.vSyncCount!=0)QualitySettings.vSyncCount=0;
                if(Application.targetFrameRate!=profile.fps)Application.targetFrameRate=profile.fps;
            }
            BindFsr(data);
            ActiveRcas=blit!=null && !fallback ? profile.sharpness : -1;
            float resolution=(adaptive==null?profile.scale:(float)adaptive.Scale)/100f;
            if((adaptive!=null || profile.scale!=0) && asset.renderScale!=resolution)asset.renderScale=resolution;
            if(adjusted && adaptive!=null)
                StudioGraphics.Note(FormattableString.Invariant($"graphics.dynamic|mode={profile.mode}|target={profile.fps}|fps={adaptive.Fps:F1}|step={adaptive.Level}|scale={asset.renderScale:F2}|shadow={asset.shadowDistance}"));
            if(!logged){
                logged=true;
                bool bound=blit!=null&&!fallback;
                StudioGraphics.Note(FormattableString.Invariant($"graphics.applied|shadow={asset.shadowDistance}|msaa={asset.msaaSampleCount}|scale={asset.renderScale}|fps={Application.targetFrameRate}|aa={data.antialiasing}|easu={bound}|rcas={(bound?profile.sharpness:0)}|mode={profile.mode}"));
            }
        }catch(Exception ex){
            failed=true;Restore();
            StudioGraphics.Note("graphics.disabled|"+ex);
        }
    }
    private void OnDestroy(){
        Restore();
        if(upscale!=null)UnityEngine.Object.Destroy(upscale);
        if(bundle!=null)bundle.Unload(true);
    }
}
