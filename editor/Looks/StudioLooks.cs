using System;
using System.IO;
using System.Reflection;
using System.Collections;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using Svs.Extender;
using UnityEngine;
using Object=UnityEngine.Object;

namespace Planeptune.Looks;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Id,"Planeptune Studio · HDD looks","1.6.0")]
[BepInDependency(CorePlugin.Guid,">=1.0.0 <2.0.0")]
public sealed class StudioLooks:BasePlugin,IModPackage {
    public const string Id="local.svs.studio.looks";
    public override void Load(){ModApi.Register(Id,1,this);AddComponent<LookView>();}
    public void Start(PackageContext owner){
        if(owner.Build!="11797782")return;
        try{
            var folder=Path.Combine(Path.GetDirectoryName(typeof(StudioLooks).Assembly.Location)!,"Looks");
            if(!Directory.Exists(folder))return;
            if(LookSet.Read(folder)){
                LookView.Connect(null);
                return;
            }
            var files=Directory.GetFiles(folder,"look.json",SearchOption.AllDirectories);
            if(files.Length!=1 || new FileInfo(files[0]).Length>4096)throw new InvalidDataException("Expected a single look");
            using var doc=JsonDocument.Parse(File.ReadAllText(files[0]));
            var v=doc.RootElement;
            if(v.GetProperty("format").GetInt32()!=1 || v.GetProperty("build").GetString()!=owner.Build ||
               v.GetProperty("hero").GetUInt32()!=1 || v.GetProperty("form").GetString()!="HDD" ||
               v.GetProperty("model").GetString()!="C0110_001" || v.GetProperty("replace").GetString()!="A1000" ||
               v.GetProperty("asset").GetString()!="marker.diamond")throw new InvalidDataException("Incompatible look");
            LookView.Connect(v.GetProperty("slot").GetString());
        }catch(Exception e){LookView.Clear();owner.Info("look.skipped|"+e.Message);}
    }
    public void Stop(){LookView.Clear();}
}

