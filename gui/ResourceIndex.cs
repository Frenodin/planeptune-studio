using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Threading;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        // One independent shard per language and installation slot. The PC catalog
        // is supplied by the open editor so unsaved names take priority.
        internal int reusedIndexes;
        bool refreshIndex;
        static string Stamp(string folder,string exe,string scripts,CancellationToken cancel){
            using(var sha=SHA256.Create()){
                var buffers=new Stack<DirectoryInfo>();
                buffers.Push(new DirectoryInfo(folder));
                Action<FileInfo> add=f=>{
                    cancel.ThrowIfCancellationRequested();
                    byte[] data=Encoding.UTF8.GetBytes(f.FullName+"\0"+f.Length+"\0"+f.LastWriteTimeUtc.Ticks+"\0");
                    sha.TransformBlock(data,0,data.Length,data,0);
                };
                add(new FileInfo(exe));
                foreach(var f in new DirectoryInfo(scripts).GetFiles("*.py").OrderBy(v=>v.Name,StringComparer.Ordinal))add(f);
                while(buffers.Count>0){
                    cancel.ThrowIfCancellationRequested();
                    foreach(var f in buffers.Pop().GetFileSystemInfos().OrderBy(v=>v.Name,StringComparer.Ordinal)){
                        if(f is FileInfo)add((FileInfo)f);
                        else if((f.Attributes&FileAttributes.ReparsePoint)==0)buffers.Push((DirectoryInfo)f);
                        else return null;
                    }
                }
                sha.TransformFinalBlock(new byte[0],0,0);
                return Convert.ToBase64String(sha.Hash);
            }
        }
        // This pool belongs to a single read. Never intern external paths globally.
        static void Compact(Row[] values){
            var common=new Dictionary<string,string>(StringComparer.Ordinal);
            foreach(var row in values){
                string previous;
                if(common.TryGetValue(row.Archive,out previous))row.Archive=previous;
                else if(common.Count<4096)common.Add(row.Archive,row.Archive);
                if(row.Stored==row.Bytes)row.Stored=row.Bytes;
                if(row.Archive==row.Name)row.Archive=row.Name;
            }
        }
        static Row[] Cached(string file,string stamp,CancellationToken cancel){
            using(var stream=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read|FileShare.Delete))
            using(var reader=new BinaryReader(stream,Encoding.UTF8))
            using(var sha=SHA256.Create()){
                if(stream.Length<45||stream.Length>512L*1024*1024)return null;
                var digest=reader.ReadBytes(32);
                if(!digest.SequenceEqual(sha.ComputeHash(stream)))return null;
                stream.Position=32;
                if(reader.ReadString()!=stamp)return null;
                int count=reader.ReadInt32();
                bool classified=count<0;
                if(classified)count=-count;
                if(count<1||count>2000000||count>stream.Length/9)return null;
                var values=new Row[count];
                for(int i=0;i<count;i++){
                    cancel.ThrowIfCancellationRequested();
                    var row=new Row{Name=reader.ReadString(),Archive=reader.ReadString(),Index=reader.ReadString(),
                        Stored=reader.ReadString(),Bytes=reader.ReadString(),Id=reader.ReadString(),Dlc=reader.ReadBoolean()};
                    if(reader.ReadBoolean())row.Offset=reader.ReadString();
                    if(reader.ReadBoolean())row.Hero=reader.ReadString();
                    if(classified)row.Role=reader.ReadString();
                    values[i]=row;
                }
                Compact(values);
                return stream.Position==stream.Length?values:null;
            }
        }
        static void Publish(string file,string stamp,Row[] values,CancellationToken cancel){
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            string temp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{
                using(var stream=new FileStream(temp,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None))
                using(var writer=new BinaryWriter(stream,Encoding.UTF8))
                using(var sha=SHA256.Create()){
                    writer.Write(new byte[32]);writer.Write(stamp);writer.Write(-values.Length);
                    foreach(var row in values){
                        cancel.ThrowIfCancellationRequested();
                        writer.Write(row.Name);writer.Write(row.Archive);writer.Write(row.Index);
                        writer.Write(row.Stored??"");writer.Write(row.Bytes??"");writer.Write(row.Id);writer.Write(row.Dlc);
                        writer.Write(row.Offset!=null);if(row.Offset!=null)writer.Write(row.Offset);
                        writer.Write(row.Hero!=null);if(row.Hero!=null)writer.Write(row.Hero);
                        writer.Write(row.Role??"");
                    }
                    writer.Flush();stream.Position=32;
                    var digest=sha.ComputeHash(stream);
                    stream.Position=0;writer.Write(digest);writer.Flush();stream.Flush(true);
                }
                cancel.ThrowIfCancellationRequested();
                if(File.Exists(file))File.Replace(temp,file,null);
                else File.Move(temp,file);
            }finally{if(File.Exists(temp))File.Delete(temp);}
        }
        static string IndexFile(int game){
            return Path.Combine(Path.GetDirectoryName(EditorText.Preference),"ResourceIndex-v1",apps[game]+(EditorText.English?".en":".ru")+".idx");
        }
        Row[] ReadIndex(string folder,int game,CancellationToken token,IProgress<Tuple<int,int,string>> reporter,Action<string> onStamp=null){
            Validate(folder,game);
            if(game==VitaIndex)return ReadResources(folder,token,game,onStamp!=null);
            string file=IndexFile(game);
            string stamp=null;
            try{
                stamp=Stamp(folder,cli,Path.GetDirectoryName(gmrScript),token);
                if(onStamp!=null)onStamp(stamp);
                if(stamp!=null && !refreshIndex && File.Exists(file)){
                    var cached=Cached(file,stamp,token);
                    if(cached!=null){Interlocked.Increment(ref reusedIndexes);return cached;}
                }
            }catch(IOException){}catch(UnauthorizedAccessException){}catch(FormatException){}
            var values=ScanIndex(folder,game,token,reporter);
            Compact(values);
            ClassifyRows(values,game,token);
            if(stamp!=null && values.Length!=0){
                try{
                    if(stamp==Stamp(folder,cli,Path.GetDirectoryName(gmrScript),token))Publish(file,stamp,values,token);
                }catch(IOException){}catch(UnauthorizedAccessException){}
            }
            return values;
        }
    }
}
