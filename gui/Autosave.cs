using System;
using System.IO;
using System.Text;
using System.Windows;
using System.Windows.Threading;
using System.Web.Script.Serialization;

namespace Svs.ModManager {
    // Recovery copies are never project documents or export inputs.
    internal sealed class Autosave {
        readonly DispatcherTimer timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(800)};
        readonly Action<string> error;
        string path,data;
        internal static string Folder {get{return Path.Combine(EditorRuntime.Projects,".drafts");}}
        internal static string FileFor(string key){return Path.Combine(Folder,key+".json");}
        internal static JavaScriptSerializer Json(){return new JavaScriptSerializer{MaxJsonLength=16777216};}
        internal Autosave(Window w,Action<string> report){
            error=report;timer.Tick+=delegate{Flush();};w.Closed+=delegate{Flush();};
        }
        internal void Schedule(string key,string text){
            string next=FileFor(key);
            if(path!=next)Flush();
            path=next;data=text;timer.Stop();timer.Start();
        }
        internal void Flush(){
            timer.Stop();if(path==null)return;
            try{
                Directory.CreateDirectory(Folder);
                string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
                try{
                    File.WriteAllText(temp,data,new UTF8Encoding(false));
                    if(File.Exists(path))File.Replace(temp,path,null);
                    else File.Move(temp,path);
                }finally{File.Delete(temp);}
                path=data=null;
            }catch(Exception e){error(e.Message);}
        }
        internal void Clear(string key){
            if(FileFor(key)==path){timer.Stop();path=data=null;}
            try{if(File.Exists(FileFor(key)))File.Delete(FileFor(key));}catch(Exception e){error(e.Message);}
        }
    }
}
