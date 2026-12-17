using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;

namespace Svs.LuaHost;

internal sealed partial class Session {
    private readonly string runtimeFolder;
    private readonly Queue<Work> deferred=new();
    private Work? debugJob;
    private Worker? debugger;
    private Task<JsonElement>? debugReply;
    private string? debugId,debugEvent,debugToken,debugError;
    private int[]? marks;
    private int debugLine,debugSequence;
    private JsonElement? variables;
    private long debugDeadline;
    private bool finished,detaching;

    private static string Digest(string source){
        using var sha=SHA256.Create();
        return Convert.ToHexString(sha.ComputeHash(Encoding.UTF8.GetBytes(source.Replace("\r\n","\n").TrimStart('\ufeff'))));
    }
    internal object DebugCommand(string id,string cmd,JsonElement request){
        if(cmd=="attach"){
            if(debugId!=null)throw new InvalidOperationException("Debugger busy");
            var mod=mods.SingleOrDefault(m=>m.Id==id)??throw new InvalidOperationException("Unknown or disabled mod");
            string ev=request.GetProperty("event").GetString()??"";
            if(!mod.Events.Contains(ev))throw new InvalidOperationException("Event not subscribed");
            if(Digest(mod.Source)!=request.GetProperty("hash").GetString())throw new InvalidOperationException("Source mismatch");
            var points=request.GetProperty("marks").EnumerateArray().Select(p=>p.GetInt32()).Distinct().ToArray();
            int count=1+mod.Source.Count(c=>c=='\n');
            if(points.Length<1 || points.Length>128 || points.Any(i=>i<1 || i>count))throw new InvalidDataException("Invalid breakpoint");
            debugToken=Guid.NewGuid().ToString("N");debugId=id;debugEvent=ev;marks=points;
            log("lua.debug|attach|"+id+"|"+ev);
        }else{
            if(debugId!=id || debugToken==null || request.GetProperty("token").GetString()!=debugToken || detaching)
                throw new InvalidOperationException("Debugger disconnected");
            if(cmd=="detach"){
                DisconnectDebug();
                return new{ok=true,id,status="detached"};
            }
            if(cmd=="step" || cmd=="continue"){
                if(debugLine==0 || request.GetProperty("sequence").GetInt32()!=debugSequence)throw new InvalidOperationException("Not paused");
                Resume(cmd);
            }else if(cmd!="status")throw new InvalidDataException("Unknown command");
        }
        debugDeadline=Environment.TickCount64+8000;
        var status=finished?"finished":debugLine>0?"paused":debugJob==null?"waiting":"running";
        bool changed=debugLine!=0 && (!request.TryGetProperty("sequence",out var prior) || prior.GetInt32()!=debugSequence);
        var view=new{ok=true,id,token=debugToken,status,line=debugLine,sequence=debugSequence,@event=debugEvent,error=debugError,
            variables=changed?variables:null};
        if(finished)EndDebug();
        return view;
    }
    private bool Intercept(Work job){
        if(debugId!=job.Mod.Id)return false;
        if(debugJob!=null){
            // Bound retained world snapshots. The other mods still receive every timer.
            if(job.Event=="timer" && deferred.Any(w=>w.Event=="timer" && w.Generation==generation))return true;
            if(deferred.Count>=64){log("lua.limit|debug backlog");DisconnectDebug();return true;}
            deferred.Enqueue(job);
            return true;
        }
        if(finished || job.Event!=debugEvent)return false;
        debugJob=job;
        var worker=debugger=new Worker(runtimeFolder);
        var folder=save;var points=marks;
        JsonElement? prior=states.TryGetValue(job.Mod.Id,out var v)?v:null;
        var book=Book(job.Mod.Id);
        debugReply=Task.Run(()=>Run(job,prior,folder,book,worker,points),stop.Token);
        log("lua.debug|start|"+debugId+"|"+debugEvent);
        return true;
    }
    private async Task<JsonElement> SendDebug(Worker worker,string cmd){
        var text=await worker.Ask(cmd,stop.Token).ConfigureAwait(false);
        using var doc=JsonDocument.Parse(text);
        return doc.RootElement.Clone();
    }
    private void Resume(string cmd){
        var worker=debugger!;
        debugLine=0;variables=null;
        debugReply=Task.Run(()=>SendDebug(worker,cmd),stop.Token);
        log("lua.debug|"+cmd+"|"+debugId);
    }
    internal void DisconnectDebug(){
        if(debugId==null || detaching)return;
        log("lua.debug|disconnect|"+debugId);
        if(debugJob==null){EndDebug();return;}
        detaching=true;
        if(debugLine!=0)Resume("detach");
    }
    private void DebugTick(){
        if(debugId==null)return;
        if(Environment.TickCount64>=debugDeadline)DisconnectDebug();
        if(debugJob is not {} job)return;
        if(generation!=job.Generation){
            log("lua.stale|"+job.Mod.Id+"|debug");
            EndDebug();return;
        }
        if(debugReply?.IsCompleted!=true)return;
        try{
            var answer=debugReply.GetAwaiter().GetResult();
            debugReply=null;
            if(answer.TryGetProperty("paused",out _)){
                debugLine=answer.GetProperty("line").GetInt32();debugSequence++;
                variables=answer.TryGetProperty("variables",out var data)?data:null;
                log("lua.debug|pause|"+debugId+"|"+debugEvent+"|"+debugLine);
                if(detaching)Resume("detach");
                return;
            }
            if(!answer.GetProperty("ok").GetBoolean())debugError=answer.GetProperty("error").GetString();
            Accept(job,answer);
        }catch(Exception e){ReleaseControl(job.Mod.Id,"error");debugError=e.GetBaseException().Message;Fault("debug."+debugId,e);}
        log("lua.debug|finished|"+debugId);
        debugJob=null;finished=true;
        debugger?.Dispose();debugger=null;
        if(detaching)EndDebug();
    }
    private void EndDebug(){
        if(debugReply!=null)_=debugReply.ContinueWith(t=>{_=t.Exception;},TaskScheduler.Default);
        debugReply=null;debugger?.Dispose();debugger=null;debugJob=null;
        debugId=debugEvent=debugToken=debugError=null;marks=null;debugLine=debugSequence=0;
        finished=detaching=false;variables=null;
    }
}
