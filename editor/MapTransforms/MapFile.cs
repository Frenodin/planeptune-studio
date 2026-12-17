using System;
using System.Collections.Generic;
using System.Text.Json;

namespace Planeptune.Maps;

// The core selection logic is independent of Unity and used in offline checks.
public class Pose
{
    public float[] pivot {get;set;} = Array.Empty<float>();
    public float[] offset {get;set;} = Array.Empty<float>();
    public float[] angles {get;set;} = Array.Empty<float>();
    public float[] scale {get;set;} = Array.Empty<float>();
    public static bool Vector(float[] v, float max, float min = float.MinValue) =>
        v.Length == 3 && Array.TrueForAll(v, x => Math.Abs(x)<=max && x>=min);
    public bool Valid() => Vector(pivot,200000) && Vector(offset,200000) &&
        Vector(angles,360) && Vector(scale,100,.01f);
}

public sealed class Node
{
    public string name {get;set;} = "";
    public int index {get;set;}
}
public sealed class ParentEdit
{
    public Target child {get;set;} = new();
    public Target parent {get;set;} = new();
}
public sealed class Target
{
    public int id {get;set;}
    public Node[] path {get;set;} = Array.Empty<Node>();
}

public sealed class Decoration {
    public int mode {get;set;}
    public float mass {get;set;}
    public bool gravity {get;set;}
    public float[] size {get;set;}=Array.Empty<float>();
    public bool Valid()=>(mode==1 || mode==2) && mass>=.01f && mass<=10000 && Pose.Vector(size,100,.01f);
}

public sealed class Change : Pose
{
    public string kind {get;set;} = "";
    public string key {get;set;} = "";
    public bool passable {get;set;}
    public Decoration? physics {get;set;}
    public string action {get;set;} = "edit";
    public string locatorName {get;set;} = "";
    public int locator {get;set;}
    public int locatorType {get;set;}
    public uint battle {get;set;}
    public uint[] layouts {get;set;} = Array.Empty<uint>();
    public uint layout {get;set;}
    public uint id {get;set;}
    public uint variant {get;set;}
    public uint slot {get;set;}
    public uint pin {get;set;}
    public float[] position {get;set;} = Array.Empty<float>();
    public float[] baseScale {get;set;} = Array.Empty<float>();
    public float[] baseRotation {get;set;} = Array.Empty<float>();
    public Pose[] parents {get;set;} = Array.Empty<Pose>();
    public Target[] targets {get;set;} = Array.Empty<Target>();
}

