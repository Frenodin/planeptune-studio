using System;
using UnityEngine;
using UnityEngine.Rendering;

namespace Planeptune.Maps;

public sealed partial class StudioMapTransforms {
    private static Action? resetLight;
    private static Color Rgb(string s){
        int n=Convert.ToInt32(s.Substring(1),16);
        return new Color((n>>16)/255f,((n>>8)&255)/255f,(n&255)/255f);
    }
    private static void RestoreAtmosphere(){
        var reset=resetLight;
        resetLight=null;
        if(reset==null)return;
        try{reset();}catch(Exception e){warn("Restore lighting: "+e.Message);}
    }
    private static void LightMap(){
        if(resetLight!=null || !maps.TryGetValue(Current(),out var map) || map.environment==null)return;
        var env=map.environment;
        try{
            var camera=Camera.main;
            var oldColor=camera!=null?camera.backgroundColor:Color.black;
            var clear=camera!=null?camera.clearFlags:CameraClearFlags.Skybox;
            var oldFog=RenderSettings.fog;
            var oldFogMode=RenderSettings.fogMode;
            var oldFogColor=RenderSettings.fogColor;
            var oldDensity=RenderSettings.fogDensity;
            var oldAmbient=RenderSettings.ambientLight;
            var oldMode=RenderSettings.ambientMode;
            var original=RenderSettings.sun;
            var sun=original;
            if(sun==null){
                foreach(var light in UnityEngine.Object.FindObjectsOfType<Light>()){
                    if(light.enabled && light.type==LightType.Directional){sun=light;break;}
                }
            }
            bool created=sun==null;
            if(created){
                sun=new GameObject("Studio sun").AddComponent<Light>();
                sun.type=LightType.Directional;
            }
            var tint=sun.color;var rotation=sun.transform.rotation;var strength=sun.intensity;
            resetLight=()=>{
                if(camera!=null){camera.backgroundColor=oldColor;camera.clearFlags=clear;}
                RenderSettings.fog=oldFog;RenderSettings.fogColor=oldFogColor;
                RenderSettings.fogDensity=oldDensity;RenderSettings.fogMode=oldFogMode;
                RenderSettings.ambientMode=oldMode;
                if(oldMode==AmbientMode.Flat)RenderSettings.ambientLight=oldAmbient;
                RenderSettings.sun=original;
                if(sun!=null){
                    if(created)UnityEngine.Object.Destroy(sun.gameObject);
                    else{sun.color=tint;sun.transform.rotation=rotation;sun.intensity=strength;}
                }
            };
            RenderSettings.fog=env.density>0;RenderSettings.fogDensity=env.density;
            RenderSettings.fogMode=FogMode.Exponential;RenderSettings.fogColor=Rgb(env.fog);
            RenderSettings.ambientMode=AmbientMode.Flat;RenderSettings.ambientLight=Rgb(env.ambient);
            RenderSettings.sun=sun;
            sun.color=Rgb(env.sun);sun.intensity=env.intensity;
            sun.transform.rotation=Quaternion.Euler(env.elevation,env.yaw,0);
            if(camera!=null){
                camera.clearFlags=CameraClearFlags.SolidColor;
                camera.backgroundColor=Rgb(env.sky);
            }
        }catch(Exception e){warn("Map lighting: "+e.Message);RestoreAtmosphere();}
    }
}
