using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Threading;
using System.Runtime.InteropServices;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Il2CppInterop.Runtime;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.InputSystem;

namespace Svs.Graphics;

// One immutable sample per window. No Unity calls from the sampler thread.
internal sealed class PerfSample {
    internal readonly string Phase,Context;
    internal readonly int Frames;
    internal readonly double Time,Duration,Max;
    internal double Cpu,Gpu=double.NaN,Ram,Vram=double.NaN;
    internal double Fps=>Frames/Duration;
    internal double Ms=>1000*Duration/Frames;
    internal PerfSample(string phase,int frames,double time,double duration,double max,string context){
        Context=context;
        Phase=phase;Frames=frames;Time=time;Duration=duration;Max=max;
    }
    internal static string Number(double n)=>double.IsFinite(n)?n.ToString("0.##",CultureInfo.InvariantCulture):"";
    internal string Csv()=>FormattableString.Invariant($"{Time:F6},{Phase},{Duration:F6},{Frames},{Fps:F3},{Ms:F4},{Max:F4},{Number(Cpu)},{Number(Gpu)},{Number(Ram)},{Number(Vram)},{Context}");
}

internal sealed class PerfSampler {
    readonly string? folder;
    readonly object gate=new();
    readonly Thread worker;
    PerfSample? pending;
    internal volatile PerfSample? Last;
    internal volatile string? Error;
    internal volatile bool Writing;
    bool stop;
    internal PerfSampler(string? folder){
        this.folder=folder;
        worker=new Thread(Run){Name="Planeptune performance",IsBackground=true};
        worker.Start();
    }
    internal bool Submit(PerfSample sample){
        lock(gate){
            if(pending!=null || stop)return false;
            pending=sample;Monitor.Pulse(gate);return true;
        }
    }
    internal void Close(){
        lock(gate){stop=true;Monitor.Pulse(gate);}
        worker.Join(300);
    }
    void Run(){
        GraphicsCounters? counters=null;
        StreamWriter? csv=null;
        try{
            using var process=Process.GetCurrentProcess();
            if(folder!=null){
                try{
                    Directory.CreateDirectory(folder);
                    string name="SVS-"+DateTime.UtcNow.ToString("yyyyMMdd-HHmmss-fff",CultureInfo.InvariantCulture)+"Z-"+process.Id+".csv";
                    csv=new StreamWriter(new FileStream(Path.Combine(folder,name),FileMode.CreateNew,FileAccess.Write,FileShare.Read));
                    csv.AutoFlush=true;
                    csv.WriteLine("elapsed_s,phase,duration_s,frames,fps,frame_ms,worst_ms,cpu_pct,gpu_3d_pct,ram_mib,vram_mib,focused,width,height,hz,vsync,limit,scale,shadow,msaa,aa,easu,rcas,main_pct,slow60,slow90,slow120,slow144,dynamic_target");
                    Writing=true;
                }catch(Exception e){Error="report: "+e.Message;csv?.Dispose();csv=null;}
            }
            try{counters=new GraphicsCounters();}catch(Exception e){Error="GPU: "+e.Message;}
            var clock=Stopwatch.StartNew();
            double previous=clock.Elapsed.TotalSeconds, cpu=process.TotalProcessorTime.TotalSeconds;
            while(true){
                PerfSample sample;
                lock(gate){
                    while(pending==null && !stop)Monitor.Wait(gate);
                    if(pending==null)return;
                    sample=pending;pending=null;
                }
                process.Refresh();
                double now=clock.Elapsed.TotalSeconds, used=process.TotalProcessorTime.TotalSeconds;
                sample.Cpu=Math.Clamp(100*(used-cpu)/(now-previous)/Environment.ProcessorCount,0,100);
                previous=now;cpu=used;
                sample.Ram=process.WorkingSet64/1048576d;
                if(counters!=null){
                    try{
                        counters.ReadProcessGpu(process.Id,out double gpu,out double bytes);
                        sample.Gpu=Math.Clamp(gpu,0,100);
                        sample.Vram=bytes/1048576d;
                    }catch(Exception e){Error="GPU: "+e.Message;}
                }
                if(csv!=null){
                    try{csv.WriteLine(sample.Csv());}
                    catch(Exception e){Error="report: "+e.Message;Writing=false;csv.Dispose();csv=null;}
                }
                Last=sample;
            }
        }catch(Exception e){Error="sampler: "+e.Message;}
        finally{
            Writing=false;counters?.Dispose();
            try{csv?.Dispose();}catch(Exception e){Error="report: "+e.Message;}
        }
    }
}

