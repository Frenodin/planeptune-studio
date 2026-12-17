using System;
using System.IO;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text.Json;

namespace Planeptune.Worlds;
public sealed partial class StudioWorld {
    sealed class State {
        public int Version {get;set;}
        public uint Map {get;set;}
        public int Current {get;set;}=-1;
        public string Slot {get;set;}="";
        public Dictionary<int,Area> Areas {get;set;}=new();
    }
    sealed class Area {
        public string Source {get;set;}="";
        public float[] Player {get;set;}=Array.Empty<float>();
        public Dictionary<string,int> Flags {get;set;}=new();
        public Dictionary<string,float[]> Units {get;set;}=new();
    }
    static string Hash(string file){
        using var sha=SHA256.Create();
        using var input=File.OpenRead(file);
        return Convert.ToHexString(sha.ComputeHash(input));
    }
    static string SectionKey(string section){
        var folder=Path.GetDirectoryName(section)!;
        string key="";
        foreach(var name in new[]{"section.svw","actors.json","events.json","routes.svr","nav.bin"}){
            string file=Path.Combine(folder,name);
            key+=File.Exists(file)?Hash(file):"-";
        }
        return key;
    }
    static void CheckPose(float[] v){
        if(v==null || v.Length!=4 || !float.IsFinite(v[3]) ||
           !(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]<180000f*180000f))throw new InvalidDataException("Saved pose");
    }
    // Read only the sidecar of the slot selected by the native loader.
    // Reordering a package can change numeric indices without changing its sections.
    static State LoadSlot(string file,IReadOnlyList<string> sections){
        string side=file+".svsworldstate";
        if(!File.Exists(side))return new State();
        if(new FileInfo(side).Length>16<<20)throw new InvalidDataException("World slot size");
        var value=JsonSerializer.Deserialize<State>(File.ReadAllBytes(side));
        if(value==null || value.Version!=1)throw new InvalidDataException("World slot version");
        if(value.Slot!=Hash(file))throw new InvalidDataException("World slot mismatch");
        if(value.Areas==null || value.Areas.Count>32 || value.Current< -1 ||
            (value.Current>=0 && (!value.Areas.ContainsKey(value.Current) || value.Map==0)))
            throw new InvalidDataException("World slot section");
        var bound=new Dictionary<int,Area>();
        var keys=new Dictionary<int,string>();
        string Key(int n){
            if(!keys.TryGetValue(n,out var key))keys[n]=key=SectionKey(sections[n]);
            return key;
        }
        int current=-1;
        foreach(var pair in value.Areas){
            var area=pair.Value;
            if(pair.Key<0 || pair.Key>=32 || area==null || String.IsNullOrEmpty(area.Source) ||
                area.Flags==null || area.Units==null || area.Units.Count>512 || area.Flags.Count>4608)
                throw new InvalidDataException("Saved section");
            CheckPose(area.Player);
            foreach(var unit in area.Units.Values)CheckPose(unit);
            foreach(int flag in area.Flags.Values)if(flag<0 || flag>7)throw new InvalidDataException("Saved flags");
            int index=pair.Key;
            if(index>=sections.Count || Key(index)!=area.Source){
                index=-1;
                for(int i=0;i<sections.Count;i++)if(Key(i)==area.Source){
                    if(index>=0)throw new InvalidDataException("Ambiguous world section");
                    index=i;
                }
                if(index<0)throw new InvalidDataException("World content changed");
            }
            if(bound.ContainsKey(index))throw new InvalidDataException("Duplicate world section");
            bound.Add(index,area);
            if(pair.Key==value.Current)current=index;
        }
        value.Current=current;value.Areas=bound;
        return value;
    }
}
