using System;
using System.IO;
using System.Collections.Generic;
using System.Text.Json;
using UnityEngine;
using Object=UnityEngine.Object;

namespace Planeptune.Worlds;
public sealed partial class StudioWorld {
    sealed class WorldEvent {
        internal string Id="",Kind="",When="",Required="";
        internal Vector3 Pos;
        internal float Radius;
        internal bool Once,Active,Complete,Inside;
        internal GameObject? Marker,Block;
        internal int First,Count,Route;
        internal long Money,Coins;
        internal readonly List<(uint id,int count)> Items=new();
        internal readonly List<(string action,string value)> Commands=new();
        internal Actor? Character;
    }
    static readonly Dictionary<string,WorldEvent> events=new();
    static readonly List<GameObject> tiles=new();
    static readonly Queue<(string action,string value)> queue=new();
    static GameAdv? playing;
    static int sceneFrame;
    static MapPlay? hiddenMap;
    static void RestoreMap(){
        var saved=hiddenMap;
        hiddenMap=null;
        if(saved!=null && MapManager.GetMapPlay()?.Pointer==saved.Pointer)saved.SetView(true);
    }
    static void ClearEvents(){
        RestoreMap();
        playing=null;queue.Clear();events.Clear();tiles.Clear();
        foreach(var r in routes)r.Active=true;
    }
    static bool ScenePlaying(){
        if(playing==null){if(hiddenMap!=null)RestoreMap();return false;}
        if(Time.frameCount-sceneFrame<3 || playing.IsRunning())return true;
        RestoreMap();note("world.scene.end");playing=null;return false;
    }
    static void LoadEvents(){
        string file=Path.Combine(Path.GetDirectoryName(path)!,"events.json");
        if(!File.Exists(file))return;
        if(new FileInfo(file).Length>8*1024*1024)throw new InvalidDataException("World events");
        using var doc=JsonDocument.Parse(File.ReadAllText(file));
        var entries=doc.RootElement.GetProperty("events");
        if(doc.RootElement.GetProperty("version").GetInt32()!=1 || entries.GetArrayLength()>4096)throw new InvalidDataException("World events");
        foreach(var data in entries.EnumerateArray()){
            JsonElement Get(string name)=>data.GetProperty(name);
            string S(string name)=>Get(name).GetString()??"";
            var p=Get("position");
            var e=new WorldEvent{Id=S("id"),Kind=S("kind"),When=S("when"),Required=S("requires"),
                Once=Get("once").GetBoolean(),Active=!Get("disabled").GetBoolean(),
                Pos=offset+new Vector3(p[0].GetSingle(),p[1].GetSingle(),p[2].GetSingle()),
                Radius=Get("radius").GetSingle(),Money=Get("money").GetInt32(),Coins=Get("coins").GetInt32(),
                First=Get("tiles")[0].GetInt32(),Count=Get("tiles")[1].GetInt32(),Route=Get("route").GetInt32()};
            if(e.Route>=0){
                int local=e.Route;
                e.Route=routes.FindIndex(r=>r.Section==selectedWorld && local--==0);
                if(e.Route<0)throw new InvalidDataException("Local route");
            }
            if(e.Id.Length!=32 || e.Money<0 || e.Coins<0 || !(e.Radius>=.01f && e.Radius<=100) ||
               !(e.Pos.magnitude<180000) || e.First<0 || e.Count<0 || e.First>tiles.Count-e.Count ||
               e.Route< -1 || e.Route>=routes.Count || Get("items").GetArrayLength()>33 ||
               Get("commands").GetArrayLength()>32)throw new InvalidDataException(e.Id);
            foreach(var item in Get("items").EnumerateArray()){
                uint id=item[0].GetUInt32();
                int count=item[1].GetInt32();
                if(id==0 || count<1 || count>9999)throw new InvalidDataException("Reward");
                e.Items.Add((id,count));
            }
            foreach(var c in Get("commands").EnumerateArray()){
                string action=c.GetProperty("action").GetString()??"",value=c.GetProperty("value").ToString();
                if(action is not ("scene" or "message" or "on" or "off") || value.Length>500)throw new InvalidDataException("Command");
                e.Commands.Add((action,value));
            }
            foreach(var actor in actors)if(actor.Id==e.Id){e.Character=actor;break;}
            if(e.Kind is "treasure" or "switch" or "destroy_object"){
                e.Marker=GameObject.CreatePrimitive(e.Kind=="switch"?PrimitiveType.Cylinder:PrimitiveType.Cube);
                e.Marker.name="Studio "+e.Kind+" "+e.Id;
                e.Marker.transform.SetParent(root!.transform,true);
                e.Marker.transform.position=e.Pos+Vector3.up*(e.Radius*.3f);
                e.Marker.transform.localScale=new Vector3(.9f,e.Kind=="switch"?.3f:.6f,.6f)*e.Radius;
                e.Marker.GetComponent<Collider>().enabled=false;
                var props=new MaterialPropertyBlock();
                var color=e.Kind=="treasure"?new Color(1,.68f,.13f):new Color(.2f,.9f,.76f);
                props.SetColor("_Color",color);props.SetColor("_BaseColor",color);
                e.Marker.GetComponent<Renderer>().SetPropertyBlock(props);
            }
            if(Get("blocks").GetBoolean()){
                e.Block=new GameObject("Studio obstacle "+e.Id);
                e.Block.transform.SetParent(root!.transform,true);
                e.Block.transform.position=e.Pos+Vector3.up*(e.Radius*.5f);
                e.Block.AddComponent<BoxCollider>().size=Vector3.one*e.Radius;
            }
            events.Add(e.Id,e);
            SetActive(e,e.Active);
        }
        foreach(var e in events.Values){
            if(e.Required!="" && (!events.ContainsKey(e.Required)||e.Required==e.Id))throw new InvalidDataException("Event prerequisite");
            foreach(var c in e.Commands)if((c.action=="on"||c.action=="off") && !events.ContainsKey(c.value))throw new InvalidDataException("Event target");
        }
    }
    static void SetActive(WorldEvent e,bool active){
        e.Active=active;
        if(e.Character!=null){
            e.Character.Enabled=active;e.Character.Entered=false;
            if(e.Character.Body!=null)e.Character.Body.SetActive(active);
        }
        bool show=active && !(e.Complete && (e.Kind=="treasure"||e.Kind=="destroy_object"));
        if(e.Marker!=null)e.Marker.SetActive(show);
        if(e.Block!=null){e.Block.SetActive(show);navRevision++;}
        for(int i=0;i<e.Count;i++)tiles[e.First+i].SetActive(show);
        if(e.Route>=0){routes[e.Route].Active=active;RemoveGates();}
    }
    static bool Eligible(WorldEvent e)=>e.Active && (!e.Once || !e.Complete) &&
        (e.Required=="" || events[e.Required].Complete);
    static void Activate(WorldEvent e,string when){
        if(!Eligible(e) || e.When!=when)return;
        if(e.Kind=="treasure"){
            if(e.Items.Count==0 && e.Money==0 && e.Coins==0)return;
            foreach(var item in e.Items){
                if(DbDataManager.SearchItem(item.id)==null)throw new InvalidDataException("Unknown reward");
            }
            foreach(var item in e.Items)DbPlayerCore.AddHaveItem(item.id,item.count,false);
            if(e.Money>0)DbPlayerCore.AddPartyMoney(e.Money,false);
            if(e.Coins>0)DbPlayerCore.AddPartyDiscCoin(e.Coins,false);
        }
        e.Complete=true;
        if(e.Kind=="treasure" || e.Kind=="destroy_object")SetActive(e,true);
        note($"world.event|id={e.Id}|when={when}|commands={e.Commands.Count}");
        foreach(var c in e.Commands)queue.Enqueue(c);
    }
    static bool Commands(){
        if(dialogUntil>Time.time){
            WorldPrompt.Frame=Time.frameCount;WorldPrompt.Text=dialogue;
            return true;
        }
        while(queue.Count>0){
            var c=queue.Dequeue();
            switch(c.action){
                case "message":
                    dialogue=c.value;dialogUntil=Time.time+Mathf.Clamp(1+c.value.Length/18f,2,30);
                    note("world.message|length="+dialogue.Length);return true;
                case "scene":
                    var adv=Object.FindObjectOfType<GameAdv>();
                    if(adv==null || adv.IsRunning())throw new InvalidOperationException("Adventure unavailable");
                    var original=MapManager.GetMapPlay();
                    if(original!=null && original.IsView()){hiddenMap=original;original.SetView(false);}
                    adv.RunGallery(uint.Parse(c.value));
                    playing=adv;sceneFrame=Time.frameCount;
                    note("world.scene|id="+c.value+"|running="+adv.IsRunning());return true;
                default:
                    SetActive(events[c.value],c.action=="on");
                    note($"world.toggle|id={c.value}|active={events[c.value].Active}");break;
            }
        }
        return false;
    }
    static bool TickEvents(Vector3 p,float nearest,bool pressed){
        WorldEvent? target=null;
        foreach(var e in events.Values){
            if(e.Character!=null)e.Pos=e.Character.Body!=null?e.Character.Body.transform.position:e.Character.Position;
            var diff=p-e.Pos;
            float radius=e.Kind=="trigger"?e.Radius:2;
            bool hit=diff.x*diff.x+diff.z*diff.z<=radius*radius &&
                (e.Kind=="trigger"?diff.y>=-.01f && diff.y<=2*radius:Mathf.Abs(diff.y)<=2);
            if(e.Kind=="trigger" && e.Inside!=hit){
                e.Inside=hit;Activate(e,hit?"enter":"exit");
            }
            if(e.Kind=="npc" || !hit || e.When!="use" || !Eligible(e))continue;
            if(diff.magnitude<nearest || e.Kind=="trigger" && target==null && nearest>=2.5f){
                target=e;nearest=diff.magnitude;
            }
        }
        if(Commands())return true;
        if(target==null)return false;
        WorldPrompt.Frame=Time.frameCount;WorldPrompt.Text="[E]  "+target.Kind+" · "+target.Id.Substring(0,6);
        if(pressed){Activate(target,"use");Commands();}
        return pressed;
    }
}
