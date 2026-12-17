using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace Svs.ModManager {
    internal sealed class LuaProfile {
        internal sealed class Row {
            public string Mod {get;set;}
            public string Event {get;set;}
            public long Calls {get;set;}
            public long Time {get;set;}
            public long Max {get;set;}
            public long Bytes {get;set;}
            public long TotalBytes {get;set;}
            public double Average {get{return Time/(double)Calls;}}
            public double TotalMs {get{return Time/1000.0;}}
            public double MaxKiB {get{return Bytes/1024.0;}}
            public double MeanKiB {get{return TotalBytes/(1024.0*Calls);}}
        }
        // Per-call observations take constant space per (mod, event). Log reads never execute code.
        readonly Dictionary<string,Dictionary<string,Row>> mods=new Dictionary<string,Dictionary<string,Row>>(StringComparer.Ordinal);
        internal int Skipped;
        internal int Groups;
        internal void Add(string mod,string name,long micros,long bytes){
            if(String.IsNullOrEmpty(mod) || mod.Length>80 || String.IsNullOrEmpty(name) || name.Length>64 ||
               micros<0 || micros>60000000 || bytes<0 || bytes>64L*1024*1024){Skipped++;return;}
            Dictionary<string,Row> events;
            Row row;
            if(!mods.TryGetValue(mod,out events)){
                if(mods.Count>=128){Skipped++;return;}
                mods[mod]=events=new Dictionary<string,Row>(StringComparer.Ordinal);
            }
            if(!events.TryGetValue(name,out row)){
                if(events.Count>=128){Skipped++;return;}
                events[name]=row=new Row{Mod=mod,Event=name};Groups++;
            }
            row.Calls++;
            row.Time+=micros;
            row.Max=Math.Max(row.Max,micros);
            row.Bytes=Math.Max(row.Bytes,bytes);
            row.TotalBytes+=bytes;
        }
        internal Row[] Rows(string query){
            return mods.Values.SelectMany(m=>m.Values).Where(r=>String.IsNullOrEmpty(query) ||
                r.Mod.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0 ||
                r.Event.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0)
                .OrderByDescending(r=>r.Average).ThenByDescending(r=>r.Time).ThenBy(r=>r.Mod,StringComparer.Ordinal).ToArray();
        }
        const string Marker="lua.done|";
        static readonly Regex Entry=new Regex(@"^lua\.done\|([a-z0-9._-]{1,80})\|([a-z.]{1,64})\|\{([^{}]{1,250})\}\s*$",RegexOptions.CultureInvariant);
        static readonly Regex Number=new Regex("^\\s*\"([a-zA-Z]+)\"\\s*:\\s*([0-9]{1,12})\\s*$",RegexOptions.CultureInvariant);
        internal void Line(string line){
            int at=line.IndexOf(Marker,StringComparison.Ordinal);
            if(at<0)return;
            if(at!=0 && !line.Substring(0,at).EndsWith("|svs.lua|",StringComparison.Ordinal))return;
            var m=Entry.Match(line.Substring(at));
            if(!m.Success){Skipped++;return;}
            long time=-1,bytes=-1;
            foreach(string pair in m.Groups[3].Value.Split(',')){
                var field=Number.Match(pair);
                if(!field.Success){Skipped++;return;}
                string key=field.Groups[1].Value;
                long value=Int64.Parse(field.Groups[2].Value,CultureInfo.InvariantCulture);
                if(key=="micros" && time<0)time=value;
                else if(key=="memory" && bytes<0)bytes=value;
                else if(key!="instructionBlocks"){Skipped++;return;}
            }
            Add(m.Groups[1].Value,m.Groups[2].Value,time,bytes);
        }
        internal static LuaProfile Read(string path){
            var stats=new LuaProfile();
            using(var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete)){
                long length=file.Length;
                // Bound memory even on a single damaged log line. Read only the original snapshot.
                byte[] block=new byte[65536],line=new byte[4096];
                int used=0;
                while(length>0){
                    int n=file.Read(block,0,(int)Math.Min(block.Length,length));
                    if(n==0)break;
                    length-=n;
                    for(int i=0;i<n;i++){
                        if(block[i]==10){
                            if(used>0 && used<=line.Length)stats.Line(Encoding.UTF8.GetString(line,0,used).TrimStart('\ufeff'));
                            else if(used>line.Length)stats.Skipped++;
                            used=0;
                        }else if(used<line.Length)line[used++]=block[i];
                        else used=line.Length+1;
                    }
                }
                if(used>0 && used<=line.Length)stats.Line(Encoding.UTF8.GetString(line,0,used).TrimStart('\ufeff'));
                else if(used>line.Length)stats.Skipped++;
            }
            return stats;
        }
    }
}
