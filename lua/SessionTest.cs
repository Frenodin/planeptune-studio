using System;
using System.IO;
using System.Collections.Generic;
using System.Text.Json;
using System.Threading;

namespace Svs.LuaHost;

public static class SessionTest {
    public static string Check(string root){
        var logs=new List<string>();
        var applied=new List<string>();
        void Mod(string id,int order,string src,bool enabled=true){
            var dir=Directory.CreateDirectory(Path.Combine(root,"Mods",id)).FullName;
            File.WriteAllText(Path.Combine(dir,"script.json"),JsonSerializer.Serialize(new{format=1,id,order,enabled,events=new[]{"game.start","field.enter","message","timer"}}));
            File.WriteAllText(Path.Combine(dir,"main.lua"),src);
        }
        void Assert(bool ok,string name){if(!ok)throw new Exception(name+"\n"+string.Join("\n",logs));logs.Add("pass|"+name);}
        Mod("a",2,@"svs.on('game.start',function() print('Начало') end)
        svs.on('field.enter',function(e)
            assert(e.map==svs.map.get().id)
            local n=(svs.state.get('count') or 0)+1
            svs.state.set('count',n)
            svs.ui.notify('map '..e.map..' visit '..n)
            svs.message.send('b','test','Привет')
        end)
        svs.on('timer',function() svs.ui.notify('late') end)");
        Mod("b",1,@"svs.on('field.enter',function() svs.ui.notify('first') end)
        svs.on('message',function(e)
            assert(e.sender=='a' and e.name=='test' and not svs.state.get('count'))
            svs.ui.notify(e.value)
        end)");
        Mod("broken",0,"svs.on('field.enter',function() svs.ui.notify('bad') error('broken') end)");
        Mod("off",-1,"error('disabled')",false);
        Session Open()=>new Session(root,logs.Add,(op,args)=>{applied.Add(args[0].GetString()!);return op=="ui.notify";});
        void Drain(Session s){
            var limit=DateTime.UtcNow.AddSeconds(30);
            while(s.Busy && DateTime.UtcNow<limit){s.Tick();Thread.Sleep(1);}
            Assert(!s.Busy,"drained");
        }
        string slot=Path.Combine(root,"save1.dat");
        using(var s=Open()){
            Assert(!s.Busy && logs.Count==1 && logs[0]=="lua.ready|3","load is inert");
            s.Emit("game.start",new{}); Drain(s);
            Assert(logs.Contains("lua.log|a|Начало"),"startup");
            s.Slot(slot);s.Enter(108001);Drain(s);
            Assert(string.Join("/",applied)=="first/map 108001 visit 1/Привет","order + unicode + isolation");
            s.Capture=(name,data)=>new{map=new{current=new{id=s.Map}}};
            JsonElement ReadState(string id)=>JsonSerializer.SerializeToElement(s.Inspect(id,"print(1)")).GetProperty("state");
            Assert(ReadState("a").GetProperty("count").GetInt32()==1 && !ReadState("b").TryGetProperty("count",out _),"console state per mod");
            foreach(var id in new[]{"off","unknown"}){
                try{ReadState(id);throw new Exception("unexpected access");}catch(InvalidOperationException e){Assert(e.Message=="Unknown or disabled mod","console denied "+id);}
            }
            s.Capture=(name,data)=>throw new InvalidDataException("snapshot");
            try{s.Inspect("a","print(1)");throw new Exception("snapshot should fail");}catch(InvalidDataException){}
            Assert(!s.Inspecting,"restore domain filter");
            s.Capture=null;
            Assert(logs.Exists(x=>x.StartsWith("lua.error|broken|"))&&!logs.Exists(x=>x.Contains("|off|")),"failed command discarded and disabled mod skipped");
            s.Emit("timer",new{},"a");s.Tick();s.Slot(null);Drain(s);
            Assert(!applied.Contains("late")&&logs.Contains("lua.stale|a"),"discard late response");
        }
        using(var s=Open()){
            s.Slot(slot);s.Enter(108001);Drain(s);
            Assert(applied[^2]=="map 108001 visit 2","persisted across restart");
            s.Slot(slot+"2");s.Enter(108001);Drain(s);
            Assert(applied[^2]=="map 108001 visit 1","independent slot");
            string path=Path.Combine(root,"PlaneptuneLua","save1.dat2","a.json");
            int before=applied.Count;
            using(var held=File.Open(path,FileMode.Open,FileAccess.Read,FileShare.Read)){
                s.Enter(108002);
                var until=DateTime.UtcNow.AddSeconds(4);
                while(!logs.Exists(x=>x.StartsWith("lua.retry|a|")) && s.Busy && DateTime.UtcNow<until){s.Tick();Thread.Sleep(1);}
                Assert(s.Busy && logs.Exists(x=>x.StartsWith("lua.retry|a|")),"locked save deferred");
            }
            Drain(s);
            Assert(File.ReadAllText(path).Contains("\"count\":2") && logs.Contains("lua.saved|a") && applied.Count-before==3,"retry without duplicate commands");
        }
        using(var s=Open()){
            string source=File.ReadAllText(Path.Combine(root,"Mods","a","main.lua")).Replace("\r\n","\n");
            string hash=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(source)));
            var attach=JsonSerializer.SerializeToElement(new{hash,@event="field.enter",marks=new[]{4,5}});
            void Pause(){
                int start=logs.Count;
                var response=JsonSerializer.SerializeToElement(s.DebugCommand("a","attach",attach));
                try{s.DebugCommand("b","detach",response);throw new Exception("cross mod");}
                catch(InvalidOperationException){Assert(true,"cross-mod detach rejected");}
                s.Enter(108001);
                var until=DateTime.UtcNow.AddSeconds(5);
                while(!(logs.IndexOf("lua.debug|pause|a|field.enter|4",start)>=0) && DateTime.UtcNow<until){s.Tick();Thread.Sleep(1);}
                Assert((logs.IndexOf("lua.debug|pause|a|field.enter|4",start)>=0),"live breakpoint");
            }
            Pause();
            int before=applied.Count;
            Drain(s);
            Assert(applied.Count==before+2 && applied[^1]=="Привет" && logs.Contains("lua.debug|detach|a"),"lost connection resumed once");
            Pause();
            before=applied.Count;
            s.Slot(null);Drain(s);
            Assert(applied.Count==before && logs.Contains("lua.stale|a|debug"),"discard debug after slot switch");
        }
        using(var s=Open()){
            s.Enter(108001);Drain(s);
            int before=applied.Count;
            string src="svs.on('timer',function() svs.ui.notify('v2') end)";
            s.Emit("timer",new{},"a");
            s.Reload("a",src,new[]{"timer"},s.Generation);
            s.Reload("a",src,new[]{"timer"},s.Generation);
            Drain(s);
            Assert(applied.Count==before+1 && applied[^1]=="v2","queued event rebound once");
            s.Emit("timer",new{},"a");
            s.Reload("a","svs.on('skill.used',function() svs.ui.notify('skill') end)",new[]{"skill.used"},s.Generation);
            s.Emit("skill.used",new{});
            Drain(s);
            Assert(s.Listening("skill.used") && applied.Count==before+2 && applied[^1]=="skill","remove timer and bind new event");
            try{s.Reload("a",src,new[]{"timer"},s.Generation-1);throw new Exception("old map");}
            catch(InvalidOperationException){Assert(s.Listening("skill.used"),"map changed keeps working source");}
        }
        Mod("a",2,"svs.on('timer',function() svs.ui.panel('p','А','A',1,5,'Да','Yes') end)\nsvs.on('message',function() svs.mod.disable() end)");
        Mod("b",1,"svs.on('timer',function() svs.ui.panel('p','Б','B',0,1,'Да','Yes') end)");
        using(var s=Open()){
            var owners=new List<string>();
            s.Panel=(id,op,args)=>{owners.Add(id);return op=="ui.panel" && args[0].GetString()=="p";};
            s.ClearPanels=id=>{if(id==null)owners.Clear();else owners.RemoveAll(x=>x==id);};
            s.Emit("timer",new{});Drain(s);
            Assert(string.Join(",",owners)=="b,a","panel keys scoped per mod");
            s.Emit("message",new{},"a");s.Emit("timer",new{},"a");Drain(s);
            Assert(string.Join(",",owners)=="b" && logs.Contains("lua.disabled|a"),"unload drops pending UI and preserves other mod");
            s.Slot(null);
            Assert(owners.Count==0,"slot clears panels");
        }
        Mod("a",2,"svs.on('timer',function() svs.npc.route(1,2,0,1,2,3,4,5) end)\nsvs.on('message',function() error('stop route') end)");
        Mod("b",1,"svs.on('timer',function() svs.enemy.route(110,1,0,1,2,3,4,5) end)\nsvs.on('message',function() svs.mod.disable() end)");
        using(var s=Open()){
            var owners=new HashSet<string>();
            var releases=new List<string>();
            s.Route=(id,op,args)=>op.EndsWith(".route") && owners.Add(id);
            s.ReleaseRoutes=(id,reason)=>{
                releases.Add((id??"*")+" "+reason);
                if(id==null)owners.Clear();else owners.Remove(id);
            };
            s.Enter(101001);Drain(s);
            s.Emit("timer",new{});Drain(s);
            Assert(owners.SetEquals(new[]{"a","b"}),"separate patrol owners");
            s.Emit("message",new{},"a");Drain(s);
            Assert(owners.SetEquals(new[]{"b"}) && releases.Contains("a error"),"failure releases only its own patrol");
            s.Emit("message",new{},"b");Drain(s);
            Assert(owners.Count==0 && releases.Contains("b disable"),"disable releases patrol");
            s.Emit("timer",new{},"a");Drain(s);
            s.Reload("a","svs.on('timer',function() svs.npc.route(1,1,0,1,2,3,4,5) end)",new[]{"timer"},s.Generation);
            Assert(owners.Count==0 && releases.Contains("a reload"),"reload releases patrol");
            s.Emit("timer",new{},"a");Drain(s);s.Enter(107001);Drain(s);
            Assert(owners.Count==0 && releases.Contains("* map"),"field releases patrol");
            s.Emit("timer",new{},"a");Drain(s);s.Slot(null);
            Assert(owners.Count==0 && releases.Contains("* slot"),"slot releases patrol");
        }
        const string watch="svs.on('field.enter',function() svs.quest.create('q','Пост','Watch',1,200502,1) end)\n"+
            "svs.on('timer',function() svs.quest.advance('q',0) end)\n"+
            "svs.on('message',function() svs.quest.claim('q') end)";
        Mod("a",2,watch);Mod("b",1,watch);
        Mod("broken",0,"",false);
        bool full=true;
        int rewards=0;
        Session QuestHost()=>new Session(root,logs.Add,(op,args)=>{
            if(op!="quest.reward" || args[0].GetInt32()!=200502 || full)return false;
            rewards++;return true;
        });
        var oldSlot=Path.Combine(root,"old.sav");
        var newSlot=Path.Combine(root,"new.sav");
        File.WriteAllText(oldSlot,"before");
        File.WriteAllText(newSlot,"after");
        using(var s=QuestHost()){
            s.Slot(oldSlot);s.Enter(101001);s.Emit("timer",new{},"a");Drain(s);
            var one=s.CopyBooks()!;
            Assert(one["a"].GetProperty("q").GetProperty("stage").GetInt32()==1 &&
                one["b"].GetProperty("q").GetProperty("stage").GetInt32()==0,"quest keys scoped per mod");
            s.Emit("message",new{},"a");Drain(s);
            Assert(rewards==0 && !s.CopyBooks()!["a"].GetProperty("q").GetProperty("claimed").GetBoolean(),"rejected reward can be retried");
            full=false;
            s.Emit("message",new{},"a");s.Emit("message",new{},"a");Drain(s);
            Assert(rewards==1,"queued duplicate reward blocked");
            s.SaveBooks(oldSlot,one);s.SaveBooks(newSlot,s.CopyBooks());
        }
        using(var s=QuestHost()){
            s.Slot(newSlot);s.Enter(101001);s.Emit("message",new{},"a");Drain(s);
            Assert(rewards==1 && s.CopyBooks()!["a"].GetProperty("q").GetProperty("claimed").GetBoolean(),"reload claimed quest");
            s.Slot(oldSlot);s.Enter(101001);Drain(s);
            Assert(!s.CopyBooks()!["a"].GetProperty("q").GetProperty("claimed").GetBoolean(),"old save keeps original progress");
            File.AppendAllText(oldSlot,"mismatch");
            s.Slot(oldSlot);s.Enter(101001);s.Emit("timer",new{},"a");s.Emit("message",new{},"a");Drain(s);
            Assert(s.CopyBooks()==null && rewards==1,"mismatched save blocks claim");
        }
        Mod("a",2,"svs.on('timer',function() svs.scene.begin('view');svs.ui.notify('start');svs.scene.wait(1);svs.scene.finish() end)\nsvs.on('message',function() error('interrupt') end)");
        Mod("b",1,"svs.on('timer',function() svs.scene.cancel('view') end)");
        using(var s=Open()){
            string? owner=null;
            s.Scene=(id,op,args)=>{
                if(op=="scene.play" && owner==null && args[1].GetArrayLength()==2){owner=id;return true;}
                if(op=="scene.cancel" && owner==id){owner=null;return true;}
                return false;
            };
            s.ReleaseScene=(id,reason)=>{if(id==null || owner==id)owner=null;};
            s.Enter(101001);s.Emit("timer",new{},"a");s.Emit("timer",new{},"b");Drain(s);
            Assert(owner=="a","other mod cannot cancel scene");
            s.Emit("message",new{},"a");Drain(s);Assert(owner==null,"error returns control");
            s.Emit("timer",new{},"a");Drain(s);s.Enter(107001);Drain(s);
            Assert(owner==null,"map change ends scene");
            s.Emit("timer",new{},"a");Drain(s);s.Slot(null);
            Assert(owner==null,"loading ends scene");
        }
        return string.Join("\n",logs);
    }
}
