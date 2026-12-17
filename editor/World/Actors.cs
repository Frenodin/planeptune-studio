using System;
using System.IO;
using System.Collections.Generic;
using System.Text.Json;
using HarmonyLib;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.AddressableAssets;
using UnityEngine.ResourceManagement.AsyncOperations;
using Object=UnityEngine.Object;

namespace Planeptune.Worlds;

public sealed class WorldPrompt : MonoBehaviour {
    public WorldPrompt(IntPtr ptr) : base(ptr) {}
    internal static string Text="";
    internal static int Frame;
    void OnGUI(){
        if(Text.Length==0 || Time.frameCount-Frame>1)return;
        float w=Mathf.Min(Screen.width-20,560);
        GUI.Box(new Rect((Screen.width-w)/2,Screen.height-140,w,66),Text);
    }
}

public sealed partial class StudioWorld {
    sealed class Actor {
        internal string Id="",Asset="",Controller="",Title="";
        internal uint Record;
        internal float Scale,Yaw;
        internal Vector3 Position;
        internal Vector3? Restored;
        internal bool Enemy,Enabled,Entered;
        internal GameObject? Body;
        internal readonly Queue<Vector3> Steps=new();
        internal int Generation;
        internal int Movement;
        internal float Pace,Sight,NextPath;
        internal Vector3 Goal,LastGoal;
        internal bool Returning,Hunting,Pending;
        internal Vector3 TrafficPosition,PassingDirection;
        internal float PassUntil;
        internal int TrafficFace=-1;
        internal bool TrafficActive;
    }
    static readonly List<Actor> actors=new();
    static readonly Dictionary<string,AsyncOperationHandle<GameObject>> skins=new();
    static readonly Dictionary<string,AsyncOperationHandle<RuntimeAnimatorController>> anims=new();
    static bool useHeld;
    static float dialogUntil;
    static string dialogue="";
    void InstallActors(Harmony hook){
        AddComponent<WorldPrompt>();
        hook.Patch(AccessTools.DeclaredMethod(typeof(DbBattleSetAccessor),"CreateBattleSet",new[]{
            typeof(Il2CppSystem.Collections.Generic.List<DbBattleLocate>),typeof(uint),typeof(DbBattleSet)}),
            prefix:new HarmonyMethod(typeof(StudioWorld),nameof(ActorFormation)));
        hook.Patch(AccessTools.DeclaredMethod(typeof(BattleLinkData),"Setup"),
            prefix:new HarmonyMethod(typeof(StudioWorld),nameof(ActorArea)));
        hook.Patch(AccessTools.DeclaredMethod(typeof(MapLocatorLoader),"FindTypeTypeNumber"),
            postfix:new HarmonyMethod(typeof(StudioWorld),nameof(ActorLocator)));
        hook.Patch(AccessTools.DeclaredMethod(typeof(RpgCore),"SearchPointEnemy"),
            postfix:new HarmonyMethod(typeof(StudioWorld),nameof(ActorPoint)));
    }

    static void LoadActors(){
        string file=Path.Combine(Path.GetDirectoryName(path)!,"actors.json");
        if(!File.Exists(file))return;
        if(new FileInfo(file).Length>4*1024*1024)throw new InvalidDataException("actors.json");
        using var doc=JsonDocument.Parse(File.ReadAllText(file));
        var all=doc.RootElement.GetProperty("actors");
        if(doc.RootElement.GetProperty("version").GetInt32()!=1 || all.GetArrayLength()>512)throw new InvalidDataException("Actors");
        var ids=new HashSet<string>();
        foreach(var v in all.EnumerateArray()){
            string S(string key)=>v.GetProperty(key).GetString()??"";
            var p=v.GetProperty("position");
            var a=new Actor{Id=S("id"),Record=v.GetProperty("record").GetUInt32(),Enemy=S("kind")=="enemy",
                Position=offset+new Vector3(p[0].GetSingle(),p[1].GetSingle(),p[2].GetSingle()),
                Scale=v.GetProperty("scale").GetSingle(),Yaw=v.GetProperty("yaw").GetSingle(),
                Title=S("name"),Asset=S("model"),Controller=S("controller"),Enabled=!v.GetProperty("disabled").GetBoolean()};
            bool Valid(string s,string ext)=>s.StartsWith("Assets/Project/AppData/",StringComparison.Ordinal) &&
                s.Contains("/Model/Chara/") && !s.Contains("..") && s.EndsWith(ext,StringComparison.Ordinal);
            if(!ids.Add(a.Id)||a.Id.Length!=32||(!a.Enemy && S("kind")!="npc") || a.Record==0 ||
                !(a.Scale>0 && a.Scale<=10000) || !float.IsFinite(a.Yaw) || !(a.Position.magnitude<180000) ||
                !Valid(a.Asset,".prefab") || (a.Controller!="" && !Valid(a.Controller,".controller")))throw new InvalidDataException("Actor "+a.Id);
            if(v.TryGetProperty("movement",out var mode) && (a.Movement=mode.GetInt32())!=0){
                var goal=v.GetProperty("goal");
                a.Goal=offset+new Vector3(goal[0].GetSingle(),goal[1].GetSingle(),goal[2].GetSingle());
                a.Sight=v.GetProperty("sight").GetSingle();a.Pace=v.GetProperty("pace").GetSingle();
                if(a.Movement<1 || a.Movement>3 || !(a.Sight>=1 && a.Sight<=100 && a.Pace>=.1f && a.Pace<=12 && a.Goal.magnitude<180000))throw new InvalidDataException("Movement");
            }
            actors.Add(a);
        }
        foreach(var a in actors){
            if(!skins.ContainsKey(a.Asset))skins.Add(a.Asset,Addressables.LoadAssetAsync<GameObject>((Il2CppSystem.Object)a.Asset));
            if(a.Controller!="" && !anims.ContainsKey(a.Controller))
                anims.Add(a.Controller,Addressables.LoadAssetAsync<RuntimeAnimatorController>((Il2CppSystem.Object)a.Controller));
        }
    }

