using System;
using System.Collections.Generic;
using System.Text.Json;
using UnityEngine;
using UnityEngine.InputSystem;
using HarmonyLib;

namespace Svs.LuaHost;

public sealed partial class ScriptPump {
    private sealed class SceneRun {
        internal readonly string Owner,Key;
        internal readonly MapUnitBaseComponent Player;
        internal readonly Camera Camera;
        internal readonly Quaternion Rotation;
        internal readonly Vector3 Position;
        internal Vector3 From,To;
        internal Quaternion StartAngle,EndAngle;
        internal float ShotAt,Blend;
        internal readonly JsonElement Steps;
        internal readonly Dictionary<int,(Animator Animator,int Hash,float Time,float Speed)> Animations=new();
        internal readonly DungeonCamera Controller;
        internal readonly string Message=notice;
        internal readonly float MessageEnd=until;
        internal float Deadline=Time.unscaledTime+65,Next;
        internal int Index;
        internal SceneRun(string owner,string key,MapUnitBaseComponent player,Camera camera,JsonElement steps){
            Owner=owner;Key=key;Player=player;Camera=camera;Rotation=camera.transform.rotation;Steps=steps.Clone();
            Controller=DungeonMain.GetDungeonMain().camera_;
            Position=camera.transform.position;
            var playerAnimator=player.GetRpgUnit()?.GetModelAnimator();
            if(playerAnimator!=null)Remember(playerAnimator);
        }
        internal void Remember(Animator animator){
            var prior=animator.GetCurrentAnimatorStateInfo(0);
            Animations.TryAdd(animator.GetInstanceID(),(animator,prior.fullPathHash,prior.normalizedTime,animator.speed));
        }
    }
    private static SceneRun? scene;
    private static bool sceneApplying;
    private static Action<string>? traceScene;
    private static bool FollowCamera(DungeonCamera __instance)=>scene==null || scene.Controller!=__instance;
    internal static void SetupScenes(Session session,Harmony hooks,Action<string> logger){
        foreach(var name in new[]{"FrameRun","PadInput"})
            hooks.Patch(AccessTools.DeclaredMethod(typeof(DungeonCamera),name),prefix:new HarmonyMethod(typeof(ScriptPump),nameof(FollowCamera)));
        traceScene=logger;
        session.Scene=Schedule;
        session.ReleaseScene=ReleaseScene;
    }
    private static bool Schedule(string owner,string op,JsonElement args){
        string key=args[0].GetString()!;
        if(op=="scene.cancel"){
            if(scene==null)return true;
            if(scene.Owner!=owner || scene.Key!=key)return false;
            ReleaseScene(owner,"cancel");return true;
        }
        var dungeon=DungeonMain.GetDungeonMain();
        var camera=Camera.main;
        if(scene!=null || directed!=null || field==0 || Starting || inBattle || BattleMain.Exists || camera==null ||
           dungeon==null || dungeon.unit_control_==null || dungeon.dungeon_pause_ || dungeon.unit_control_.IsPause() ||
           !dungeon.IsReadyUI() || !dungeon.IsEventEnd() || RpgCore.GetDungeonDatabase()?.IdNumber!=field)return false;
        scene=new SceneRun(owner,key,dungeon.unit_control_,camera,args[1]);
        scene.Player.SetPause(true);
        traceScene?.Invoke($"lua.scene|begin|{owner}|{key}|{field}");
        return true;
    }
    private static void ReleaseScene(string? owner,string reason){
        var run=scene;
        if(run==null || (owner!=null && run.Owner!=owner))return;
        scene=null;
        sceneApplying=false;
        try{
            if(run.Player!=null)run.Player.SetPause(false);
        }catch(Exception e){S?.Fault("scene.player",e);}
        try{
            directed=null;
            if(run.Camera!=null){
                run.Camera.transform.position=run.Position;
                run.Camera.transform.rotation=run.Rotation;
            }
        }catch(Exception e){S?.Fault("scene.camera",e);}
        foreach(var old in run.Animations.Values){
            try{
                if(old.Animator!=null)old.Animator.speed=old.Speed;
                if(old.Animator!=null && old.Animator.HasState(0,old.Hash))
                    old.Animator.Play(old.Hash,0,old.Time);
            }catch(Exception e){S?.Fault("scene.animation",e);}
        }
        notice=run.Message;until=run.MessageEnd;
        traceScene?.Invoke($"lua.scene|end|{run.Owner}|{run.Key}|{reason}|{run.Index}");
        if(reason is "complete" or "cancel" or "skip" or "timeout" or "failed")
            S?.Emit("scene.end",new{key=run.Key,map=field,reason},run.Owner);
    }
    private static void TickScene(){
        var run=scene!;
        try{
            var dungeon=DungeonMain.GetDungeonMain();
            if(dungeon==null || run.Player==null || dungeon.unit_control_!=run.Player || inBattle ||
               run.Camera==null || Camera.main!=run.Camera || RpgCore.GetDungeonDatabase()?.IdNumber!=field ||
               dungeon.dungeon_pause_ || !dungeon.IsEventEnd()){
                ReleaseScene(null,"field");return;
            }
            if(Keyboard.current?.backspaceKey.wasPressedThisFrame==true){ReleaseScene(null,"skip");return;}
            float now=Time.unscaledTime;
            if(now>=run.Deadline){ReleaseScene(null,"timeout");return;}
            if(run.Blend>0){
                float t=Mathf.SmoothStep(0,1,(now-run.ShotAt)/run.Blend);
                var cam=run.Camera.transform;
                cam.position=Vector3.Lerp(run.From,run.To,t);
                cam.rotation=Quaternion.Slerp(run.StartAngle,run.EndAngle,t);
            }
            if(now<run.Next)return;
            while(run.Index<run.Steps.GetArrayLength()){
                var step=run.Steps[run.Index++];
                string op=step.GetProperty("op").GetString()!;
                var args=step.GetProperty("args");
                traceScene?.Invoke($"lua.scene|step|{run.Owner}|{run.Key}|{run.Index}|{op}");
                if(op=="scene.wait"){run.Next=now+args[0].GetSingle();return;}
                if(op=="scene.shot"){
                    directed=null;
                    var cam=run.Camera.transform;
                    Vector3 V(int i)=>new Vector3(args[i].GetSingle(),args[i+1].GetSingle(),args[i+2].GetSingle());
                    run.From=cam.position;run.To=V(0);
                    run.StartAngle=cam.rotation;run.EndAngle=Quaternion.LookRotation(V(3)-run.To);
                    run.ShotAt=now;run.Blend=args[6].GetSingle();
                    continue;
                }
                if(op=="camera.focus")run.Blend=0;
                if(op=="animation.play"){
                    var animator=Unit("hero",args[0].GetInt32())?.GetModelAnimator();
                    if(animator==null){ReleaseScene(null,"failed");return;}
                    run.Remember(animator);
                    animator.speed=1f;
                }
                sceneApplying=true;
                try{if(!Apply(op,args)){ReleaseScene(null,"failed");return;}}
                finally{sceneApplying=false;}
            }
            ReleaseScene(null,"complete");
        }catch(Exception e){ReleaseScene(null,"failed");S?.Fault("scene",e);}
    }
}
