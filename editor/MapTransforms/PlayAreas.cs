using System;
using UnityEngine;

namespace Planeptune.Maps;

public sealed partial class StudioMapTransforms {
    private static GameObject? areas;
    private static IntPtr ownerField;
    private static uint areaMap;
    private static bool transit,areaError;
    private static Region? visited;
    private static Vector3 Position(double[] p)=>new((float)p[0],(float)p[1],(float)p[2]);
    private static bool Near(Vector3 point,Vector3 pad){
        var d=point-pad;
        return Math.Abs(d.y)<1.25f && d.x*d.x+d.z*d.z<.85f;
    }
    private static void BuildAreas(DungeonMain field,MapFile file){
        areas=new GameObject("Studio areas");
        areas.transform.SetParent(field.transform,true);
        int floor=field.unit_control_.GetFloorLayer();
        foreach(var area in file.regions){
            var root=new GameObject("Area "+area.name);
            root.transform.SetParent(areas.transform,true);
            foreach(var p in area.Blocks(true)){
                var cube=GameObject.CreatePrimitive(PrimitiveType.Cube);
                cube.transform.SetParent(root.transform,true);
                cube.transform.position=new Vector3((float)p.x,(float)p.y,(float)p.z);
                cube.transform.localScale=new Vector3((float)p.w,(float)p.h,(float)p.d);
                cube.GetComponent<Collider>().enabled=p.solid;
                if(p.solid && floor>=0 && floor<32)cube.layer=floor;
                var render=cube.GetComponent<Renderer>();
                var props=new MaterialPropertyBlock();
                var color=Rgb("#"+p.color.ToString("X6"));
                props.SetColor("_Color",color);props.SetColor("_BaseColor",color);
                render.SetPropertyBlock(props);
            }
        }
    }
    private static void UpdateAreas(DungeonMain __instance){
        if(__instance==null || DbPlayerCore.GetNowGamePartID()!=GamePartID.DUNGEON)return;
        uint id=Current();
        if(ownerField!=__instance.Pointer || id!=areaMap){
            if(areas!=null)UnityEngine.Object.Destroy(areas);
            areas=null;areaMap=id;ownerField=__instance.Pointer;transit=true;visited=null;areaError=false;
        }
        if(areaError || !maps.TryGetValue(id,out var map) || map.regions.Length==0)return;
        try{
            var leader=__instance.unit_control_;
            if(leader==null || !__instance.IsReadyUI() || !__instance.IsEventEnd() || __instance.dungeon_pause_ ||
                __instance.IsEncounterBattle() || Time.timeScale<=0)return;
            if(areas==null)BuildAreas(__instance,map);
            Vector3 pos=leader.GetPosition();
            bool near=false;
            foreach(var area in map.regions){
                Vector3 gate=Position(area.gate);
                bool enter=Near(pos,gate);
                bool leave=Near(pos,Position(area.Position('E')));
                var delta=pos-Position(area.center);
                bool fell=visited==area && delta.y < -2f;
                if(!enter && !leave && !fell)continue;
                near=true;
                if(transit && !fell)break;
                visited=enter?area:null;transit=true;
                Vector3 destination=enter?Position(area.Position('S')):gate;
                __instance.TeleportPosition(destination+Vector3.up*.12f,leader.GetRotationDegreeY(),true);
                break;
            }
            if(!near)transit=false;
        }catch(Exception e){
            areaError=true;
            warn("Area "+id+": "+e.Message);
        }
    }
}
