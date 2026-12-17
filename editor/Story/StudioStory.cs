using System;
using System.IO;
using System.Collections.Generic;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;

namespace Planeptune.Story;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("local.svs.studio.story","Planeptune Studio · Scenarios","1.0.0")]
public sealed class StudioStory:BasePlugin {
    private static readonly Dictionary<uint,string> scenes=new();
    public override void Load(){
        var folder=Path.Combine(Path.GetDirectoryName(typeof(StudioStory).Assembly.Location)!,"Resources");
        if(!Directory.Exists(folder))return;
        foreach(var path in Directory.GetFiles(folder,"*.jp.csv")){
            if(uint.TryParse(Path.GetFileName(path).Split('.')[0],out var id) && id>=80080001 && id<=80089999)
                scenes.Add(id,Path.Combine(folder,id.ToString()));
        }
        if(scenes.Count>0)new Harmony("local.svs.studio.story").Patch(
            AccessTools.DeclaredMethod(typeof(AdvFileScenario),"Create",new[]{typeof(uint)}),
            prefix:new HarmonyMethod(typeof(StudioStory),nameof(Create)));
        Log.LogInfo("Story files: "+scenes.Count);
    }
    private static bool Create(AdvFileScenario __instance,uint __0){
        if(!scenes.TryGetValue(__0,out string? path))return true;
        try{
            var data=File.ReadAllBytes(path+(Common.Const.kLanguage==Common.Const.Language.JP?".jp.csv":".multi.csv"));
            __instance.file_no_=__0;
            var item=__instance.CreateItem();
            item.Setup(data);
            __instance.item_=item;
            __instance.Listup(item);
            __instance.IsSetup=true;
            return false;
        }catch(Exception e){UnityEngine.Debug.LogError("[StudioStory] "+e);return true;}
    }
}
