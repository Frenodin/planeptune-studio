using System;
using System.IO;
using System.Text.Json;
using System.Collections.Generic;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using UnityEngine;

namespace Planeptune.Media;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("local.svs.studio.media","Planeptune Studio · Media","1.0.0")]
public sealed class StudioMedia:BasePlugin {
    internal const MmConst.ARCID Archive=(MmConst.ARCID)9180;
    internal static string PathToArchive="";
    internal static readonly Dictionary<string,string> Paths=new(StringComparer.OrdinalIgnoreCase);
    public override void Load(){
        string root=Path.Combine(Path.GetDirectoryName(typeof(StudioMedia).Assembly.Location)!,"Resources");
        PathToArchive=Path.Combine(root,"media.cpk");
        if(!File.Exists(PathToArchive))return;
        foreach(string value in JsonSerializer.Deserialize<string[]>(File.ReadAllText(Path.Combine(root,"paths.json")))!){
            if(!value.StartsWith("Assets/Project/AppData/") || value.Contains("..") || !(value.EndsWith(".hca") || value.EndsWith(".usm")))
                throw new InvalidDataException(value);
            Paths.Add(value,value);
        }
        var method=AccessTools.DeclaredMethod(typeof(IOUtility),"IsFileExsistArchive",new[]{typeof(MmConst.ARCID),
            typeof(MmConst.ARCID).MakeByRefType(),typeof(string),typeof(string).MakeByRefType(),typeof(IOUtility.LanguageCheckType),typeof(bool)});
        new Harmony("local.svs.studio.media").Patch(method,postfix:new HarmonyMethod(typeof(StudioMedia),nameof(Resolve)));
        AddComponent<ArchivePump>();
    }
    static void Resolve(ref MmConst.ARCID __1,ref string __3,bool __result){
        if(!__result || !ArchivePump.Ready || string.IsNullOrEmpty(__3))return;
        if(!Paths.TryGetValue(__3.Replace('\\','/'),out var path))return;
        __1=Archive;__3=path;
    }
}

public sealed class ArchivePump:MonoBehaviour {
    public ArchivePump(IntPtr ptr):base(ptr){}
    internal static bool Ready;
    bool own;
    float next;
    public void Update(){
        if(Time.unscaledTime<next)return;
        next=Time.unscaledTime+(Ready?2f:.25f);
        if(!MmFileSystem.Exists || MmFileSystem.Instance is not {} fs){Ready=own=false;return;}
        var id=StudioMedia.Archive;
        if(fs.SearchBindChannel(id)==null)own=fs.EntryArchiveFile(id,StudioMedia.PathToArchive);
        Ready=own && fs.IsArchiveFileReady(id);
    }
}
