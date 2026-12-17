use super::*;
fn request(source:&str)->Json{
    json!({"protocol":1,"mode":"run","source":source,"event":"field.enter","data":{"map":108001},"world":{"enemy":{"110":{"hp":288}}}})
}
fn play(source:&str)->Json{response(&request(source).to_string())}
#[test]
fn scoped_panels(){
    let panel="svs.ui.panel('steps','Шаги','Steps',0,4,'Далее','Next')";
    assert_eq!(play(panel)["commands"][0]["op"],"ui.panel");
    for bad in ["-1,4","5,4","0,0","1,1000000"]{
        assert_eq!(play(&panel.replace("0,4",bad))["ok"],false);
    }
    for bad in ["svs.ui.close('bad id')","svs.mod.disable('another.mod')"]{
        assert_eq!(play(bad)["ok"],false);
    }
    let mut r=request(panel);
    r["mode"]=json!("inspect");
    assert_eq!(response(&r.to_string())["ok"],false);
}
#[test]
fn inspect_only_current_frame_and_bound_cycles(){
    let lua=Lua::new();
    let rows=Rc::new(RefCell::new(Vec::new()));
    let captured=rows.clone();
    lua.set_hook(HookTriggers::new().every_line(), move |vm,hook|{
        if hook.current_line()==Some(5){*captured.borrow_mut()=inspect::locals(vm);}
        Ok(VmState::Continue)
    }).unwrap();
    let src="local x=42\nlocal y={answer=x}\ny.loop=y\nlocal z=false\nreturn x,y.answer,z";
    let actual=lua.load(src).eval::<(i32,i32,bool)>().unwrap();
    assert_eq!(actual,(42,42,false));
    let data=rows.borrow();
    assert_eq!(data.len(),3);
    assert_eq!(data[0],json!({"name":"x","value":"42"}));
    assert!(data[1]["value"].as_str().unwrap().contains("<table>"));
    assert_eq!(data[2],json!({"name":"z","value":"false"}));
}
#[test]
fn bind_checks_real_subscriptions_without_dispatch(){
    let mut r=request("svs.on('field.enter',function() error('must not run') end) -- svs.on('timer', fn)");
    r["mode"]=json!("bind");
    assert_eq!(response(&r.to_string()),json!({"ok":true,"events":["field.enter"]}));
    for bad in ["local x=","-- svs.on('timer',fn)","svs.on('timer',print); svs.on('timer',print)","error('bad setup')"]{
        r["source"]=json!(bad);
        assert_eq!(response(&r.to_string())["ok"],false);
    }
}
#[test]
fn inspect_cannot_write(){
    let mut r=request("print(svs.enemy.get(110).hp,svs.state.get('count'))");
    r["mode"]=json!("inspect"); r["state"]=json!({"count":7});
    let v=response(&r.to_string());
    assert_eq!(v["logs"][0],"288 7");assert_eq!(v["state"],r["state"]);assert_eq!(v["commands"],json!([]));
    for src in ["svs.state.set('count',8)","svs.state.set('count',nil)","local f=svs.ui.notify; f('x')","svs.message.send('b','test','x')"]{
        r["source"]=json!(src);
        let err=response(&r.to_string());
        assert_eq!(err["ok"],false);assert!(err["error"].as_str().unwrap().contains("read-only console"));
    }
}
#[test]
fn no_execution_on_check(){
    let mut r=request("error('must not run')");r["mode"]=json!("check");
    let v=response(&r.to_string());assert_eq!(v["checked"],true);assert_eq!(v["version"],"Lua 5.4");
    r["source"]=json!("-- test\nlocal = 1");let bad=response(&r.to_string());assert_eq!(bad["ok"],false);assert_eq!(bad["line"],2);
}
#[test]
fn field_and_state(){
    let mut r=request("svs.on('field.enter',function(e) svs.log(e.map,svs.enemy.get(110).hp);svs.ui.notify('Проверка');svs.state.set('n',(svs.state.get('n') or 0)+1) end)");
    for n in 1..4{
        let v=response(&r.to_string());assert_eq!(v["ok"],true,"{v}");assert_eq!(v["handled"],true);
        assert_eq!(v["logs"][0],"108001 288");assert_eq!(v["commands"][0]["args"][0],"Проверка");
        assert_eq!(v["state"]["n"],n);r["state"]=v["state"].clone();
    }
}
#[test]
fn no_ambient_authority(){
    for s in ["os.execute","io.open","package.path","load","loadfile","dofile","require","debug.sethook","getmetatable","setmetatable","_G","pcall","xpcall","coroutine.create","string.dump","('x').dump"]{
        let result=play(&format!("local f={s};assert(f==nil)"));
        assert!(result["ok"]==true || result["error"].as_str().unwrap().contains("nil value"),"{s} {result}");
    }
}
#[test]
fn timeline(){
    let start="svs.scene.begin('view');";
    let finish="svs.scene.wait(1);svs.scene.finish()";
    let r=play(&format!("{start}svs.camera.focus(1,2,3,1);{finish}"));
    assert_eq!(r["commands"][0]["op"],"scene.play","{r}");
    assert_eq!(r["commands"][0]["args"][1][1]["op"],"scene.wait");
    for (shot,ok) in [("1,2,3,1,2,3,1",false),("1,2,3,4,5,6,0",false),("1,2,3,4,5,6,0.5",true)]{
        assert_eq!(play(&format!("{start}svs.scene.shot({shot});{finish}"))["ok"],ok);
    }
    for bad in [start,"svs.scene.wait(0.5)","svs.scene.finish()","svs.scene.cancel('bad key')",
                "svs.scene.begin('k');svs.scene.begin('b')","svs.scene.begin('k');svs.scene.finish()",
                "svs.scene.begin('k');svs.scene.wait(60);svs.scene.wait(1);svs.scene.finish()",
                "svs.scene.begin('k');svs.inventory.give(1,1);svs.scene.wait(1);svs.scene.finish()"]{
        let out=play(bad);assert_eq!(out["ok"],false,"{bad}");assert!(out.get("commands").is_none())
    }
}
#[test]
fn dynamic_quest(){
    let create="svs.quest.create('q','Мост','Bridge',2,200502,1)";
    let mut r=request(&format!("assert({create});assert(not {create});assert(not svs.quest.claim('q'));assert(svs.quest.advance('q',0));assert(not svs.quest.advance('q',0))"));
    let one=response(&r.to_string());
    assert_eq!(one["quests"]["q"]["stage"],1,"{one}");
    r["quests"]=one["quests"].clone();
    r["source"]=json!("assert(svs.quest.advance('q',1));assert(svs.quest.claim('q'));assert(not svs.quest.claim('q'))");
    let two=response(&r.to_string());
    assert_eq!(two["commands"],json!([{"op":"quest.reward","args":[200502,1,"q"]}]));
    r["quests"]=two["quests"].clone();
    r["source"]=json!(format!("assert(not {create});assert(not svs.quest.claim('q'));assert(svs.quest.status('q').claimed)"));
    let resumed=response(&r.to_string());
    assert_eq!(resumed["commands"],json!([])); assert_eq!(resumed["quests"],r["quests"]);
    r["mode"]=json!("inspect");
    assert_eq!(response(&r.to_string())["ok"],false);
    r["source"]=json!("assert(svs.quest.status('q').stage==2)");
    assert_eq!(response(&r.to_string())["ok"],true);
}
#[test]
fn dynamic_quest_errors(){
    let start="svs.quest.create('q','A','A',1,5,1);svs.quest.advance('q',0);";
    for bad in ["svs.quest.claim('q');error('abort')","svs.quest.claim('q');svs.ui.notify('late')","svs.mod.disable();svs.quest.claim('q')",
        "svs.quest.create('q','A','A',1,5,2)","svs.quest.create('!','A','A',1,2,3)","svs.quest.advance('x',1)",
        "svs.quest.create('too','A','A',1,5,10000)","for i=1,65 do svs.quest.create('k'..i,'A','A',1,5,1) end"]{
        let out=play(&format!("{start}{bad}"));assert_eq!(out["ok"],false,"{bad}");assert!(out.get("commands").is_none());
    }
}
#[test]
fn field_route(){
    for kind in ["npc","enemy"]{
        let run=|speed:&str|play(&format!("svs.{kind}.route(1,{speed},0,1.5,-2,3,4,5);svs.{kind}.resume(1)"));
        for value in ["0.1","1","8"]{assert_eq!(run(value)["commands"].as_array().unwrap().len(),2)}
        for value in ["-1","0","8.01","0/0","1/0"]{assert_eq!(run(value)["ok"],false)}
    }
}
#[test]
fn bounds(){
    for s in ["while true do end","local t=string.rep('x',10*1024*1024)","for i=1,100 do print(i) end",
    "for i=1,33 do svs.ui.notify('x') end","svs.state.set('x',{})","svs.state.set('x',0/0)","svs.on('bogus',function() end)","svs.inventory.give(1,-1)","svs.form.set(1,'bogus')","svs.camera.focus(1,1,1,0)"]{
        let result=play(s);assert_eq!(result["ok"],false,"{s} {result}");assert!(result.get("commands").is_none())
    }
}
#[test]
fn failure_discards_changes(){
    let bad=play("svs.ui.notify('X');svs.state.set('n',4)\nerror('reject')");
    assert_eq!(bad["line"],2);assert!(bad.get("commands").is_none()&&bad.get("state").is_none());
    assert_eq!(play("assert(svs.state.get('n')==nil)")["ok"],true);
}
#[test]
fn no_binary_or_invalid_input(){
    for s in ["\u{1b}Lua","x\0","local a ="]{assert_eq!(play(s)["ok"],false)}
    assert_eq!(response("{}")["ok"],false);
    assert_eq!(play(&" ".repeat(MAX_SOURCE+1))["ok"],false);
}
#[test]
fn log_optional_event_fields(){
    let result=play("svs.on('field.enter',function(e) print(e.id,e.map,nil) end)");
    assert_eq!(result["logs"][0],"nil 108001 nil");
    assert_eq!(play("svs.on('field.enter',function() svs.ui.notify(nil) end)")["ok"],false);
}
