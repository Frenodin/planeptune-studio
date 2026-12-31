using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace Svs.ModManager {
    // Edit only known values that the running version of SVS Fix has already written.
    public sealed class FixConfig {
        public const string PathInGame=@"BepInEx\config\local.svsfix.cfg";
        public static readonly string[] Scales={"60","70","80","90","100","110","125","150"};
        public static readonly string[] Languages={"Russian","English"};
        static readonly string[] Toggles={
            "ExplorationInterpolation.Enabled","ExplorationInterpolation.InterpolateCamera",
            "ExplorationInterpolation.SamplePhysicsSteps","Rendering.FieldReflections",
            "Rendering.GpuFloorProjection","HairPhysics.Enabled"
        };
        readonly Dictionary<string,Group> values=new Dictionary<string,Group>(StringComparer.OrdinalIgnoreCase);
        readonly byte[] snapshot;
        readonly string file,text;
        static readonly UTF8Encoding Utf=new UTF8Encoding(false,true);
        static void Regular(string path){
            var info=new FileInfo(path);
            if(!info.Exists || info.Length>4*1024*1024 || (info.Attributes & FileAttributes.ReparsePoint)!=0)
                throw new IOException(path);
            for(var parent=info.Directory;parent!=null;parent=parent.Parent)
                if((parent.Attributes & FileAttributes.ReparsePoint)!=0)throw new IOException(parent.FullName);
        }
        static bool Valid(string key,string token){
            if(key=="Menu.ScalePercent")return Scales.Contains(token);
            if(key=="Menu.Language")return Languages.Contains(token);
            return Toggles.Contains(key) && (token=="true" || token=="false");
        }
        public FixConfig(string game){
            file=Path.Combine(game,PathInGame);
            Regular(file);
            snapshot=File.ReadAllBytes(file);
            // Keep the original BOM and line terminators, including mixed line endings.
            text=Utf.GetString(snapshot);
            string section="";
            foreach(Match m in Regex.Matches(text,@"(?m)^[\uFEFF \t]*(?:\[(?<section>[^\]\r\n]+)\]|(?<key>\w+)[ \t]*=[ \t]*(?<value>[^ \t\r\n;#]*))")){
                if(m.Groups["section"].Success){section=m.Groups["section"].Value.Trim();continue;}
                var name=section+"."+m.Groups["key"].Value;
                if(name!="Menu.ScalePercent" && name!="Menu.Language" && !Toggles.Contains(name))continue;
                if(values.ContainsKey(name))throw new InvalidDataException("Duplicate / Повтор · "+name);
                values.Add(name,m.Groups["value"]);
            }
        }
        public string Get(string name){
            Group g;
            return values.TryGetValue(name,out g) && Valid(name,g.Value)?g.Value:null;
        }
        public bool Save(Dictionary<string,string> updates){
            var changed=new List<string>();
            foreach(var pair in updates){
                var old=Get(pair.Key);
                if(old==null || !Valid(pair.Key,pair.Value))throw new InvalidDataException(pair.Key);
                if(old!=pair.Value)changed.Add(pair.Key);
            }
            if(changed.Count==0)return false;
            var result=new StringBuilder(text);
            foreach(string k in changed.OrderByDescending(k=>values[k].Index)){
                Group g=values[k];
                result.Remove(g.Index,g.Length).Insert(g.Index,updates[k]);
            }
            Regular(file);
            string temp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{
                var raw=Utf.GetBytes(result.ToString());
                using(var output=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                    output.Write(raw,0,raw.Length);
                    output.Flush(true);
                }
                if(!File.ReadAllBytes(file).SequenceEqual(snapshot))
                    throw new IOException("File changed. Reopen settings. / Файл изменился. Откройте настройки заново.");
                File.Replace(temp,file,file+".studio-"+Guid.NewGuid().ToString("N")+".bak");
                return true;
            }finally{if(File.Exists(temp))File.Delete(temp);}
        }
    }
}
