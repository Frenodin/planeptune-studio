using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Svs.Extender;
using UnityEngine;
using HarmonyLib;
using SDU.PlatformPC;
using SDU;
using System.Collections.Generic;

[assembly: AssemblyVersion("1.5.0.0")]
namespace Svs.LuaHost;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("local.svs.studio.lua","Planeptune Lua","1.5.0")]
[BepInDependency("local.svsfix")]
[BepInDependency(CorePlugin.Guid,">=1.0.0 <2.0.0")]
public sealed class ScriptPlugin:BasePlugin, IModPackage {
    internal static Session? session;
    private static Harmony? hooks;
    public override void Load(){
        if(!ModApi.Register("svs.lua",1,this))throw new InvalidOperationException("Lua registration");
        AddComponent<ScriptPump>();
    }
    public void Start(PackageContext context){
        if(context.Build!="11797782" || !context.OnFieldEntered(Enter))return;
        var folder=Path.GetDirectoryName(GetType().Assembly.Location)!;
        hooks=new Harmony("local.svs.studio.lua.events");
        hooks.Patch(AccessTools.DeclaredMethod(typeof(ListLoadTaskPC),"ProcReadData"),prefix:new HarmonyMethod(typeof(ScriptPlugin),nameof(ReadSlot)));
        Hook(typeof(ListLoadTaskPC),"ProcComplete",nameof(Loaded));
        Hook(typeof(ListLoadTaskPC),"ProcError",nameof(Clear));
        Hook(typeof(TitleManager),"OpenTitle",nameof(Clear));
        Hook(typeof(TitleTitleScreenManager),"OpenNewGame",nameof(Clear));
        session=new Session(folder,context.Info,ScriptPump.Apply);
        if(!session.Any)return;
        Hook(typeof(GameSaveUtility),"SaveCopyTemporaryDataCallback",nameof(CaptureBooks));
        Hook(typeof(ListSaveTaskPC),"ProcWriteData",nameof(BeginManual));
        Hook(typeof(BackgroundSaveTaskPC),"ProcWriteData",nameof(BeginAuto));
        Hook(typeof(ListSaveTaskPC),"EndComplete",nameof(EndManual));
        Hook(typeof(BackgroundSaveTaskPC),"EndComplete",nameof(EndAuto));
        session.Capture=ScriptPump.Capture;
        ScriptPump.ConfigureConsole(folder,context.Info);
        ScriptPump.SetupPanels(session,hooks,context.Info);
        ScriptPump.SetupRoutes(session,hooks,context.Info);
        ScriptPump.SetupScenes(session,hooks,context.Info);
        ScriptPump.Setup(hooks);
        session.Emit("game.start",new {build=context.Build});
    }
    private static void Hook(Type type,string method,string handler){
        hooks!.Patch(AccessTools.Method(type,method),postfix:new HarmonyMethod(typeof(ScriptPlugin),handler));
    }
    private static string? reading;
    private static Dictionary<string,JsonElement>? copied;
    private static readonly Dictionary<IntPtr,(string Path,Dictionary<string,JsonElement>? Snapshot)> saving=new();
    private static void CaptureBooks()=>copied=session?.CopyBooks();
    private static void BeginManual(ListSaveTaskPC __instance)=>BeginSave(__instance.Pointer,__instance.save_path_);
    private static void BeginAuto(BackgroundSaveTaskPC __instance)=>BeginSave(__instance.Pointer,__instance.save_path_);
    private static void BeginSave(IntPtr task,string path){
        if(string.IsNullOrEmpty(path) || !Path.IsPathFullyQualified(path) || !path.EndsWith(".sav",StringComparison.OrdinalIgnoreCase) ||
            Path.GetFileName(Path.GetDirectoryName(path)) is not ("SAVELIST" or "SAVELISTAUTO"))return;
        if(!saving.ContainsKey(task))saving[task]=(path,copied??session?.CopyBooks());
        copied=null;
    }
    private static void EndManual(ListSaveTaskPC __instance)=>EndSave(__instance.Pointer);
    private static void EndAuto(BackgroundSaveTaskPC __instance)=>EndSave(__instance.Pointer);
    private static void EndSave(IntPtr task){
        if(saving.Remove(task,out var write))session?.SaveBooks(write.Path,write.Snapshot);
    }
    private static void ReadSlot(ListLoadTaskPC __instance){
        copied=null;
        if(!string.IsNullOrEmpty(__instance.load_path_))reading=__instance.load_path_;
    }
    private static void Loaded(ListLoadTaskPC __instance){
        string? path=reading??__instance.load_path_;
        reading=null;
        session?.Slot(!string.IsNullOrEmpty(path) && Path.IsPathFullyQualified(path) && File.Exists(path)?Path.GetFullPath(path):null);
    }
    private static void Clear(){reading=null;session?.Slot(null);}
    private static void Enter(uint id){
        if(session?.Any!=true)return;
        if(reading!=null && Path.IsPathFullyQualified(reading) && File.Exists(reading)){
            session.Slot(Path.GetFullPath(reading));reading=null;
        }
        ScriptPump.Field(id);
        if(id==0)session.Enter(0);
    }
    public void Stop(){
        copied=null;saving.Clear();
        ScriptPump.CloseConsole();
        hooks?.UnpatchSelf();hooks=null;
        ScriptPump.Reset();session?.Dispose();session=null;
    }
}

public sealed partial class ScriptPump:MonoBehaviour {
    public ScriptPump(IntPtr ptr):base(ptr){}
    private static string notice="";
    private static float until;
    private void Update(){
        var s=ScriptPlugin.session;
        if(s==null)return;
        if(s.Any)try{Poll(s);PollPanels(s);}catch(Exception e){s.Fault("poll",e);}
        s.Tick();
        try{ConsoleTick(s);}catch(Exception e){CloseConsole();s.Fault("console",e);}
    }
    private void OnGUI(){
        if(ScriptPlugin.session!=null)DrawPanels();
        if(notice.Length!=0 && Time.unscaledTime<until)GUI.Box(new Rect(30,45,Math.Min(580,Screen.width-60),48),notice);
    }
    internal static bool Apply(string op,JsonElement args){
        if(op=="ui.notify"){
            notice=args[0].GetString()!;
            until=Time.unscaledTime+4f;
            return true;
        }
        return Action(op,args);
    }
}