public sealed class Loot {
    public uint id {get;set;}
    public uint count {get;set;}
}
public sealed class Chest {
    public uint id {get;set;}
    public uint locator {get;set;}
    public long money {get;set;}
    public long coins {get;set;}
    public Loot[] items {get;set;}=Array.Empty<Loot>();
}
public sealed class BoundsEdit {
    public float[] center {get;set;}=Array.Empty<float>();
    public float[] size {get;set;}=Array.Empty<float>();
    public float radius {get;set;}
}
public sealed class VolumeSet {
    public int locator {get;set;}
    public int locatorType {get;set;}
    public string locatorName {get;set;}="";
    public string subtype {get;set;}="";
    public int option {get;set;}
    public string field {get;set;}="";
    public int shape {get;set;}
    public bool solid {get;set;}
    public bool passable {get;set;}
    public BoundsEdit[] bounds {get;set;}=Array.Empty<BoundsEdit>();
}
public sealed class LinkEdit {
    public int locatorType {get;set;}
    public int locator {get;set;}
    public string locatorName {get;set;}="";
    public string subtype {get;set;}="";
    public int mode {get;set;}
    public int destination {get;set;}
    public int point {get;set;}
    public int menu {get;set;}
    public bool Valid() {
        if(locatorName.Length==0 || locatorType<0 || locator<0)return false;
        if(subtype=="door")return mode>=0 && mode<=2 && destination==0 && point==0 && menu==0;
        if(subtype=="warp")return mode==0 && destination>0 && destination!=locator && point==0 && menu==0;
        if(subtype!="in")return false;
        if(mode==0)return destination>0 && point>0 && menu==0;
        return mode>=1 && mode<=3 && destination==0 && point==0 && (mode==3?menu>0:menu==0);
    }
}
public sealed class RouteEdit {
    public int locatorType {get;set;}
    public int locator {get;set;}
    public string locatorName {get;set;}="";
    public string subtype {get;set;}="";
    public int direction {get;set;}
    public int flags {get;set;}
    public float speed {get;set;}
    public float maximum {get;set;}
    public float[][] points {get;set;}=Array.Empty<float[]>();
    public string Key()=>$"{locatorType}/{locator}";
    public bool Valid() {
        if((subtype!="enemy" && subtype!="npc_walker") || locatorName.Length==0 || locatorType<0 || locator<0 ||
           direction<0 || direction>2 || flags<0 || flags>3 || !(speed>=(subtype=="enemy"?0:.01f) && maximum>=speed && maximum<=100)
           || points.Length<((flags&1)!=0?3:2) || points.Length>256 || Array.Exists(points,p=>!Pose.Vector(p,200000)))return false;
        for(int i=(flags&1)!=0?0:1;i<points.Length;i++){
            var a=points[i];var b=points[(i+points.Length-1)%points.Length];
            if(Math.Pow(a[0]-b[0],2)+Math.Pow(a[1]-b[1],2)+Math.Pow(a[2]-b[2],2)<.0000999)return false;
        }
        return true;
    }
}
public sealed class Atmosphere {
    public string ambient {get;set;}="";
    public string sun {get;set;}="";
    public string fog {get;set;}="";
    public string sky {get;set;}="";
    public float density {get;set;}
    public float intensity {get;set;}
    public float yaw {get;set;}
    public float elevation {get;set;}
    public bool Valid()=>Array.TrueForAll(new[]{ambient,sun,fog,sky},c=>c!=null && c.Length==7 && c[0]=='#' &&
        Array.TrueForAll(c.Substring(1).ToCharArray(),v=>"0123456789abcdefABCDEF".IndexOf(v)>=0)) &&
        density>=0 && density<=1 && intensity>=0 && intensity<=8 && yaw>=0 && yaw<=360 && elevation>=0 && elevation<=90;
}
public sealed class MapFile
{
    public int format {get;set;}
    public string build {get;set;} = "";
    public uint map {get;set;}
    public LinkEdit[] links {get;set;}=Array.Empty<LinkEdit>();
    public RouteEdit[] routes {get;set;}=Array.Empty<RouteEdit>();
    public Atmosphere? environment {get;set;}
    public Region[] regions {get;set;}=Array.Empty<Region>();
    public VolumeSet[] volumes {get;set;}=Array.Empty<VolumeSet>();
    public Chest[] treasures {get;set;}=Array.Empty<Chest>();
    public ParentEdit[] hierarchy {get;set;} = Array.Empty<ParentEdit>();
    public Change[] changes {get;set;} = Array.Empty<Change>();
    public static MapFile Read(string json) {
        var m=JsonSerializer.Deserialize<MapFile>(json)!;
        if((m.environment!=null && !m.environment.Valid()) || m.format!=1 || m.build!="11797782" || m.map==0 || (m.hierarchy.Length==0 && m.regions.Length==0 && m.environment==null && m.changes.Length==0 && m.treasures.Length==0 && m.volumes.Length==0 && m.routes.Length==0 && m.links.Length==0))
            throw new FormatException("Invalid map header");
        var parents=new Dictionary<int,int>();
        foreach(var edge in m.hierarchy) {
            if(edge.child.id<=0 || edge.parent.id<=0 || edge.child.path.Length<2 || edge.parent.path.Length<1
                || !parents.TryAdd(edge.child.id,edge.parent.id))
                throw new FormatException("Invalid hierarchy");
        }
        var done=new HashSet<int>();
        foreach(var id in parents.Keys){
            var chain=new HashSet<int>();
            int cur=id;
            while(!done.Contains(cur) && parents.TryGetValue(cur,out var next)){
                if(!chain.Add(cur))throw new FormatException("Hierarchy cycle");
                cur=next;
            }
            done.UnionWith(chain);
        }
        var links=new HashSet<string>();
        foreach(var l in m.links)
            if(!l.Valid() || !links.Add($"{l.locatorType}/{l.locator}"))throw new FormatException("Invalid link");
        var routes=new HashSet<string>();
        foreach(var item in m.routes)
            if(!item.Valid() || !routes.Add(item.Key()))throw new FormatException("Invalid routes");
        var regions=new List<Region>();
        foreach(var area in m.regions){
            if(regions.Count>=32 || !area.Valid() || regions.Exists(p=>p.id==area.id || !p.Compatible(area)))
                throw new FormatException("Invalid area");
            regions.Add(area);
        }
        var volumes=new HashSet<string>();
        foreach(var v in m.volumes){
            if((v.passable && !v.solid) || v.option<0 || !v.field.StartsWith("collider_",StringComparison.Ordinal) || (v.shape!=1 && v.shape!=2) ||
                v.bounds.Length==0 || v.bounds.Length>64 || !volumes.Add($"{v.locatorType}/{v.locator}/{v.option}/{v.field}") ||
                Array.Exists(v.bounds,b=>!Pose.Vector(b.center,200000) || !Pose.Vector(b.size,200000,.001f) || !(b.radius>=.001f && b.radius<=200000)))
                throw new FormatException("Invalid trigger");
        }
        var chestIds=new HashSet<uint>();
        foreach(var chest in m.treasures){
            var used=new HashSet<uint>();
            if(chest.id==0 || !chestIds.Add(chest.id) || chest.items.Length>3 || chest.money<0 || chest.coins<0 ||
               Array.Exists(chest.items,i=>i.id==0 || i.count==0 || !used.Add(i.id)))throw new FormatException("Invalid treasure");
        }
        var keys=new HashSet<string>();
        var npcs=new HashSet<uint>();
        foreach(var c in m.changes) {
            if((c.physics!=null && (c.kind!="geometry" || c.action!="add" || !c.physics.Valid())) || (c.passable && (c.kind!="geometry" || c.action!="edit")) || !keys.Add(c.key) || !c.Valid() || !Array.TrueForAll(c.parents,p=>p.Valid())
                || (c.action!="edit" && c.action!="add" && c.action!="remove")
                || (c.action!="edit" && c.kind!="npc" && c.kind!="geometry" && c.kind!="field" && c.kind!="stock")
                || (c.kind=="npc" && (c.locatorType!=20 || c.locator<=0 || c.id==0 || c.id>65535 || !npcs.Add(c.id) ||
                    (c.action=="add" ? c.id==c.locator || c.layouts.Length==0 : c.action!="remove" || c.id!=c.locator)))
                || ((c.kind=="field" || c.kind=="stock") && (c.slot>=6 || c.id==0))
                || (c.kind!="geometry" && !Pose.Vector(c.position,400000))
                || ((c.kind=="locator" || c.kind=="npc" || c.kind=="resident") && (c.baseRotation.Length!=4 || c.baseScale.Length!=3))
                || (c.kind=="field" && c.pin==0))throw new FormatException(c.key);
        }
        foreach(var c in m.changes)
            if(c.kind=="npc" && c.action=="add" && Array.Exists(m.changes,x=>x.kind=="npc" && x.action=="add" && x.id==c.locator))
                throw new FormatException("NPC template must be an original locator");
        return m;
    }