public sealed class PerformanceOverlay : MonoBehaviour {
    public PerformanceOverlay(IntPtr ptr):base(ptr){}
    static bool enabledHud,record,english;
    static string folder="";
    internal static void Configure(string root,bool show,bool write,bool en){
        folder=Path.Combine(root,"Performance");enabledHud=show;record=write;english=en;
    }
    PerfSampler? sampler;
    PerfSample? displayed;
    GameObject? panel;
    Font? font;
    Text? status,left,right;
    bool hidden,pressed,failed,uiFailed;
    string? warning;
    long start,last,window;
    int frames;
    double worst;
    string phase="";
    static string Phase(){
        if(BattleMain.Exists)return BattleMain.Instance!=null && BattleMain.Instance.IsBattleStateMain()?"battle":"transition";
        if(TitleManager.GetTitleManager()!=null)return "menu";
        var field=DungeonMain.GetDungeonMain();
        return field!=null && field.IsReadyUI() && field.IsEventEnd() && !field.dungeon_pause_?"field":"transition";
    }
    static RectTransform Box(Transform parent,string name,float x,float y,float width,float height){
        var rect=new GameObject(name,new[]{Il2CppType.Of<RectTransform>()}).GetComponent<RectTransform>();
        rect.SetParent(parent,false);
        rect.anchorMin=rect.anchorMax=rect.pivot=new Vector2(0,1);
        rect.anchoredPosition=new Vector2(x,-y);
        rect.sizeDelta=new Vector2(width,height);
        return rect;
    }
    static void Fill(RectTransform rect,Color color){
        var image=rect.gameObject.AddComponent<Image>();image.color=color;image.raycastTarget=false;
    }
    Text Label(Transform parent,string name,int x,int y,int width,int h,int size,Color color){
        var text=Box(parent,name,x,y,width,h).gameObject.AddComponent<Text>();
        text.font=font;text.fontSize=size;text.color=color;text.raycastTarget=false;
        text.alignment=TextAnchor.MiddleLeft;text.supportRichText=false;
        return text;
    }
    void CreatePanel(){
        panel=new GameObject("Planeptune.Performance",new[]{Il2CppType.Of<RectTransform>()});
        UnityEngine.Object.DontDestroyOnLoad(panel);
        var canvas=panel.AddComponent<Canvas>();canvas.renderMode=RenderMode.ScreenSpaceOverlay;canvas.sortingOrder=32760;
        var scaler=panel.AddComponent<CanvasScaler>();scaler.uiScaleMode=CanvasScaler.ScaleMode.ScaleWithScreenSize;
        scaler.referenceResolution=new Vector2(1600,900);scaler.matchWidthOrHeight=.5f;
        font=Resources.GetBuiltinResource<Font>("Arial.ttf");
        if(font==null)throw new InvalidOperationException("Missing HUD font");
        var bg=Box(panel.transform,"Metrics",16,16,342,112);
        Fill(bg,new Color(.048f,.055f,.16f,.89f));
        Fill(Box(bg,"Accent",0,0,3,112),new Color(.14f,.9f,1f));
        status=Label(bg,"Phase",14,3,316,24,15,new Color(.5f,.93f,1));
        left=Label(bg,"Load",14,26,128,80,19,Color.white);
        right=Label(bg,"Memory",146,26,188,80,19,Color.white);
        status.text="PLANEPTUNE  /  ...";displayed=null;
    }
    static string Metric(double value,string unit,string format="0")=>
        double.IsFinite(value)?value.ToString(format,CultureInfo.InvariantCulture)+unit:"—";
    void Draw(){
        var k=Keyboard.current;
        bool down=k!=null && k.f10Key.isPressed && (k.leftCtrlKey.isPressed||k.rightCtrlKey.isPressed);
        if(down && !pressed && Application.isFocused){
            hidden=!hidden;if(panel!=null)panel.SetActive(!hidden);
        }
        pressed=down;
        if(hidden)return;
        if(panel==null)CreatePanel();
        var s=sampler!.Last;
        if(s==null || s==displayed)return;
        displayed=s;
        var mode=s.Phase switch{
            "battle"=>english?"BATTLE":"БОЙ",
            "field"=>english?"FIELD":"ЛОКАЦИЯ",
            "menu"=>english?"MENU":"МЕНЮ",
            _=>english?"OTHER":"ПЕРЕХОД"
        };
        status!.text=mode+"   /   "+(record?(sampler.Writing?"REC":"REC !")+"   /   ":"")+"Ctrl+F10";
        left!.text=Metric(s.Fps," FPS","0.0")+"\nCPU  "+Metric(s.Cpu,"%","0.0")+"\nGPU  "+Metric(s.Gpu,"%","0.0");
        var mib=english?" MiB":" МиБ";
        right!.text=Metric(s.Ms,english?" ms":" мс","0.00")+"\nRAM  "+Metric(s.Ram,mib)+"\nVRAM  "+Metric(s.Vram,mib);
    }
    // Count frame budget misses in the game thread, rather than estimating them from window averages.
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentThread();
    [DllImport("kernel32.dll")] static extern bool GetThreadTimes(IntPtr handle,out long creation,out long exit,out long kernel,out long user);
    static long CpuTime()=>GetThreadTimes(GetCurrentThread(),out _,out _,out long kernel,out long user)?kernel+user:-1;
    int slow60,slow90,slow120,slow144;
    bool focused;
    long cpuStart;
    void BeginWindow(long now){
        window=now;frames=slow60=slow90=slow120=slow144=0;worst=0;
        focused=Application.isFocused;
        cpuStart=CpuTime();
    }
    string Context(double duration){
        long cpu=CpuTime();
        double main=cpuStart<0 || cpu<cpuStart ? -1 : Math.Min(100,(cpu-cpuStart)/100000d/duration);
        int width=Screen.width,height=Screen.height,hz=Screen.currentResolution.refreshRate;
        int sync=QualitySettings.vSyncCount,limit=Application.targetFrameRate;
        int scale=0,shadow=0,msaa=0,aa=0;
        if(phase=="field" || phase=="battle"){
            var asset=GraphicsSettings.currentRenderPipeline?.TryCast<UniversalRenderPipelineAsset>();
            if(asset!=null){
                scale=Mathf.RoundToInt(asset.renderScale*100);
                shadow=Mathf.RoundToInt(asset.shadowDistance);
                msaa=asset.msaaSampleCount;
            }
            var cam=Camera.main;
            var data=cam!=null ? cam.GetComponent<UniversalAdditionalCameraData>() : null;
            if(data!=null)aa=data.antialiasing==AntialiasingMode.None?1:
                data.antialiasing==AntialiasingMode.SubpixelMorphologicalAntiAliasing?2:0;
        }
        int rcas=GraphicsController.ActiveRcas;
        return FormattableString.Invariant($"{(focused?1:0)},{width},{height},{hz},{sync},{limit},{scale},{shadow},{msaa},{aa},{(rcas>=0?1:0)},{Math.Max(0,rcas)},{main:F2},{slow60},{slow90},{slow120},{slow144},{GraphicsController.DynamicTarget}");
    }
    void LateUpdate(){
        if(failed)return;
        try{
            long now=Stopwatch.GetTimestamp();
            if(sampler==null){
                sampler=new PerfSampler(record?folder:null);
                window=start=last=now;
            }
            var mode=Phase();
            if(mode!=phase){
                BeginWindow(now);phase=mode;
            }else{
                frames++;
                double dt=1000d*(now-last)/Stopwatch.Frequency;
                worst=Math.Max(worst,dt);
                if(record){
                    focused &= Application.isFocused;
                    if(dt>1100d/60)slow60++;
                    if(dt>1100d/90)slow90++;
                    if(dt>1100d/120)slow120++;
                    if(dt>1100d/144)slow144++;
                }
                if(now-window>=Stopwatch.Frequency/2 &&
                   sampler.Submit(new PerfSample(mode,frames,(now-start)/(double)Stopwatch.Frequency,
                        (now-window)/(double)Stopwatch.Frequency,worst,record?Context((now-window)/(double)Stopwatch.Frequency):""))){
                    BeginWindow(now);
                }
            }
            last=now;
            if(warning!=sampler.Error){warning=sampler.Error;StudioGraphics.Note("monitor.warning|"+warning);}
            if(enabledHud && !uiFailed){
                try{Draw();}catch(Exception ex){
                    uiFailed=true;if(panel!=null)UnityEngine.Object.Destroy(panel);
                    StudioGraphics.Note("monitor.hud-error|"+ex);
                }
            }
        }catch(Exception ex){failed=true;Shutdown();StudioGraphics.Note("monitor.failed|"+ex);}
    }
    void Shutdown(){
        sampler?.Close();sampler=null;
        if(panel!=null)UnityEngine.Object.Destroy(panel);
        panel=null;
    }
    void OnApplicationQuit(){failed=true;Shutdown();}
    void OnDestroy(){Shutdown();}
}
