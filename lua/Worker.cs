using System;
using System.IO;
using System.Diagnostics;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

// This class is compiled into both the WPF editor and the BepInEx adapter.
// Neither client loads a third-party DLL from a mod to interpret Lua.
namespace Svs.LuaHost {
    internal sealed class Worker : IDisposable {
        private readonly string executable;
        private readonly object gate=new object();
        private readonly SemaphoreSlim io=new SemaphoreSlim(1,1);
        private Process child;
        private bool disposed;
        public Worker(string directory){
            executable=Path.Combine(directory,"svs-lua.exe");
        }
        private Process Start(){
            lock(gate){
                if(disposed)throw new ObjectDisposedException("Lua");
                if(child!=null && !child.HasExited)return child;
                if(child!=null){child.Dispose();child=null;}
                if(!File.Exists(executable))throw new FileNotFoundException("Missing Lua runtime",executable);
                var info=new ProcessStartInfo(executable){
                    UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=Path.GetDirectoryName(executable),
                    RedirectStandardInput=true,RedirectStandardOutput=true,StandardOutputEncoding=new UTF8Encoding(false,true)
                };
                child=Process.Start(info);
                return child;
            }
        }
        private void Kill(Process p){
            lock(gate){
                if(child!=p || p==null)return;
                child=null;
                try{if(!p.HasExited)p.Kill();}catch(InvalidOperationException){}
                finally{p.Dispose();}
            }
        }
        private static async Task<string> Exchange(Process p,byte[] line){
            var input=p.StandardInput.BaseStream;
            await input.WriteAsync(line,0,line.Length).ConfigureAwait(false);
            await input.FlushAsync().ConfigureAwait(false);
            var result=await p.StandardOutput.ReadLineAsync().ConfigureAwait(false);
            if(String.IsNullOrEmpty(result) || result.Length>1024*1024)throw new InvalidDataException("Lua process closed or invalid response");
            return result;
        }
        public async Task<string> Ask(string json,CancellationToken cancel){
            var bytes=Encoding.UTF8.GetBytes(json+"\n");
            if(bytes.Length>1024*1024 || json.IndexOfAny(new[]{'\r','\n'})>=0)throw new InvalidDataException("Invalid Lua request");
            await io.WaitAsync(cancel).ConfigureAwait(false);
            try{
                var p=Start();
                try{
                    using(var timeout=CancellationTokenSource.CreateLinkedTokenSource(cancel)){
                        var deadline=Task.Delay(2000,timeout.Token);
                        var answer=Exchange(p,bytes);
                        if(await Task.WhenAny(answer,deadline).ConfigureAwait(false)!=answer){
                            Kill(p);
                            try{await answer.ConfigureAwait(false);}catch(Exception){}
                            cancel.ThrowIfCancellationRequested();
                            throw new TimeoutException("Lua timeout (2 s)");
                        }
                        timeout.Cancel();
                        return await answer.ConfigureAwait(false);
                    }
                }catch{Kill(p);throw;}
            }finally{io.Release();}
        }
        public void Dispose(){
            lock(gate){disposed=true;Kill(child);}
        }
    }
}