    // Work on a private roster. Preserve each source slot for matching even
    // when the game needs a densely packed list after deleting a middle row.
    public uint[]? Roster(uint dungeon,uint encounter,uint anchor,uint variant,uint[] source) {
        if(map!=dungeon)return null;
        uint[]? result=null;
        foreach(string action in new[]{"remove","add"})foreach(var c in changes) {
            if(c.action!=action)continue;
            bool match=c.kind=="stock"?c.battle==encounter:
                c.kind=="field" && c.locator==anchor && c.variant==variant;
            if(!match)continue;
            result??=(uint[])source.Clone();
            if(c.slot>=result.Length || result[c.slot]!=(action=="remove"?c.id:0))
                throw new InvalidOperationException("Incompatible slot "+c.key);
            result[c.slot]=action=="remove"?0:c.id;
        }
        if(result!=null && Array.TrueForAll(result,id=>id==0))throw new InvalidOperationException("Empty formation");
        return result;
    }

    public Change? Enemy(uint dungeon,uint encounter,uint anchor,uint variant,uint slot,uint id,uint pin) {
        if(map!=dungeon)return null;
        foreach(var c in changes) {
            if(c.action=="remove" || c.slot!=slot || c.id!=id)continue;
            if(c.kind=="stock" && c.battle==encounter)return c;
            if(c.kind=="field" && c.locator==anchor && c.variant==variant && c.pin==pin)return c;
        }
        return null;
    }
}
