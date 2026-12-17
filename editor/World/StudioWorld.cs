using System;
using System.IO;
using System.Collections.Generic;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using UnityEngine;
using UnityEngine.InputSystem;
using Object=UnityEngine.Object;

namespace Planeptune.Worlds;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("local.svs.studio.world","Planeptune Studio · Worlds","1.5.2")]
public sealed partial class StudioWorld : BasePlugin
{
    static Action<string> note=_=>{};
    static readonly List<string> worlds=new();
    static int selectedWorld;
    static string path="";
    static GameObject? root;
    static IntPtr owner;
    static uint map;
    static bool held,linkHeld;
    static GameObject? markers;
    static IntPtr markerOwner;
    static uint markerMap;
    static bool inside;
    sealed class Route {
        internal int Section;
        internal uint Map,Point;
        internal bool Active=true;
        internal Vector3 Source,Arrival;
    }
    static readonly List<Route> routes=new();
    static Vector3 home,spawn;
    static float rotation;
    static readonly List<Object> owned=new();
    static readonly Vector3 offset=new(0,600,0);
    public override void Load(){
        path=Path.Combine(Path.GetDirectoryName(typeof(StudioWorld).Assembly.Location)!,"section.svw");
        note=s=>Log.LogInfo(s);
        var folder=Path.GetDirectoryName(path)!;
        var index=Path.Combine(folder,"worlds.txt");
        if(File.Exists(index)){
            if(new FileInfo(index).Length>4 || !int.TryParse(File.ReadAllText(index),out int n) || n<2 || n>32)throw new InvalidDataException("World set");
            for(int i=0;i<n;i++)worlds.Add(Path.Combine(folder,"w"+i.ToString("D2"),"section.svw"));
        }else worlds.Add(path);
        for(int i=0;i<worlds.Count;i++){
            if(!File.Exists(worlds[i]))throw new FileNotFoundException(worlds[i]);
            var routePath=Path.Combine(Path.GetDirectoryName(worlds[i])!,"routes.svr");
            if(!File.Exists(routePath))continue;
            using var r=new BinaryReader(File.OpenRead(routePath));
            int count=Read(r,0,128);
            for(int j=0;j<count;j++){
                var route=new Route{Section=i,Map=(uint)Read(r,1,Int32.MaxValue),Point=(uint)Read(r,1,Int32.MaxValue),Source=Point(r),Arrival=offset+Point(r)};
                if(routes.Exists(v=>v.Map==route.Map && v.Point==route.Point))throw new InvalidDataException("Ambiguous F6");
                routes.Add(route);
            }
            if(r.BaseStream.Position!=r.BaseStream.Length)throw new InvalidDataException("SVR");
        }
        path=worlds[0];
        var hook=new Harmony("local.svs.studio.world");
        hook.Patch(AccessTools.DeclaredMethod(typeof(DungeonMain),"Update"),postfix:new HarmonyMethod(typeof(StudioWorld),nameof(Tick)));
        InstallActors(hook);
        InstallWorldSaves(hook);
        note("World ready · F7");
    }
    static void RemoveGates(){
        if(markers!=null){markers.SetActive(false);Object.Destroy(markers);}
        markers=null;
    }
    static void Mark(DungeonMain d,uint current){
        if(markers!=null && markerMap==current && inside==(root!=null) && markerOwner==d.Pointer)return;
        RemoveGates();
        markerOwner=d.Pointer;markerMap=current;inside=root!=null;
        markers=new GameObject("Studio portals");
        markers.transform.SetParent(d.transform,true);
        foreach(var route in routes){
            if(!route.Active || inside && route.Section!=selectedWorld || !inside && route.Map!=current)continue;
            var gate=GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            gate.name="F6 "+route.Map+"/"+route.Point;
            gate.transform.SetParent(markers.transform,true);
            gate.GetComponent<Collider>().enabled=false;
            gate.transform.position=(inside?route.Arrival:route.Source)+Vector3.up*.035f;
            gate.transform.localScale=new Vector3(1.7f,.022f,1.7f);
            var props=new MaterialPropertyBlock();
            var color=inside?new Color(.75f,.25f,1):new Color(.1f,.85f,1);
            props.SetColor("_Color",color);props.SetColor("_BaseColor",color);
            gate.GetComponent<Renderer>().SetPropertyBlock(props);
        }
    }
    static void Clear(){
        ClearEvents();
        ReleaseActors();
        RemoveGates();
        if(root!=null){root.SetActive(false);Object.Destroy(root);}
        foreach(var item in owned)if(item!=null)Object.Destroy(item);
        owned.Clear();root=null;owner=IntPtr.Zero;
    }
    static int Read(BinaryReader r,int min,int max){
        int i=r.ReadInt32();
        if(i<min || i>max)throw new InvalidDataException("Section range");
        return i;
    }
    static float Scalar(BinaryReader r){
        float f=r.ReadSingle();
        if(!(Math.Abs(f)<=1000000))throw new InvalidDataException("Vector");
        return f;
    }
    static Vector3 Point(BinaryReader r)=>new(Scalar(r),Scalar(r),Scalar(r));
    static void Build(DungeonMain field){
        using var stream=File.OpenRead(path);
        if(stream.Length>224<<20)throw new InvalidDataException("Size");
        using var r=new BinaryReader(stream);
        if(r.ReadUInt32()!=0x31575653)throw new InvalidDataException("SVW1");
        spawn=offset+Point(r);
        int count=Read(r,1,512),batches=Read(r,2,16384);
        int mask=field.unit_control_.GetFloorLayer(),floor=-1;
        float best=2;
        foreach(var hit in Physics.RaycastAll(home+Vector3.up*.7f,Vector3.down,2.7f,~0,QueryTriggerInteraction.Ignore)){
            int layer=hit.collider.gameObject.layer;
            if(hit.normal.y<.4f || hit.distance>=best || (mask!=0 && (mask&(1<<layer))==0 && layer!=mask))continue;
            floor=layer;best=hit.distance;
        }
        if(floor<0){
            if(mask>=0 && mask<32)floor=mask;
            else if(mask!=0 && (mask&(mask-1))==0){floor=0;while((mask&(1<<floor))==0)floor++;}
            else throw new InvalidDataException("Floor mask "+mask+" at "+home);
        }
        note($"world.layer|mask={mask}|floor={floor}");
        var shader=Shader.Find("Universal Render Pipeline/Unlit")??Shader.Find("Sprites/Default");
        if(shader==null)throw new InvalidOperationException("World shader");
        var materials=new Material[count];
        for(int i=0;i<count;i++){
            int length=Read(r,24,8<<20);
            var bytes=r.ReadBytes(length);
            if(bytes.Length!=length || bytes[0]!=137 || bytes[1]!=80 || bytes[2]!=78 || bytes[3]!=71 ||
               bytes[16]+bytes[17]+bytes[20]+bytes[21]!=0 || bytes[18]>4 || bytes[22]>4)throw new InvalidDataException("PNG");
            var t=new Texture2D(2,2);
            owned.Add(t);
            if(!ImageConversion.LoadImage(t,bytes,true))throw new InvalidDataException("Texture");
            var m=new Material(shader);
            materials[i]=m;owned.Add(m);
            if(m.HasProperty("_BaseMap"))m.SetTexture("_BaseMap",t);
            if(m.HasProperty("_MainTex"))m.SetTexture("_MainTex",t);
            if(m.HasProperty("_Cull"))m.SetInt("_Cull",0);
        }
        root=new GameObject("Planeptune World");
        root.transform.SetParent(field.transform,true);root.transform.position=offset;
        int solid=0,total=0;
        for(int i=0;i<batches;i++){
            int id=Read(r,-1,count-1),n=Read(r,3,63000),size=Read(r,3,63000);
            total+=size;
            if(size%3!=0 || total>12000000)throw new InvalidDataException("Triangles");
            var points=new Vector3[n];
            for(int j=0;j<n;j++)points[j]=Point(r);
            var mesh=new Mesh{name="SVW "+i,vertices=points};owned.Add(mesh);
            if(id>=0){
                var uv=new Vector2[n];
                for(int j=0;j<n;j++)uv[j]=new Vector2(Scalar(r),Scalar(r));
                mesh.uv=uv;
            }else mesh.uv=new Vector2[n];
            var indices=new int[size];
            for(int j=0;j<size;j++)indices[j]=Read(r,0,n-1);
            mesh.triangles=indices;
            mesh.RecalculateBounds();
            var tile=new GameObject(id<0?"World ground":"World surface");
            tiles.Add(tile);
            tile.transform.SetParent(root.transform,false);
            if(id<0){
                tile.layer=floor;
                tile.AddComponent<MeshCollider>().sharedMesh=mesh;
                solid++;
            }else{
                tile.AddComponent<MeshFilter>().sharedMesh=mesh;
                tile.AddComponent<MeshRenderer>().sharedMaterial=materials[id];
            }
        }
        if(stream.Position!=stream.Length || solid==0 || solid==batches)throw new InvalidDataException("Section");
        Physics.SyncTransforms();
        note($"world.loaded|chunks={batches}|ground={solid}|layer={floor}|spawn={spawn}|shader={shader.name}");
    }
    static bool Ready(DungeonMain field)=>field!=null && field.unit_control_!=null &&
        DbPlayerCore.GetNowGamePartID()==GamePartID.DUNGEON && field.IsReadyUI() && field.IsEventEnd() &&
        !field.dungeon_pause_ && !field.IsEncounterBattle() && Time.timeScale>0;
    static void Toggle(DungeonMain field,Route? link=null,int advance=0){
        if(!Ready(field))return;
        var leader=field.unit_control_;
        bool changing=advance!=0 && root!=null;
        if(root!=null && !changing){
            RememberWorld(field);
            if(link!=null && map!=link.Map){
                if(!RpgCore.ShiftRpgDungeon(link.Map,link.Point,false,null,false)){note("Portal rejected");return;}
                note($"world.travel|map={link.Map}|point={link.Point}");Clear();return;
            }
            field.TeleportPosition(link?.Source??home,rotation,true);
            Clear();note("world.return|at="+home);return;
        }
        try{
            if(changing){RememberWorld(field);Clear();}
            else {home=leader.GetPosition();rotation=leader.GetRotationDegreeY();}
            selectedWorld=link?.Section??((selectedWorld+advance+worlds.Count)%worlds.Count);
            path=worlds[selectedWorld];
            note($"world.select|index={selectedWorld}|total={worlds.Count}");
            owner=field.Pointer;map=RpgCore.GetDungeonDatabase().IdNumber;
            Build(field);
            LoadActors();
            LoadEvents();
            StartNavigation();
            RecallWorld();
            if(link!=null)spawn=link.Arrival;
            field.TeleportPosition(spawn+Vector3.up*.15f,rotation,true);
        }catch(Exception e){Clear();if(changing)field.TeleportPosition(home,rotation,true);note("world.failed|"+e);}
    }
    static void Tick(DungeonMain __instance){
        if(__instance==null)return;
        if(owner!=IntPtr.Zero && (owner!=__instance.Pointer || root==null || RpgCore.GetDungeonDatabase()?.IdNumber!=map))Clear();
        bool down=Keyboard.current?.f7Key?.isPressed==true,pressed=down && !held;
        bool f6=Keyboard.current?.f6Key?.isPressed==true,travel=f6 && !linkHeld;
        held=down;linkHeld=f6;
        if(root!=null && ScenePlaying())return;
        if(!Ready(__instance))return;
        if(restoring){
            try{if(RestorePosition(__instance))return;}
            catch(Exception e){
                if(root!=null){Clear();__instance.TeleportPosition(home,rotation,true);}
                SafeReturn("world.restore.error|"+e.Message);return;
            }
        }
        ShowRecovery();
        if(pressed && worlds.Count>1 && Keyboard.current?.shiftKey?.isPressed==true){
            Toggle(__instance,null,Keyboard.current.ctrlKey.isPressed?-1:1);return;
        }
        if(root!=null){
            try{if(TickActors(__instance))return;}
            catch(Exception e){note("world.actors.failed|"+e);Toggle(__instance);return;}
        }
        if(routes.Count>0 && RpgCore.GetDungeonDatabase()!=null){
            uint current=RpgCore.GetDungeonDatabase().IdNumber;
            Mark(__instance,current);
            if(travel){
                var p=__instance.unit_control_.GetPosition();
                Route? target=null;
                float best=2;
                foreach(var link in routes){
                    if(!link.Active || inside && link.Section!=selectedWorld || !inside && link.Map!=current)continue;
                    float distance=Vector3.Distance(p,inside?link.Arrival:link.Source);
                    if(distance<best){best=distance;target=link;}
                }
                if(target!=null){Toggle(__instance,target);return;}
            }
        }
        if(pressed || (root!=null && __instance.unit_control_.GetPosition().y<spawn.y-80))Toggle(__instance);
    }
}
