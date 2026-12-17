using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Reflection;
using System.Security.Cryptography;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using Svs.ModManager;

namespace Studio.Setup {
    public static class Install {
        static readonly UTF8Encoding Utf=new UTF8Encoding(false,true);
        const string Active="active-version.txt", Prefix="Planeptune Studio/", Launcher="Planeptune Studio.exe";
        static readonly Regex Version=new Regex(@"\Av-[0-9a-f]{16}\z");
        static string Hash(Stream stream){using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();}
        static string Digest(string path){using(var s=File.OpenRead(path))return Hash(s);}
        static void NoLink(string path){
            for(var p=new DirectoryInfo(path);p!=null;p=p.Parent)
                if(p.Exists && (p.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("Link · "+p.FullName);
        }
        static string Child(string root,string relative){
            if(String.IsNullOrEmpty(relative)||relative.IndexOfAny(new[]{':','\\','\0'})>=0 ||
               relative.Split('/').Any(s=>s.Length==0 || s.EndsWith(" ") || s.EndsWith(".") || Regex.IsMatch(s,@"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)",RegexOptions.IgnoreCase)))
                throw new InvalidDataException(relative);
            string full=Path.GetFullPath(Path.Combine(root,relative));
            if(!full.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException(relative);
            return full;
        }
        static void Write(string path,byte[] bytes){
            string tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{
                File.WriteAllBytes(tmp,bytes);
                if(File.Exists(path))File.Replace(tmp,path,null);else File.Move(tmp,path);
            }finally{if(File.Exists(tmp))File.Delete(tmp);}
        }
        static void WriteText(string path,string text){Write(path,Utf.GetBytes(text));}
        static Stream Resource(string name){
            var stream=typeof(Install).Assembly.GetManifestResourceStream(name);
            if(stream==null)throw new InvalidDataException(name);
            return stream;
        }
        static Dictionary<string,string> List(string text){
            var names=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
            foreach(string line in text.Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries)){
                var match=Regex.Match(line.TrimEnd('\r'),@"\A([a-f0-9]{64})  (.+)\z");
                if(!match.Success)throw new InvalidDataException("SHA256SUMS.txt");
                names.Add(match.Groups[2].Value,match.Groups[1].Value);
            }
            foreach(string need in new[]{Launcher,"Planeptune.portable","svs-mod-manager.exe","EditorRuntime/python.exe"})
                if(!names.ContainsKey(need))throw new InvalidDataException(need);
            return names;
        }
        static void Verify(string folder,Action<int> progress){
            NoLink(folder);
            var expected=List(File.ReadAllText(Path.Combine(folder,"SHA256SUMS.txt"),Utf));
            int i=0;
            foreach(var pair in expected){
                string full=Child(folder,pair.Key);
                NoLink(Path.GetDirectoryName(full));
                if((File.GetAttributes(full)&FileAttributes.ReparsePoint)!=0 || Digest(full)!=pair.Value)throw new InvalidDataException(pair.Key);
                if(++i%20==0)progress(5+i*90/expected.Count);
            }
        }
        const string Pending=".installing";
        static void Regular(string path){
            if((File.GetAttributes(path)&(FileAttributes.ReparsePoint|FileAttributes.Directory))!=0)
                throw new InvalidDataException(path);
        }
        public static bool Interrupted(string root,string[] state=null){
            var id="v-"+Build.Digest.Substring(0,16);
            return !(state??State(root)).Contains(id) && File.Exists(Path.Combine(root,id,Pending));
        }
        // Never follow a link, remove an unknown file or trust file length alone on retry.
        static void Scan(string folder,HashSet<string> allowed,HashSet<string> dirs,List<string> files){
            NoLink(folder);
            foreach(string path in Directory.EnumerateFileSystemEntries(folder)){
                var flags=File.GetAttributes(path);
                if((flags&FileAttributes.ReparsePoint)!=0)throw new IOException("Link · "+path);
                if((flags&FileAttributes.Directory)!=0){
                    if(!dirs.Contains(path))throw new InvalidDataException(path);
                    Scan(path,allowed,dirs,files);
                }else{
                    if(!allowed.Contains(path))throw new InvalidDataException(path);
                    files.Add(path);
                }
            }
        }
        static bool PrefixMatches(ZipArchiveEntry entry,string file){
            using(var src=entry.Open())using(var input=File.OpenRead(file)){
                var a=new byte[65536];var b=new byte[a.Length];
                int n;
                while((n=input.Read(a,0,a.Length))>0){
                    for(int i=0;i<n;){
                        int read=src.Read(b,i,n-i);
                        if(read==0)return false;
                        i+=read;
                    }
                    for(int j=0;j<n;j++)if(a[j]!=b[j])return false;
                }
                return true;
            }
        }
        static void Extract(string stage,bool resume,Action<int> progress,Func<bool> cancel){
            using(var stream=Resource("Studio.zip")){
                if(Hash(stream)!=Build.Digest)throw new InvalidDataException("SHA-256 · Studio.zip");
                stream.Position=0;progress(6);
                using(var zip=new ZipArchive(stream,ZipArchiveMode.Read,false,Utf)){
                    var sums=zip.GetEntry(Prefix+"SHA256SUMS.txt");
                    if(sums==null || sums.Length>8*1024*1024)throw new InvalidDataException("SHA256SUMS.txt");
                    Dictionary<string,string> names;
                    using(var reader=new StreamReader(sums.Open(),Utf))names=List(reader.ReadToEnd());
                    if(names.Count+1!=zip.Entries.Count || !names.ContainsKey("svs-lua.exe") || names.ContainsKey(Pending))
                        throw new InvalidDataException("file count");
                    names.Add("SHA256SUMS.txt",Build.Files);
                    var paths=new Dictionary<string,ZipArchiveEntry>(StringComparer.Ordinal);
                    var dirs=new HashSet<string>(StringComparer.Ordinal);
                    var marker=Path.Combine(stage,Pending);
                    var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    foreach(var entry in zip.Entries){
                        if(!entry.FullName.StartsWith(Prefix,StringComparison.Ordinal))throw new InvalidDataException(entry.FullName);
                        string name=entry.FullName.Substring(Prefix.Length);
                        if(!names.ContainsKey(name) || !seen.Add(name))throw new InvalidDataException(name);
                        var path=Child(stage,name);
                        paths.Add(path,entry);
                        var dir=Path.GetDirectoryName(path);
                        while(!String.Equals(dir,stage,StringComparison.OrdinalIgnoreCase)){
                            if(dir==null)throw new InvalidDataException(path);
                            if(!dirs.Add(dir))break;
                            dir=Path.GetDirectoryName(dir);
                        }
                    }
                    var complete=new HashSet<string>(StringComparer.Ordinal);
                    string partial=null;
                    if(resume){
                        var files=new List<string>();
                        var allowed=new HashSet<string>(paths.Keys,StringComparer.Ordinal){marker};
                        Scan(stage,allowed,dirs,files);
                        if(!files.Contains(marker) || new FileInfo(marker).Length!=64 ||
                           !String.Equals(File.ReadAllText(marker,Utf),Build.Digest,StringComparison.OrdinalIgnoreCase))
                            throw new InvalidDataException(Pending);
                        foreach(var path in files){
                            if(cancel())throw new OperationCanceledException();
                            if(path==marker)continue;
                            var entry=paths[path];
                            long size=new FileInfo(path).Length;
                            if(size<entry.Length && partial==null && PrefixMatches(entry,path)){
                                partial=path;
                            }else{
                                if(size!=entry.Length || Digest(path)!=names[entry.FullName.Substring(Prefix.Length)])
                                    throw new InvalidDataException(path);
                                complete.Add(path);
                            }
                        }
                    }
                    long remaining=paths.Where(p=>!complete.Contains(p.Key)).Sum(p=>p.Value.Length);
                    if(new DriveInfo(Path.GetPathRoot(stage)).AvailableFreeSpace<remaining+64L*1024*1024)
                        throw new IOException("Недостаточно места на диске / Not enough disk space");
                    if(cancel())throw new OperationCanceledException();
                    var created=new List<string>();
                    if(!resume){
                        Directory.CreateDirectory(stage);
                        using(var dst=new FileStream(marker,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                            var bytes=Utf.GetBytes(Build.Digest.ToUpperInvariant());
                            dst.Write(bytes,0,bytes.Length);
                        }
                    }
                    try{
                        int i=complete.Count;
                        progress(6+i*88/paths.Count);
                        foreach(var item in paths){
                            if(cancel())throw new OperationCanceledException();
                            var path=item.Key;var entry=item.Value;
                            if(complete.Contains(path))continue;
                            var name=entry.FullName.Substring(Prefix.Length);
                            Directory.CreateDirectory(Path.GetDirectoryName(path));
                            NoLink(Path.GetDirectoryName(path));
                            if(path==partial){
                                // Only unlink the verified prefix. Never write through an existing link.
                                Regular(path);
                                if(!PrefixMatches(entry,path))throw new InvalidDataException(path);
                                File.Delete(path);
                            }
                            using(var source=entry.Open())using(var dst=new FileStream(path,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
                                created.Add(path);
                                source.CopyTo(dst);
                                dst.Position=0;
                                if(Hash(dst)!=names[name])throw new InvalidDataException(name);
                            }
                            if(++i%8==0)progress(6+i*88/paths.Count);
                        }
                        if(cancel())throw new OperationCanceledException();
                    }catch(OperationCanceledException){
                        // An explicit cancellation can clear only this run's new files.
                        if(!resume){
                            foreach(string path in created){
                                NoLink(Path.GetDirectoryName(path));Regular(path);
                                if(Digest(path)!=names[paths[path].FullName.Substring(Prefix.Length)])throw new InvalidDataException(path);
                                File.Delete(path);
                            }
                            foreach(string dir in dirs.OrderByDescending(x=>x.Length))
                                if(Directory.Exists(dir)){NoLink(dir);Directory.Delete(dir,false);}
                            Regular(marker);File.Delete(marker);Directory.Delete(stage,false);
                        }
                        throw;
                    }
                }
            }
        }
        public static string[] State(string root){
            var path=Path.Combine(root,Active);
            if(!File.Exists(path))return new[]{"",""};
            Regular(path);
            var fields=File.ReadAllText(path,Utf).Split(',');
            if(fields.Length!=2 || !Version.IsMatch(fields[0]) || fields[1]!="" && !Version.IsMatch(fields[1]))
                throw new InvalidDataException(Active);
            return fields;
        }
        static string Canonical(string path){
            if(String.IsNullOrWhiteSpace(path) || !Regex.IsMatch(path,@"^[A-Za-z]:[\\/]"))throw new ArgumentException("Выберите локальную папку / Select a local folder");
            return Path.GetFullPath(path).TrimEnd('\\');
        }
        public static string Run(string destination,string game,bool en,bool rollback,Action<int> progress,Func<bool> cancel){
            string fix;
            string reason=FixRequirement.Inspect(game,en,out fix);
            if(reason!=null)throw new InvalidOperationException(reason);
            game=Canonical(game);
            var root=Canonical(destination);
            if(root.Length<4 || root.Length>155 || (root+"\\").StartsWith(game+"\\",StringComparison.OrdinalIgnoreCase) ||
                (game+"\\").StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase))
                throw new ArgumentException(en?"Select a separate folder outside the game.":"Выберите отдельную папку вне игры.");
            NoLink(root);
            Directory.CreateDirectory(root);
            var active=Path.Combine(root,Active);
            var launcher=Path.Combine(root,Launcher);
            var pin=Path.Combine(root,"studio-signer.sha256");
            var user=Path.Combine(root,"UserData");
            NoLink(user);
            using(var guard=File.Open(Path.Combine(root,"studio-update.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)){
                var old=State(root);
                string id=rollback?old[1]:"v-"+Build.Digest.Substring(0,16);
                if(id=="")throw new InvalidOperationException(en?"No previous version.":"Нет предыдущей версии.");
                string target=Path.Combine(root,id);
                NoLink(target);
                string marker=Path.Combine(target,Pending);
                bool resume=!rollback && !old.Contains(id) && File.Exists(marker);
                var settings=Path.Combine(user,"manager-settings.json");
                if(old[0]==""){
                    foreach(string path in Directory.EnumerateFileSystemEntries(root)){
                        if(Path.GetFileName(path)=="studio-update.lock")continue;
                        if(resume && (path==target || path==pin))continue;
                        if(resume && path==launcher){
                            Regular(path);
                            if(Digest(path)==Build.Launcher)continue;
                        }
                        if(resume && path==user && Directory.Exists(user) &&
                           Directory.EnumerateFileSystemEntries(user).All(f=>f==settings))continue;
                        throw new IOException(en?"Choose an empty folder or an existing installation.":"Выберите пустую папку или папку установленной программы.");
                    }
                }
                if(File.Exists(pin)){
                    Regular(pin);
                    if(!String.Equals(File.ReadAllText(pin).Trim(),Build.Pin,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Signer SHA-256");
                }
                progress(1);
                if(rollback || old.Contains(id) || Directory.Exists(target) && !resume){
                    var manifest=Path.Combine(target,"SHA256SUMS.txt");
                    Regular(manifest);
                    if(!rollback && Digest(manifest)!=Build.Files)throw new InvalidDataException("SHA256SUMS.txt");
                    Verify(target,progress);
                }else{
                    // The launcher reads only active-version.txt. An interrupted directory
                    // remains private and can be verified without a second full copy.
                    Extract(target,resume,progress,cancel);
                }
                progress(96);
                if(cancel())throw new OperationCanceledException();
                Directory.CreateDirectory(user);
                bool exists=File.Exists(settings);
                if(exists)Regular(settings);
                var serializer=new JavaScriptSerializer();
                var doc=exists?serializer.Deserialize<Dictionary<string,object>>(File.ReadAllText(settings,Utf)):
                    new Dictionary<string,object>{{"format","1"},{"language",en?"en":"ru"}};
                if(doc==null || !doc.ContainsKey("format") || !Object.Equals(doc["format"],"1"))throw new InvalidDataException("manager-settings.json");
                object saved;
                bool change=!doc.TryGetValue("Game",out saved) || !(saved is string) ||
                    !String.Equals(((string)saved).TrimEnd('\\'),game,StringComparison.OrdinalIgnoreCase);
                if(change)doc["Game"]=game;
                using(var src=Resource("Launcher.exe"))using(var output=new MemoryStream()){
                    src.CopyTo(output);
                    if(!File.Exists(launcher) || Digest(launcher)!=Build.Launcher)Write(launcher,output.ToArray());
                }
                if(!File.Exists(pin))WriteText(pin,Build.Pin);
                if(change)WriteText(settings,serializer.Serialize(doc));
                WriteText(active,id+","+(id==old[0]?old[1]:old[0]));
                // The state switch has committed. A locked leftover marker must
                // not turn a successful update into a reported failure.
                if(!rollback && File.Exists(marker)){
                    try{File.Delete(marker);}
                    catch(IOException){}
                    catch(UnauthorizedAccessException){}
                }
                progress(100);
                return launcher;
            }
        }
    }
}
