using System;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Text.Json;
using UnityEngine;
using UnityEngine.InputSystem;

namespace Svs.LuaHost;

public sealed partial class ScriptPump {
    static string? devFolder;
    static Action<string>? devLog;
    static bool keyDown;
    static DevConsole? console;
    internal static void ConfigureConsole(string folder,Action<string> logger){
        CloseConsole();
        var marker=Path.GetFullPath(Path.Combine(folder,"..","..","..",".svs-editor-client"));
        var file=new FileInfo(marker);
        if(!file.Exists || file.Length>64 || (file.Attributes&FileAttributes.ReparsePoint)!=0 ||
            File.ReadAllText(marker).Trim()!="11797782")return;
        devFolder=folder;devLog=logger;logger("lua.console|off");
    }
    internal static void CloseConsole(){
        S?.DisconnectDebug();
        console?.Dispose();console=null;devLog=null;devFolder=null;keyDown=false;
    }
    static void ConsoleTick(Session s){
        if(devFolder==null)return;
        var k=Keyboard.current;
        bool down=k!=null && k.f11Key.isPressed && (k.leftCtrlKey.isPressed || k.rightCtrlKey.isPressed);
        if(down && !keyDown && Application.isFocused){
            bool edit=k!.leftShiftKey.isPressed || k.rightShiftKey.isPressed;
            if(console==null)console=new DevConsole(devFolder){AllowReload=edit};
            else if(edit)console.AllowReload=!console.AllowReload;
            else {s.DisconnectDebug();console.Dispose();console=null;}
            devLog!("lua.console|"+(console==null?"off":console.AllowReload?"edit":"on"));
            notice=console==null?"Lua OFF":console.AllowReload?"Lua EDIT · Ctrl+F11":"Lua DEV · Ctrl+F11";until=Time.unscaledTime+3f;
        }
        keyDown=down;
        console?.Tick(s,devLog!);
    }
}

