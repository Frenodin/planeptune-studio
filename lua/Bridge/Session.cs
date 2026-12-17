using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace Svs.LuaHost;

// All public entry points are called by the Unity thread. Only serialized data
// crosses the worker boundary. No Unity wrapper is touched by a continuation.
internal sealed partial class Session:IDisposable {
    internal sealed record Mod(string Id,int Order,string Source,HashSet<string> Events);
    private sealed record Work(Mod Mod,string Event,object Data,object World,int Generation,int Depth);
    private readonly Worker child;
    private readonly Action<string> log;
    private readonly Func<string,JsonElement,bool> apply;
    private readonly Queue<Work> queue=new();
    private readonly Dictionary<string,JsonElement> states=new();
    private readonly List<Mod> mods=new();
    private readonly CancellationTokenSource stop=new();
    private string? save;
    private Work? active;
    private Task<JsonElement>? pending;
    private int generation;
    internal uint Map{get;private set;}
    internal bool Dispatching=>pending!=null || queue.Count!=0 || writing!=null;
    internal bool Busy=>Dispatching || debugJob!=null || deferred.Count!=0;
    internal Func<string,object,object>? Capture;
    internal Func<string,string,JsonElement,bool>? Panel;
    internal Action<string?>? ClearPanels;
    internal Func<string,string,JsonElement,bool>? Route;
    internal Func<string,string,JsonElement,bool>? Scene;
    internal Action<string?,string>? ReleaseRoutes;
    internal Action<string?,string>? ReleaseScene;
    private void ReleaseControl(string? id,string reason){
        ReleaseRoutes?.Invoke(id,reason);
        ReleaseScene?.Invoke(id,reason);
    }
    private readonly HashSet<string> subscriptions=new(),domains=new();
    private bool dynamicApi;
    internal bool Inspecting{get;private set;}
    internal bool Uses(string domain)=>Inspecting || dynamicApi || domains.Contains(domain);
    internal bool Listening(string name)=>subscriptions.Contains(name);
    internal bool Any=>mods.Count>0;
    internal IEnumerable<string> Sources=>mods.Select(m=>m.Source);
    internal void Fault(string what,Exception e)=>log("lua.error|"+what+"|"+e.GetBaseException().Message);
    internal Session(string folder,Action<string> logger,Func<string,JsonElement,bool> consumer){
        runtimeFolder=folder;
        child=new Worker(folder);log=logger;apply=consumer;
        string root=Path.Combine(folder,"Mods");
        if(!Directory.Exists(root))return;
        foreach(var dir in Directory.EnumerateDirectories(root).OrderBy(n=>n,StringComparer.Ordinal).Take(128)){
            var id=Path.GetFileName(dir);
            try{
                if(id.Length>80 || id.Any(c=>!(c is >= 'a' and <= 'z' or >= '0' and <= '9' or '-' or '_' or '.')))throw new InvalidDataException("id");
                if((File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("link");
                using var doc=JsonDocument.Parse(Read(Path.Combine(dir,"script.json"),16384));
                var entry=doc.RootElement;
                if(entry.GetProperty("format").GetInt32()!=1 || entry.GetProperty("id").GetString()!=id)throw new InvalidDataException("metadata");
                if(!entry.GetProperty("enabled").GetBoolean())continue;
                var events=new HashSet<string>();
                foreach(var e in entry.GetProperty("events").EnumerateArray())events.Add(e.GetString()!);
                var lua=Read(Path.Combine(dir,"main.lua"),131072);
                mods.Add(new Mod(id,entry.GetProperty("order").GetInt32(),lua,events));
            }catch(Exception e){log("lua.invalid|"+id+"|"+e.Message);}
        }
        mods.Sort((a,b)=>a.Order!=b.Order?a.Order.CompareTo(b.Order):StringComparer.Ordinal.Compare(a.Id,b.Id));
        Reindex();
        log("lua.ready|"+mods.Count);
    }
    private void Reindex(){
        subscriptions.Clear();domains.Clear();dynamicApi=false;
        foreach(var mod in mods){
            foreach(var name in mod.Events)subscriptions.Add(name);
            foreach(System.Text.RegularExpressions.Match call in System.Text.RegularExpressions.Regex.Matches(mod.Source,@"\bsvs\b(?:\s*\.\s*(\w+))?")){
                if(!call.Groups[1].Success)dynamicApi=true;
                else domains.Add(call.Groups[1].Value);
            }
        }
    }
    internal bool InFlight(string id)=>active?.Mod.Id==id;
    internal object Reload(string id,string source,string[] handlers,int expectedGeneration){
        if(expectedGeneration!=generation || Map==0)throw new InvalidOperationException("Map changed");
        if(debugId==id || InFlight(id))throw new InvalidOperationException("Debugger busy");
        int index=mods.FindIndex(m=>m.Id==id);
        if(index<0)throw new InvalidOperationException("Unknown or disabled mod");
        var old=mods[index];
        var names=new HashSet<string>(handlers,StringComparer.Ordinal);
        if(names.Count==0 || names.Count!=handlers.Length)throw new InvalidDataException("Invalid handlers");
        bool changed=old.Source!=source || !old.Events.SetEquals(names);
        if(changed){
            var replacement=old with{Source=source,Events=names};
            mods[index]=replacement;
            Reindex();
            // The new handler must not see an outdated job or run twice.
            void Rebind(Queue<Work> q){
                for(int i=q.Count;i>0;i--){
                    var job=q.Dequeue();
                    if(job.Mod.Id!=id)q.Enqueue(job);
                    else if(names.Contains(job.Event))q.Enqueue(job with{Mod=replacement});
                }
            }
            Rebind(queue);Rebind(deferred);
            ClearPanels?.Invoke(id);
            ReleaseControl(id,"reload");
        }
        log("lua.reload|"+id+"|"+(changed?"updated":"unchanged")+"|"+string.Join(",",handlers));
        return new{ok=true,id,changed,events=handlers};
    }
    internal int Generation=>generation;
    private static string Read(string path,long max){
        var file=new FileInfo(path);
        if(!file.Exists || file.Length>max || (file.Attributes&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException(path);
        return File.ReadAllText(path,new UTF8Encoding(false,true));
    }
    internal void Slot(string? path){
        ReleaseControl(null,"slot");
        ClearPanels?.Invoke(null);
        ++generation;queue.Clear();Map=0;states.Clear();
        ReadBooks(path);
        log("lua.slot|"+(path==null?"memory":Path.GetFileName(path)));
        save=path==null?null:Path.Combine(Path.GetDirectoryName(path)!,"PlaneptuneLua",Path.GetFileName(path));
    }
    internal void Enter(uint id){
        ReleaseControl(null,"map");
        if(Map==0 && id==0)return;
        ClearPanels?.Invoke(null);
        uint old=Map;
        ++generation;
        if(old!=0)Emit("field.leave",new {map=old,next=id});
        Map=id;
        if(id!=0)Emit("field.enter",new {map=id,previous=old});
    }
    internal void Emit(string name,object data,string? target=null,int depth=0){
        if(depth>8){log("lua.limit|messages");return;}
        object? snapshot=null;
        foreach(var mod in mods){
            if(!mod.Events.Contains(name) || (target!=null && target!=mod.Id))continue;
            if(queue.Count>=256){log("lua.limit|queue");return;}
            try{snapshot??=Capture?.Invoke(name,data)??new {map=new {current=new {id=Map}}};}
            catch(Exception e){Fault("snapshot."+name,e);return;}
            queue.Enqueue(new Work(mod,name,data,snapshot,generation,depth));
        }
    }
    private static string FileFor(string folder,string id)=>Path.Combine(folder,id+".json");
    // Take all Unity reads on the main thread. The console never calls Accept.
    internal object Inspect(string id,string source,bool bind=false){
        if(!mods.Any(x=>x.Id==id))throw new InvalidOperationException("Unknown or disabled mod");
        if(Map==0 || Capture==null)throw new InvalidOperationException("No active map");
        object state=new {};
        if(states.TryGetValue(id,out var prior))state=prior;
        else if(save!=null && File.Exists(FileFor(save,id))){
            using var doc=JsonDocument.Parse(Read(FileFor(save,id),32768));
            state=doc.RootElement.Clone();
        }
        var data=new{map=Map};
        Inspecting=true;
        try{return new{protocol=1,mode=bind?"bind":"inspect",source,@event="timer",data,world=Capture("timer",data),state,quests=Book(id)};}
        finally{Inspecting=false;}
    }
    private async Task<JsonElement> Run(Work job,JsonElement? state,string? folder,JsonElement? quests,Worker? debugger=null,int[]? marks=null){
        if(!state.HasValue && folder!=null && File.Exists(FileFor(folder,job.Mod.Id))){
            using var old=JsonDocument.Parse(Read(FileFor(folder,job.Mod.Id),32768));
            state=old.RootElement.Clone();
        }
        var request=new {protocol=1,mode=debugger==null?"run":"debug",source=job.Mod.Source,@event=job.Event,data=job.Data,world=job.World,state=(object?)state??new{},quests,breakpoints=marks??Array.Empty<int>()};
        var reply=await (debugger??child).Ask(JsonSerializer.Serialize(request),stop.Token).ConfigureAwait(false);
        using var doc=JsonDocument.Parse(reply);
        return doc.RootElement.Clone();
    }
    private void Accept(Work job,JsonElement answer){
        string id=job.Mod.Id;
        if(!answer.GetProperty("ok").GetBoolean()){
            ReleaseControl(id,"error");
            log("lua.error|"+id+"|"+answer.GetProperty("error").GetString());return;
        }
        if(!answer.GetProperty("handled").GetBoolean())return;
        var book=answer.GetProperty("quests");
        bool hasBook=book.EnumerateObject().Any();
        if(hasBook && (badBook || (books.Count>=128 && !books.ContainsKey(id))))
            throw new InvalidDataException("quest storage unavailable");
        foreach(var text in answer.GetProperty("logs").EnumerateArray())log("lua.log|"+id+"|"+text.GetString());
        foreach(var command in answer.GetProperty("commands").EnumerateArray()){
            var op=command.GetProperty("op").GetString()!;
            var args=command.GetProperty("args");
            if(op=="quest.reward"){
                if(!hasBook || !apply(op,args))throw new InvalidOperationException("quest reward unavailable");
                log("lua.reward|"+id+"|"+args[2].GetString()+"|"+args[0].GetUInt32()+"|"+args[1].GetInt32());
            }else if(op=="message.send"){
                if(!mods.Any(x=>x.Id==args[0].GetString() && x.Events.Contains("message")))throw new InvalidOperationException("unknown recipient");
                Emit("message",new{sender=id,name=args[1].GetString(),value=args[2].GetString()},args[0].GetString(),job.Depth+1);
            }else if(op=="mod.disable"){
                mods.RemoveAll(m=>m.Id==id);
                Reindex();
                ClearPanels?.Invoke(id);
                ReleaseControl(id,"disable");
                log("lua.disabled|"+id);
                break;
            }else if(op is "scene.play" or "scene.cancel"){
                if(Scene?.Invoke(id,op,args)!=true)throw new InvalidOperationException("rejected "+op);
            }else if(op is "npc.route" or "enemy.route" or "npc.resume" or "enemy.resume"){
                if(Route?.Invoke(id,op,args)!=true)throw new InvalidOperationException("rejected "+op);
            }else if(op=="ui.panel" || op=="ui.close"){
                if(Panel?.Invoke(id,op,args)!=true)throw new InvalidOperationException("rejected "+op);
            }else if(!apply(op,args))throw new InvalidOperationException("rejected "+op);
            log("lua.action|"+id+"|"+op);
        }
        if(hasBook)books[id]=book.Clone();
        var state=answer.GetProperty("state");
        bool dirty=(states.TryGetValue(id,out var prior)?prior.GetRawText():"{}")!=state.GetRawText();
        states[id]=state;
        if(dirty && save!=null){
            var file=FileFor(save,id);
            writing=new SaveJob(id,file,file+"."+Guid.NewGuid().ToString("N")+".tmp",state.GetRawText(),Environment.TickCount64);
            FlushState();
        }
        log("lua.done|"+id+"|"+job.Event+"|"+answer.GetProperty("profile").GetRawText());
    }
    // Keep the original slot and retry only the atomic write, never replay game commands.
    private sealed record SaveJob(string Id,string FileName,string Temp,string Text,long Started);
    private SaveJob? writing;
    private long retryAt;
    private void FlushState(bool last=false){
        if(writing is not {} w)return;
        long now=Environment.TickCount64;
        if(!last && now<retryAt)return;
        try{
            Directory.CreateDirectory(Path.GetDirectoryName(w.FileName)!);
            File.WriteAllText(w.Temp,w.Text,new UTF8Encoding(false));
            File.Move(w.Temp,w.FileName,true);
            if(retryAt!=0)log("lua.saved|"+w.Id);
        }catch(Exception e) when(e is IOException or UnauthorizedAccessException){
            if(!last && now-w.Started<1200 && (e.HResult&65535) is 5 or 32 or 33){
                if(retryAt==0)log("lua.retry|"+w.Id+"|"+e.HResult);
                retryAt=now+50;return;
            }
            Fault("save."+w.Id,e);
            try{File.Delete(w.Temp);}catch(Exception cleanup){Fault("cleanup."+w.Id,cleanup);}
        }
        writing=null;retryAt=0;
    }
    internal void Tick(){
        if(writing!=null){FlushState();if(writing!=null)return;}
        DebugTick();
        if(writing!=null)return;
        if(pending!=null){
            if(!pending.IsCompleted)return;
            var job=active!;
            try{
                var result=pending.GetAwaiter().GetResult();
                if(generation==job.Generation)Accept(job,result);
                else log("lua.stale|"+job.Mod.Id);
            }catch(Exception e){if(generation==job.Generation)ReleaseControl(job.Mod.Id,"error");log("lua.error|"+job.Mod.Id+"|"+e.GetBaseException().Message);}
            finally{pending=null;active=null;}
        }
        while(writing==null && (queue.Count>0 || (debugJob==null && deferred.Count>0))){
            var job=debugJob==null && deferred.Count>0?deferred.Dequeue():queue.Dequeue();
            if(job.Generation!=generation || !mods.Contains(job.Mod))continue;
            if(Intercept(job))continue;
            active=job;
            JsonElement? prior=states.TryGetValue(job.Mod.Id,out var v)?v:null;
            var folder=save;
            var book=Book(job.Mod.Id);
            pending=Task.Run(()=>Run(job,prior,folder,book),stop.Token);
            break;
        }
    }
    public void Dispose(){ReleaseControl(null,"stop");ClearPanels?.Invoke(null);stop.Cancel();queue.Clear();EndDebug();child.Dispose();stop.Dispose();FlushState(true);}
}
