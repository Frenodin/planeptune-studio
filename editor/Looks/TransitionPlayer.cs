using System;
using System.IO;
using System.Text.Json;
using UnityEngine;
using Object=UnityEngine.Object;

namespace Planeptune.Looks;

internal static class TransitionPlayer {
    static int seenActor,seenModel;
    static bool seenBattle;
    static Transform? visual;
    static Mesh? mesh;
    static Material? ink;
    static GameObject? effect;
    static Vector3 initial,applied;
    static Quaternion rest,turned;
    static Color tint;
    static float elapsed;
    static bool posed;
    internal static Transition Read(JsonElement v){
        var rows=v.GetProperty("keys");
        if(rows.GetArrayLength() is <1 or >12)throw new InvalidDataException("HDD keys");
        var cue=new Transition{
            ms=v.GetProperty("ms").GetInt32(),count=v.GetProperty("count").GetInt32(),
            shape=v.GetProperty("shape").GetString()!,color=v.GetProperty("color").GetString()!,
            keys=new int[rows.GetArrayLength()][]
        };
        int n=0;
        foreach(var row in rows.EnumerateArray()){
            if(row.GetArrayLength()!=6)throw new InvalidDataException("HDD key");
            var values=cue.keys[n++]=new int[6];
            for(int j=0;j<6;j++)values[j]=row[j].GetInt32();
        }
        if(!cue.Valid())throw new InvalidDataException("HDD transition");
        return cue;
    }
    internal static void ResetPose(){
        if(posed && visual!=null){
            if(visual.localPosition==applied)visual.localPosition=initial;
            if(visual.localRotation==turned)visual.localRotation=rest;
        }
        posed=false;
    }
    internal static void Forget(){Stop();seenActor=seenModel=0;}
    internal static void Stop(){
        ResetPose();
        visual=null;
        if(effect!=null){effect.SetActive(false);Object.Destroy(effect);}
        if(mesh!=null)Object.Destroy(mesh);
        if(ink!=null)Object.Destroy(ink);
        effect=null;mesh=null;ink=null;
    }
    static void Begin(GameObject root,Transition cue){
        // Move only the visual child. The actor, collision and movement controller stay untouched.
        visual=root.transform.Find(root.name.Substring(0,5));
        if(visual==null || cue.shape=="none")return;
        var shader=Shader.Find("Sprites/Default");
        if(shader==null || !shader.isSupported){Stop();return;}
        var geometry=new Transition.Surface(cue);
        var vertices=new Vector3[geometry.xyz.Count/3];
        var colors=new Color32[vertices.Length];
        for(int i=0;i<vertices.Length;i++){
            vertices[i]=new Vector3(geometry.xyz[i*3],geometry.xyz[i*3+1],geometry.xyz[i*3+2]);
            colors[i]=new Color32(255,255,255,255);
        }
        uint c=Convert.ToUInt32(cue.color,16);
        tint=new Color((c>>16)/255f,((c>>8)&255)/255f,(c&255)/255f,0);
        const string label="StudioLooks.Transition";
        effect=new GameObject(label);effect.SetActive(false);
        effect.layer=visual.gameObject.layer;
        effect.transform.SetParent(root.transform,false);
        mesh=new Mesh{name=label};mesh.vertices=vertices;mesh.colors32=colors;
        mesh.triangles=geometry.triangles.ToArray();mesh.RecalculateBounds();
        ink=new Material(shader){name=label};
        effect.AddComponent<MeshFilter>().sharedMesh=mesh;
        effect.AddComponent<MeshRenderer>().sharedMaterial=ink;
        effect.SetActive(true);
    }
    internal static void Play(GameObject root,int key,bool battle,Transition cue){
        int id=root.GetInstanceID();
        if(seenActor!=key || seenModel!=id || seenBattle!=battle){
            Stop();
            seenActor=key;seenModel=id;seenBattle=battle;
            elapsed=0;
            Begin(root,cue);
        }else if(visual==null){
            if(effect!=null || mesh!=null || ink!=null)Stop();
            return;
        }else elapsed+=Time.deltaTime*1000;
        if(visual==null || !visual.gameObject.activeInHierarchy || elapsed>=cue.ms){Stop();return;}
        var frame=cue.Sample(elapsed/cue.ms);
        initial=visual.localPosition;rest=visual.localRotation;
        applied=initial+Vector3.up*frame.lift;
        turned=Quaternion.Euler(0,frame.yaw,0)*rest;
        posed=true;
        visual.localPosition=applied;visual.localRotation=turned;
        if(effect==null || ink==null)return;
        var t=effect.transform;
        t.localPosition=Vector3.up*frame.height;t.localRotation=Quaternion.Euler(0,frame.spin,0);
        t.localScale=new Vector3(frame.radius,1,frame.radius);
        tint.a=frame.opacity;
        ink.SetColor("_Color",tint);
    }
}