// A1 supports the stock party leader only. No database or save mutations.
public sealed class LookView:MonoBehaviour {
    public LookView(IntPtr pointer):base(pointer){}
    static Harmony? bridge;
    static IDictionary? views;
    static FieldInfo? display,stock;
    static PropertyInfo? animating;
    static bool waiting;
    static GameObject? onModel,marker;
    static Renderer? original;
    static Mesh? mesh;
    static Material? ink;
    static string? slot;
    static int actorKey,retry;
    static bool inBattle;
    static void AfterField(IDictionary ___appearances){views=___appearances;}
    internal static void Connect(string? requested){
        try{
            foreach(var a in AppDomain.CurrentDomain.GetAssemblies()){
                var type=a.GetType("SvsFix.FieldHdd",false);
                if(type==null)continue;
                var entry=type.GetNestedType("Appearance",BindingFlags.NonPublic|BindingFlags.Public);
                if(entry==null || AccessTools.Field(type,"appearances")==null)break;
                display=AccessTools.Field(entry,"shown");
                animating=AccessTools.Property(entry,"Animating");
                stock=AccessTools.Field(entry,"Stock")??AccessTools.Field(entry,"<Stock>k__BackingField");
                if(display==null || stock==null)break;
                bridge=new Harmony(StudioLooks.Id+".field");
                bridge.Patch(AccessTools.Method(type,"LateUpdate"),postfix:new HarmonyMethod(typeof(LookView),nameof(AfterField)));
                break;
            }
        }catch(Exception e){Debug.LogWarning("StudioLooks field unavailable "+e.Message);}
        Select(requested);
    }
    internal static void Select(string? requested){
        Drop();
        slot=requested=="LOC_T01"?requested:null;
        if(!string.IsNullOrEmpty(requested) && slot==null)Debug.LogWarning("StudioLooks unsupported socket, original restored");
    }
    static void Drop(){
        LookSet.Restore();
        if(marker!=null){marker.SetActive(false);Object.Destroy(marker);}
        if(original!=null)original.forceRenderingOff=false;
        if(mesh!=null)Object.Destroy(mesh);
        if(ink!=null)Object.Destroy(ink);
        marker=null;original=null;mesh=null;ink=null;onModel=null;actorKey=0;retry=0;
    }
    internal static void Clear(){
        Select(null);
        LookSet.Clear();
        bridge?.UnpatchSelf();bridge=null;views=null;stock=null;display=null;animating=null;
    }
    static GameObject? Visible(bool battle,out int key){
        waiting=false;
        key=0;
        var field=battle?null:DungeonMain.GetDungeonMain();
        if(!battle && (field==null || !field.IsEventEnd() || field.battle_request_use_))return null;
        var actor=battle?BattleMain.Instance.MainPlayerProduction?.RpgUnit:field!.unit_control_?.GetRpgUnit();
        if(actor==null || !actor.gameObject.activeInHierarchy || actor.GetCharaData()==null ||
           !actor.IsModelSetup() || actor.IsModelChanging())return null;
        var hero=(int)actor.GetCharaData().IdNumber;
        if(!LookSet.Enabled && hero!=1)return null;
        key=actor.GetInstanceID();
        var root=actor.GetModelObject();
        if(!battle && views?[key] is {} entry && stock?.GetValue(entry) is GameObject source && source==root){
            root=display?.GetValue(entry) as GameObject;
            waiting=animating?.GetValue(entry) is true;
        }else if(!actor.IsTrans()){
            if(root!=null && root.name==$"C0{hero}00_001(Clone)")TransitionPlayer.Forget();
            return null;
        }
        if(root==null || !root.activeInHierarchy)return null;
        if(LookSet.Enabled)return LookSet.Matches(hero,root)?root:null;
        return root.name=="C0110_001(Clone)"?root:null;
    }
    static void Mount(GameObject model,int key,bool battle){
        Transform? at=null;
        foreach(var t in model.GetComponentsInChildren<Transform>(true)){
            if(t.name!=slot)continue;
            if(at!=null || t.parent==null || t.parent.name!="Character1_Head")return;
            at=t;
        }
        if(at==null)return;
        var part=at.Find("ModelAttach/A1000_001(Clone)");
        if(part==null || !part.gameObject.activeInHierarchy)return;
        var pieces=part.GetComponentsInChildren<Renderer>(true);
        if(pieces.Length!=1)return;
        var r=pieces[0];
        if(r==null || r.name!="A1000" || !r.enabled || r.forceRenderingOff || !r.gameObject.activeInHierarchy)return;
        var shader=Shader.Find("Sprites/Default");
        if(shader==null || !shader.isSupported)return;
        marker=new GameObject("StudioLooks.Diamond");
        marker.SetActive(false);
        marker.layer=r.gameObject.layer;
        marker.transform.SetParent(at,false);
        marker.transform.localPosition=new Vector3(0,.15f,0);
        // Vertex colours, double-sided sprite shader. Nothing borrowed from the original material.
        mesh=new Mesh{name="StudioLooks.Crest"};
        mesh.vertices=new[]{new Vector3(0,.116f,0),new Vector3(.085f,0,0),new Vector3(0,0,.065f),
            new Vector3(-.085f,0,0),new Vector3(0,0,-.065f),new Vector3(0,-.098f,0)};
        mesh.colors32=new[]{new Color32(246,255,255,255),new Color32(16,246,255,255),new Color32(0,147,255,255),
            new Color32(2,244,251,255),new Color32(0,163,238,255),new Color32(81,8,232,255)};
        mesh.triangles=new[]{0,2,1,0,3,2,0,4,3,0,1,4,5,1,2,5,2,3,5,3,4,5,4,1};
        mesh.RecalculateNormals();mesh.RecalculateBounds();
        ink=new Material(shader);
        marker.AddComponent<MeshFilter>().sharedMesh=mesh;
        marker.AddComponent<MeshRenderer>().sharedMaterial=ink;
        if(Visible(battle,out var current)!=model || current!=key || !r.enabled || r.forceRenderingOff){Drop();return;}
        onModel=model;actorKey=key;inBattle=battle;
        original=r;r.forceRenderingOff=true;marker.SetActive(true);
    }
    public void Update(){TransitionPlayer.ResetPose();}
    public void OnDisable(){TransitionPlayer.Stop();}
    public void LateUpdate(){
        if(slot==null && !LookSet.Enabled)return;
        try{
            bool battle=BattleMain.Exists;
            var model=Visible(battle,out var key);
            if(LookSet.Enabled){
                bool ready=model!=null && !waiting && !Game.UI.GameUiAccessor.IsDrawLoading() &&
                    (!battle || !BattleMain.Instance.MainPlayerProduction.IsExecTransPerformance());
                LookSet.Present(model,key,battle,ready);
                return;
            }
            if(actorKey!=0){
                if(model!=null && model==onModel && actorKey==key && inBattle==battle &&
                   marker!=null && original!=null && original.gameObject.activeInHierarchy && original.enabled &&
                   marker.transform.parent!=null && marker.transform.parent.name==slot &&
                   original.transform.IsChildOf(marker.transform.parent)){
                    if(!original.forceRenderingOff)original.forceRenderingOff=true;
                    return;
                }
                Drop();
            }
            if(model==null || Time.frameCount<retry)return;
            retry=Time.frameCount+12;
            Mount(model,key,battle);
        }catch(Exception e){
            LookSet.Clear();Select(null);
            Debug.LogWarning("StudioLooks disabled, original restored "+e.Message);
        }
    }
}
