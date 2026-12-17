using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using UnityEngine;

namespace Planeptune.Characters;

// A short damped pendulum for each eligible secondary joint. Never touches the game's own skeleton.
internal sealed class SecondaryMotion {
    internal sealed class Settings {
        public readonly float Hair,Cloth,Trim;
        static float Read(JsonElement node,string key){
            if(!node.TryGetProperty(key,out var v))return 0;
            int n=v.GetInt32();
            if(n<0 || n>100)throw new InvalidDataException(key);
            return n*.01f;
        }
        public Settings(JsonElement node){Hair=Read(node,"hair");Cloth=Read(node,"cloth");Trim=Read(node,"trim");}
    }
    sealed class Spring {
        public readonly Transform Joint;
        readonly Vector3 axis;
        readonly float factor;
        Quaternion rest;
        Vector3 prev,tip,velocity;
        bool valid;
        public Spring(Transform joint,Transform child,float strength){
            Joint=joint;axis=child.localPosition.normalized;factor=strength;
            rest=joint.localRotation;
        }
        public void Restore(){if(Joint)Joint.localRotation=rest;}
        public float Tick(float dt){
            if(!Joint)return 0;
            rest=Joint.localRotation;
            var point=Joint.position;
            var basis=Joint.rotation;
            var dir=basis*axis;
            var goal=point+dir*.14f;
            if(!valid || dt>.15f || (point-prev).sqrMagnitude>.25f){
                tip=goal;velocity=Vector3.zero;prev=point;valid=true;
                return 0;
            }
            float rate=24-12*factor;
            int steps=Math.Clamp((int)(dt*120)+1,1,18);
            float h=dt/steps;
            // Keep the pivot moving with its parent and retain a bounded inertial component.
            tip+=(point-prev)*(1-.32f*factor);
            prev=point;
            for(int i=0;i<steps;i++){
                velocity+=((goal-tip)*(rate*rate)-velocity*(1.55f*rate)+Vector3.down*(2.5f*factor))*h;
                tip+=velocity*h;
            }
            var vector=tip-point;
            if(vector.sqrMagnitude<1e-8f)return 0;
            var delta=Quaternion.FromToRotation(dir,vector.normalized);
            var limited=Quaternion.RotateTowards(Quaternion.identity,delta,12*factor);
            Joint.rotation=limited*basis;
            return trace?Quaternion.Angle(Quaternion.identity,limited):0;
        }
    }
    static readonly bool trace=Environment.GetEnvironmentVariable("SVS_AUDIT_SPRINGS")=="1";
    readonly List<Spring> joints=new();
    float last=-1,peak;
    int count;
    public SecondaryMotion(GameObject visual,Settings settings){
        int hair=0,cloth=0,trim=0;
        foreach(var t in visual.GetComponentsInChildren<Transform>(true)){
            if(t.childCount!=1)continue;
            string name=t.name.ToLowerInvariant();
            if(!name.StartsWith("dpb_") && !name.StartsWith("fpb_"))continue;
            int kind=name.Contains("hair")?1:name.Contains("skirt") || name.Contains("coat") || name.Contains("cloth")?2:
                name.Contains("himo") || name.Contains("ribbon") || name.Contains("chain") || name.Contains("acc_")?3:0;
            float strength=kind==1?settings.Hair:kind==2?settings.Cloth:kind==3?settings.Trim:0;
            if(strength==0)continue;
            var child=t.GetChild(0);
            if(child.localPosition.sqrMagnitude<1e-10f)continue;
            joints.Add(new Spring(t,child,strength));
            if(kind==1)hair++;else if(kind==2)cloth++;else trim++;
            if(joints.Count>=128)break;
        }
        if(trace)Debug.Log($"[StudioHeroes] springs hair={hair} cloth={cloth} trim={trim}");
    }
    public void Restore(){foreach(var s in joints)s.Restore();}
    public void Tick(){
        float now=Time.time;
        float dt=last<0?1:now-last;
        last=now;
        foreach(var s in joints)peak=Math.Max(peak,s.Tick(dt));
        if(trace && ++count==30)Debug.Log($"[StudioHeroes] springs samples={count} peakMilliDeg={(int)(peak*1000)}");
    }
}
