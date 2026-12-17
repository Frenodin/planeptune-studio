using System;
using System.Collections.Generic;
using System.Text.Json;
using HarmonyLib;
using UnityEngine;
using Obj=UnityEngine.Object;

namespace Svs.LuaHost;

public sealed partial class ScriptPump {
    // A field route borrows the movement update, never replaces the native delegates.
    private sealed class Patrol {
        public string Owner="", Kind="";
        public int Handle, Step;
        public float Speed, Deadline;
        public RpgUnit Actor=null!;
        public MapUnitBaseComponent? Body;
        public Transform Root=null!;
        public Vector3[] Goals=null!;
        public Vector3 Cursor;
    }
    private static readonly Dictionary<int,Patrol> routes=new();
    private static readonly List<int> releases=new();
    private static Action<string>? traceRoute;
    internal static void SetupRoutes(Session s,Harmony hooks,Action<string> logger){
        traceRoute=logger;
        s.Route=Route;
        s.ReleaseRoutes=ReleaseRoutes;
        hooks.Patch(AccessTools.DeclaredMethod(typeof(MapUnitTypeEnemyComponent),"Update"),
            prefix:new HarmonyMethod(typeof(ScriptPump),nameof(NativeEnemy)));
    }
    private static bool NativeEnemy(MapUnitTypeEnemyComponent __instance){
        if(routes.Count==0 || inBattle)return true;
        try{
            var b=__instance.unit_base_;
            return b==null || !routes.ContainsKey(b.transform.GetInstanceID());
        }catch(Exception e){ReleaseRoutes(null,"fault");S?.Fault("route",e);return true;}
    }
    private static void EndRoute(int key,string reason){
        if(!routes.Remove(key,out var r))return;
        traceRoute?.Invoke($"lua.route|release|{r.Owner}|{r.Kind}|{r.Handle}|{reason}|{r.Step}");
    }
    private static void ReleaseRoutes(string? owner,string reason){
        if(routes.Count==0)return;
        releases.Clear();
        foreach(var pair in routes)if(owner==null || pair.Value.Owner==owner)releases.Add(pair.Key);
        foreach(var key in releases)EndRoute(key,reason);
    }
    private static bool Route(string owner,string op,JsonElement args){
        if(field==0 || Starting || inBattle || BattleMain.Exists || DungeonMain.GetDungeonMain()==null ||
            RpgCore.GetDungeonDatabase()?.IdNumber!=field)return false;
        string kind=op.StartsWith("npc.",StringComparison.Ordinal)?"npc":"enemy";
        int id=args[0].GetInt32();
        var u=Unit(kind,id);
        if(u==null || !u.gameObject.activeInHierarchy || u.IsPlayerUnit())return false;
        var body=u.GetComponentInParent<MapUnitBaseComponent>();
        if(body==null){
            foreach(var view in Obj.FindObjectsOfType<MapUnitViewRpgUnitComponent>()){
                if(view!=null && view.rpg_unit_==u && view.unit_base_!=null){body=view.unit_base_;break;}
            }
        }
        if(body!=null && body.GetRpgUnit()!=u)return false;
        var root=body==null?u.transform:body.transform;
        var key=root.GetInstanceID();
        if(routes.TryGetValue(key,out var prior) && prior.Owner!=owner)return false;
        if(op.EndsWith(".resume",StringComparison.Ordinal)){EndRoute(key,"resume");return true;}
        if(prior==null && routes.Count>=32)return false;
        Vector3 Pos(int i)=>new Vector3(args[i].GetSingle(),args[i+1].GetSingle(),args[i+2].GetSingle());
        var a=Pos(2);var b=Pos(5);var start=u.transform.position;
        var distance=(a-start).magnitude+(b-a).magnitude;
        float speed=args[1].GetSingle();
        if(!float.IsFinite(distance) || distance>40 || distance<.01f || speed<.1f || speed>8 || distance/speed>30)return false;
        var offset=root.position-start;
        routes[key]=new Patrol{Owner=owner,Kind=kind,Handle=id,Actor=u,Body=body,Root=root,Speed=speed,
            Goals=new[]{a+offset,b+offset},Cursor=root.position,Deadline=Time.unscaledTime+distance/speed+3};
        traceRoute?.Invoke($"lua.route|begin|{owner}|{kind}|{id}|{key}|{(body==null?"actor":"map")}|{start}|{a}|{b}");
        return true;
    }
    private static void TickRoutes(){
        try{
            if(field==0 || inBattle || BattleMain.Exists || RpgCore.GetDungeonDatabase()?.IdNumber!=field){
                ReleaseRoutes(null,"field");return;
            }
            releases.Clear();
            foreach(var entry in routes){
                var r=entry.Value;
                if(r.Root==null || r.Actor==null || !r.Actor.gameObject.activeInHierarchy ||
                   Unit(r.Kind,r.Handle)!=r.Actor || (r.Body!=null && r.Body.GetRpgUnit()!=r.Actor) ||
                   Time.unscaledTime>r.Deadline || (r.Root.position-r.Cursor).sqrMagnitude>4f){
                    releases.Add(entry.Key);continue;
                }
                if(Time.deltaTime<=0)continue;
                var goal=r.Goals[r.Step];
                var next=Vector3.MoveTowards(r.Cursor,goal,r.Speed*Math.Min(Time.deltaTime,.08f));
                var delta=next-r.Cursor;
                if(r.Body!=null)r.Body.MoveTeleportPosition(next);
                else r.Root.position=next;
                delta.y=0;
                if(delta.sqrMagnitude>1e-8f)r.Root.rotation=Quaternion.LookRotation(delta);
                r.Cursor=next;
                if((r.Root.position-goal).sqrMagnitude<.0004f && (next-goal).sqrMagnitude<.0001f){
                    traceRoute?.Invoke($"lua.route|point|{r.Owner}|{r.Kind}|{r.Handle}|{++r.Step}|{r.Actor.transform.position}");
                    if(r.Step==2)releases.Add(entry.Key);
                }
            }
            foreach(int key in releases)EndRoute(key,routes[key].Step==2?"complete":"cancel");
        }catch(Exception e){ReleaseRoutes(null,"fault");S?.Fault("route",e);}
    }
}