    static void ReleaseActors(){
        ClearEncounter();
        StopNavigation();
        actors.Clear();
        foreach(var h in skins.Values)if(h.IsValid())Addressables.Release(h);
        foreach(var h in anims.Values)if(h.IsValid())Addressables.Release(h);
        skins.Clear();anims.Clear();dialogue="";dialogUntil=0;WorldPrompt.Text="";
    }

    static void Spawn(Actor a){
        var h=skins[a.Asset];
        if(!h.IsDone || (a.Controller!="" && !anims[a.Controller].IsDone))return;
        if(h.Status!=AsyncOperationStatus.Succeeded || h.Result==null)throw new IOException(a.Asset);
        var body=new GameObject("Studio "+(a.Enemy?"enemy ":"npc ")+a.Id);
        body.SetActive(false);
        body.transform.SetParent(root!.transform,true);
        body.transform.position=a.Restored??a.Position;
        body.transform.rotation=Quaternion.Euler(0,a.Yaw,0);
        body.transform.localScale=Vector3.one*a.Scale;
        var model=Object.Instantiate(h.Result,body.transform,false);
        foreach(var item in model.GetComponentsInChildren<Behaviour>(true))item.enabled=false;
        foreach(var c in model.GetComponentsInChildren<Collider>(true))c.enabled=false;
        foreach(var rb in model.GetComponentsInChildren<Rigidbody>(true)){rb.isKinematic=true;rb.detectCollisions=false;}
        foreach(var skin in model.GetComponentsInChildren<SkinnedMeshRenderer>(true))skin.updateWhenOffscreen=true;
        var animator=model.GetComponentInChildren<Animator>(true);
        if(animator!=null && a.Controller!="" && anims[a.Controller].Status==AsyncOperationStatus.Succeeded){
            animator.runtimeAnimatorController=anims[a.Controller].Result;
            animator.applyRootMotion=false;animator.enabled=true;
        }
        a.Body=body;
        body.SetActive(a.Enabled);
        note($"world.actor|id={a.Id}|record={a.Record}|at={a.Position}|scale={a.Scale}|anim={animator!=null && animator.enabled}");
    }

    static bool TickActors(DungeonMain d){
        bool use=Keyboard.current?.eKey?.isPressed==true,pressed=use&&!useHeld;
        useHeld=use;
        var p=d.unit_control_.GetPosition();
        Actor? talk=null,enemy=null;
        float closest=2.5f,contact=1.65f;
        int budget=4;navBudget=3;
        foreach(var a in actors){
            if(a.Body==null && budget>0){Spawn(a);if(a.Body!=null)budget--;}
            a.TrafficActive=a.Enabled && a.Body!=null;
            if(a.TrafficActive)a.TrafficPosition=a.Body!.transform.position;
        }
        foreach(var a in actors){
            if(a.Body==null || !a.Enabled)continue;
            if(a.Movement!=0)Navigate(a,p);
            var diff=p-a.TrafficPosition;
            float distance=diff.magnitude;
            if(a.Enemy){
                if(distance>3)a.Entered=false;
                if(distance<contact && !a.Entered){enemy=a;contact=distance;}
            }else if(distance<closest){talk=a;closest=distance;}
            diff.y=0;
            if((a.Steps.Count==0) && distance<4 && diff.sqrMagnitude>.001f)
                a.Body.transform.rotation=Quaternion.RotateTowards(a.Body.transform.rotation,Quaternion.LookRotation(diff),Time.deltaTime*180);
        }
        if(TickEvents(p,closest,pressed))return true;
        if(talk!=null && !talk.Enabled)talk=null;
        if(dialogUntil>Time.time){
            WorldPrompt.Frame=Time.frameCount;WorldPrompt.Text=dialogue;
        }else if(talk!=null){
            WorldPrompt.Frame=Time.frameCount;WorldPrompt.Text="[E]  "+talk.Title+"  #"+talk.Record;
            if(pressed){
                if(events.TryGetValue(talk.Id,out var e))Activate(e,"use");
                else {dialogue=talk.Title+"  ·  NPC #"+talk.Record;dialogUntil=Time.time+2;}
                note($"world.talk|id={talk.Id}|record={talk.Record}");
            }
        }
        if(enemy==null || !enemy.Enabled || d.battle_request_use_ || d.walk_start_ || d.part_base_component_!=null)return false;
        enemy.Entered=true;
        return Encounter(d,enemy);
    }
}
