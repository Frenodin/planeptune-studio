using System;
using System.IO;
using System.Diagnostics;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Security.Cryptography;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Planeptune.Extensions;

namespace Svs.ModManager {
    internal sealed class EditorModule {
        internal readonly string FileName;
        internal Manifest Data;
        internal string Problem,Disabled;
        string binary,marker;
        static string T(string ru,string en){return EditorText.English?en:ru;}
        public override string ToString(){
            return (Problem!=null?"!  ":Disabled!=null?"⏸  ":"")+(Data!=null && Problem==null?
                T(Data.ru,Data.en):Path.GetFileName(FileName));
        }
        internal EditorModule(string file,string raw){
            FileName=file;
            try{
                Data=Api.Json().Deserialize<Manifest>(raw);
                Data.Validate(Api.Version,Api.Available,EditorText.English);
                var root=Path.GetDirectoryName(Path.GetFullPath(file));
                binary=Path.Combine(root,Data.entry);
                marker=Path.Combine(Path.GetDirectoryName(root),"ExtensionState","module-"+Data.id+".disabled");
                using(var verified=VerifyBinary()){}
                if(File.Exists(marker)){
                    Disabled=new FileInfo(marker).Length<=4096?File.ReadAllText(marker):"";
                    if(String.IsNullOrWhiteSpace(Disabled))Disabled=T("Отключено","Disabled");
                }
            }catch(Exception e){Problem=e.GetBaseException().Message;}
        }
        internal string Details {
            get {
                if(Data==null)return Problem;
                var text="API "+Data.api+"   ·   "+String.Join("  ·  ",Data.capabilities??new string[0]);
                if(Problem!=null)return text+"\n"+Problem;
                return text+"\n"+binary+"\nSHA-256  "+Data.sha256+(Disabled==null?"":"\n"+
                    T("Отключено · ","Disabled · ")+Disabled);
            }
        }
        FileStream VerifyBinary(){
            var info=new FileInfo(binary);
            if(!info.Exists || info.Length<1 || info.Length>32*1024*1024 ||
                (info.Attributes&FileAttributes.ReparsePoint)!=0 || (info.Directory.Attributes&FileAttributes.ReparsePoint)!=0)
                throw new InvalidDataException(T("Проверьте файл программы · ","Check executable · ")+Data.entry);
            var stream=File.Open(binary,FileMode.Open,FileAccess.Read,FileShare.Read);
            try{
                using(var hash=SHA256.Create()){
                    string actual=BitConverter.ToString(hash.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
                    if(actual!=Data.sha256)throw new InvalidDataException(T("Не совпадает SHA-256 · ","SHA-256 mismatch · ")+Data.entry);
                }
                return stream;
            }catch{stream.Dispose();throw;}
        }
        internal void Disable(string message){
            Disabled=message.Length>600?message.Substring(0,600):message;
            Directory.CreateDirectory(Path.GetDirectoryName(marker));
            string temp=marker+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{
                File.WriteAllText(temp,Disabled);
                if(File.Exists(marker))File.Replace(temp,marker,null);else File.Move(temp,marker);
            }finally{if(File.Exists(temp))File.Delete(temp);}
        }
        internal void Reset(){
            if(File.Exists(marker))File.Delete(marker);
            Disabled=null;
        }
        internal bool Accepts(Operation op,CatalogRecord row){
            return Problem==null && Disabled==null && row!=null && Data.actions.Contains(op) &&
                (op.categories==null || op.categories.Contains(row.kind));
        }
        static async Task<string> Line(StreamReader stream,int max){
            var text=new StringBuilder();
            var c=new char[1];
            while(await stream.ReadAsync(c,0,1).ConfigureAwait(false)>0){
                if(c[0]=='\n')break;
                if(text.Length>=max)throw new InvalidDataException("API · "+max);
                text.Append(c[0]);
            }
            return text.ToString().TrimEnd('\r');
        }
        static async Task<R> Limit<R>(Task<R> work,int milliseconds,CancellationToken cancel){
            using(var timer=CancellationTokenSource.CreateLinkedTokenSource(cancel)){
                if(await Task.WhenAny(work,Task.Delay(milliseconds,timer.Token)).ConfigureAwait(false)!=work){
                    cancel.ThrowIfCancellationRequested();
                    throw new TimeoutException(T("Расширение не отвечает.","Extension timed out."));
                }
                timer.Cancel();
                return await work.ConfigureAwait(false);
            }
        }
        internal Reply Launch(Operation op,CatalogRecord row,CancellationToken cancel){
            if(!Accepts(op,row))throw new InvalidOperationException("selection");
            var request=new Request{api=Api.Version,language=EditorText.English?"en":"ru",action=op.id,
                selection=new Selection{kind=row.kind,id=row.id,level=row.level,name=row.Name,modelKey=row.modelKey,stats=row.stats}};
            var payload=Api.Json().Serialize(request);
            using(var verified=VerifyBinary())
            using(var p=new Process()){
                p.StartInfo=new ProcessStartInfo(binary,"--studio-extension"){
                    WorkingDirectory=Path.GetDirectoryName(binary),UseShellExecute=false,CreateNoWindow=true,
                    RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
                    StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
                cancel.ThrowIfCancellationRequested();
                Disable(T("Работа модуля прервана.","Module interrupted."));
                try{
                    p.Start();
                    try{
                        var err=Line(p.StandardError,1024);
                        var input=Encoding.UTF8.GetBytes(payload+"\n");
                        Limit(Send(p.StandardInput,input),8000,cancel).GetAwaiter().GetResult();
                        var ready=Limit(Line(p.StandardOutput,100),10000,cancel).GetAwaiter().GetResult();
                        if(ready!=Api.Ready)throw new InvalidDataException(T("Нет подтверждения API 2.","Missing API 2 acknowledgement."));
                        var data=Limit(Line(p.StandardOutput,8192),op.kind=="panel"?1800000:10000,cancel).GetAwaiter().GetResult();
                        if(!p.WaitForExit(2500))throw new TimeoutException(T("Модуль не завершился.","Module did not exit."));
                        cancel.ThrowIfCancellationRequested();
                        if(p.ExitCode!=0){
                            if(!err.IsCompleted)err.Wait(300);
                            string detail=err.Status==TaskStatus.RanToCompletion?err.Result:"";
                            throw new InvalidDataException(T("Код выхода ","Exit code ")+p.ExitCode+" · "+detail);
                        }
                        var answer=Api.Json().Deserialize<Reply>(data);
                        if(answer==null)throw new InvalidDataException("API · JSON");
                        answer.Validate(Data);
                        Reset();
                        return answer;
                    }finally{
                        if(!p.HasExited){
                            try{p.Kill();p.WaitForExit(2000);}
                            catch(InvalidOperationException){if(!p.HasExited)throw;}
                        }
                    }
                }catch(OperationCanceledException){Reset();throw;}
                catch(Exception e){Disable(e.GetBaseException().Message);throw;}
            }
        }
        static async Task<bool> Send(StreamWriter writer,byte[] data){
            using(writer)await writer.BaseStream.WriteAsync(data,0,data.Length).ConfigureAwait(false);
            return true;
        }
    }
}
