using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace Svs.ModManager {
    internal static class StudioTiming {
        internal static long Manager,Window,Backend,Records,Images,Interface,Total;
        internal static int Count;
        internal static void Record(long opening,long backend,long records,long images,long ui,int count,long searchMs){
            Window=opening;Backend=backend;Records=records;Images=images;Interface=ui;
            Total=opening+backend+records+images+ui;Count=count;
            try{
                var path=Path.Combine(Path.GetDirectoryName(EditorText.Preference),"studio-startup.jsonl");
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                var entry=new JavaScriptSerializer().Serialize(new{utc=DateTime.UtcNow.ToString("o"),
                    managerMs=Manager,editorWindowMs=Window,backendMs=Backend,decodeMs=Records,
                    picturesMs=Images,bindMs=Interface,searchReadyMs=searchMs,editorMs=Total,records=Count})+Environment.NewLine;
                if(File.Exists(path) && new FileInfo(path).Length>256*1024)
                    File.WriteAllText(path,entry,new UTF8Encoding(false));
                else File.AppendAllText(path,entry,new UTF8Encoding(false));
            }catch(IOException){}catch(UnauthorizedAccessException){}
        }
    }
}