internal sealed class DevConsole:IDisposable {
    internal bool AllowReload;
    sealed record Query(string Id,string Op,JsonElement Request,TaskCompletionSource<object> Ready,
        string? Source=null,string[]? Handlers=null,int Generation=0);
    sealed record CheckSource(object Snapshot,int Generation);
    Query? pending;
    readonly CancellationTokenSource stop=new();
    readonly Task server;
    internal DevConsole(string folder){
        var token=stop.Token;
        server=Task.Run(()=>Listen(folder,token));
    }
    internal void Tick(Session session,Action<string> log){
        if(server.IsFaulted)throw server.Exception!.GetBaseException();
        var peek=Volatile.Read(ref pending);
        if(peek?.Op=="reload" && !peek.Ready.Task.IsCompleted && session.InFlight(peek.Id))return;
        var job=Interlocked.Exchange(ref pending,null);
        if(job==null || job.Ready.Task.IsCompleted)return;
        try{
            if(job.Op=="reload"){
                if(!AllowReload)throw new InvalidOperationException("Reload disabled");
                if(job.Handlers==null){
                    job.Ready.TrySetResult(new CheckSource(session.Inspect(job.Id,job.Source!,true),session.Generation));
                }else{
                    var result=session.Reload(job.Id,job.Source!,job.Handlers,job.Generation);
                    ScriptPump.IndexSources();
                    job.Ready.TrySetResult(result);
                }
                return;
            }
            if(job.Op!="inspect"){
                job.Ready.TrySetResult(session.DebugCommand(job.Id,job.Op,job.Request));
                return;
            }
            var snapshot=session.Inspect(job.Id,job.Request.GetProperty("source").GetString()!);
            if(job.Ready.TrySetResult(snapshot))log("lua.console|inspect|"+job.Id);
        }catch(Exception e){job.Ready.TrySetException(e);}
    }
    async Task Listen(string folder,CancellationToken cancel){
        using var worker=new Worker(folder);
        while(!cancel.IsCancellationRequested){
            using var pipe=new NamedPipeServerStream(StandWire.Name,PipeDirection.InOut,1,PipeTransmissionMode.Byte,
                PipeOptions.Asynchronous|PipeOptions.CurrentUserOnly);
            await pipe.WaitForConnectionAsync(cancel).ConfigureAwait(false);
            using var timeout=CancellationTokenSource.CreateLinkedTokenSource(cancel);
            timeout.CancelAfter(4000);
            try{
                var request=await StandWire.Read(pipe,StandWire.RequestMax,timeout.Token).ConfigureAwait(false);
                var response=await Respond(request,worker,timeout.Token).ConfigureAwait(false);
                await StandWire.Write(pipe,response,StandWire.ResponseMax,timeout.Token).ConfigureAwait(false);
            }catch(OperationCanceledException){}catch(IOException){}catch(InvalidDataException){}catch(ArgumentException){}
        }
    }
    async Task<string> Respond(string text,Worker worker,CancellationToken token){
        string id="";
        try{
            using var doc=JsonDocument.Parse(text);
            var request=doc.RootElement;
            var op=request.GetProperty("op").GetString()??"";
            if(request.GetProperty("protocol").GetInt32()!=1 || op is not ("inspect" or "attach" or "status" or "continue" or "step" or "detach" or "reload"))
                throw new InvalidDataException("Unknown command");
            id=request.GetProperty("id").GetString()??"";
            if(id.Length<1 || id.Length>80 || (op=="inspect" && request.GetProperty("source").GetString() is not {Length:>0 and <=4096}))throw new InvalidDataException("Invalid input");
            string? source=null;
            if(op=="reload"){
                var bytes=request.GetProperty("utf8").GetBytesFromBase64();
                if(bytes.Length<1 || bytes.Length>131072)throw new InvalidDataException("Lua source size");
                source=new System.Text.UTF8Encoding(false,true).GetString(bytes);
            }
            async Task<object> OnGame(string[]? handlers=null,int generation=0){
                var ready=new TaskCompletionSource<object>(TaskCreationOptions.RunContinuationsAsynchronously);
                using var reg=token.Register(()=>ready.TrySetCanceled());
                Interlocked.Exchange(ref pending,new Query(id,op,request.Clone(),ready,source,handlers,generation));
                return await ready.Task.ConfigureAwait(false);
            }
            var value=await OnGame().ConfigureAwait(false);
            if(op is not ("inspect" or "reload"))return JsonSerializer.Serialize(value);
            var snapshot=value is CheckSource check?check.Snapshot:value;
            var raw=await worker.Ask(JsonSerializer.Serialize(snapshot),token).ConfigureAwait(false);
            using var result=JsonDocument.Parse(raw);
            var answer=result.RootElement;
            if(!answer.GetProperty("ok").GetBoolean())throw new InvalidOperationException(answer.GetProperty("error").GetString());
            if(value is CheckSource candidate){
                var handlers=answer.GetProperty("events").EnumerateArray().Select(e=>e.GetString()!).ToArray();
                return JsonSerializer.Serialize(await OnGame(handlers,candidate.Generation).ConfigureAwait(false));
            }
            if(answer.GetProperty("commands").GetArrayLength()!=0)throw new InvalidOperationException("read-only console");
            var output=JsonSerializer.Serialize(new{ok=true,id,logs=answer.GetProperty("logs")});
            if(System.Text.Encoding.UTF8.GetByteCount(output)>StandWire.ResponseMax)throw new InvalidOperationException("Output limit");
            return output;
        }catch(Exception e) when (e is not OperationCanceledException){
            return JsonSerializer.Serialize(new{ok=false,id,error=e.GetBaseException().Message});
        }
    }
    public void Dispose(){
        stop.Cancel();
        Interlocked.Exchange(ref pending,null)?.Ready.TrySetCanceled();
        _=server.ContinueWith(t=>{_=t.Exception;stop.Dispose();},TaskScheduler.Default);
    }
}
