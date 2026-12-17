using System;
using HarmonyLib;
using UnityEngine;

// Test observer only. Do not change the results of Unity callbacks or handle their exceptions.
public sealed partial class DialogueAudit {
    static int transitionFrame = -1;
    static void TraceTransition(){
        if(Environment.GetEnvironmentVariable("SVS_LIVE_TRACE")!="1")return;
        var observer = new Harmony("local.svs.audit.transition");
        observer.Patch(AccessTools.Method(typeof(MapPlayComponent),"LoadLocatorListRemove"),
            prefix:new HarmonyMethod(typeof(DialogueAudit),nameof(TraceRemoval)));
        observer.Patch(AccessTools.DeclaredMethod(typeof(TMPro.TMP_SubMeshUI),"OnDisable"),
            prefix:new HarmonyMethod(typeof(DialogueAudit),nameof(TraceTextDisable)));
    }
    static bool TransitionReady(bool onField){
        if(transitionFrame<0){
            transitionFrame=Time.frameCount;
            Debug.Log($"TRANSITION ready frame={transitionFrame} field={onField} from={RpgCore.GetDungeonDatabase()?.IdNumber}");
        }
        int delay=int.Parse(Environment.GetEnvironmentVariable("SVS_LIVE_DELAY")??"0");
        if(onField && (Time.frameCount-transitionFrame)%30==0){
            var map=MapManager.GetMapPlay();
            Debug.Log($"TRANSITION state frame={Time.frameCount} map={map?.IsMapReady()} locators={map?.IsLoadLocatorReady()} division={map?.IsMapDivisionReady()}");
        }
        if(Time.frameCount-transitionFrame<delay)return false;
        return true;
    }
    static string Tree(Component item){
        if(item==null)return "<gone>";
        Transform t=item.transform;
        string path=t.name;
        for(int i=0;i<14 && t.parent!=null;i++){t=t.parent;path=t.name+"/"+path;}
        return path;
    }
    static void TraceRemoval(MapLocatorComponent __0){
        try { Debug.Log($"TRANSITION locator frame={Time.frameCount} path={Tree(__0)}"); }
        catch(Exception e){Debug.Log("TRANSITION observer error "+e.Message);}
    }
    static void TraceTextDisable(TMPro.TMP_SubMeshUI __instance){
        try { Debug.Log($"TRANSITION text frame={Time.frameCount} path={Tree(__instance)}"); }
        catch(Exception e){Debug.Log("TRANSITION observer error "+e.Message);}
    }
}
