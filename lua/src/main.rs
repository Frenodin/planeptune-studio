//! Planeptune Studio. A process speaks one UTF-8 JSON object per line.
//! The host owns persistence and Unity. Inspection cannot issue commands.
use mlua::{ChunkMode,DebugEvent,Error,Function,HookTriggers,Lua,LuaOptions,LuaSerdeExt,StdLib,Value,VmState,Table,Variadic};
use serde::Deserialize;
use serde_json::{json,Value as Json,Map};
use std::cell::{Cell,RefCell};
use std::rc::Rc;
use std::io::{self,BufRead,Read,Write};
use std::time::{Duration,Instant};
mod inspect;
mod quests;
mod scenes;

const MAX_REQUEST:usize=1024*1024;
const MAX_SOURCE:usize=128*1024;
const MAX_STATE:usize=32768;
const EVENTS:&[&str]=&["game.start","field.enter","field.leave","hero.changed","npc.interact","enemy.spawn","object.interact","inventory.changed","skill.used","form.changed","quest.changed","dialogue.line","trigger.enter","trigger.leave","battle.start","battle.hit","battle.end","message","timer","ui.click","scene.end"];
// Each action has a fixed signature. No reflection or dynamic function names are passed to Unity.
const ACTIONS:&[(&str,&str)]=&[
    ("hero.stat","isk"),("hero.heal","ii"),("npc.move","innn"),("enemy.move","innn"),
    ("npc.route","innnnnnn"),("enemy.route","innnnnnn"),("npc.resume","i"),("enemy.resume","i"),
    ("object.move","innn"),("inventory.give","ii"),("skill.learn","iii"),("form.set","is"),
    ("quest.start","i"),("dialogue.say","ss"),("trigger.enable","ib"),("battle.damage","ii"),("battle.hp","ii"),
    ("ui.notify","s"),("ui.panel","ssskiss"),("ui.close","s"),("mod.disable",""),("camera.focus","nnnn"),("animation.play","is"),("sound.play","s"),
    ("effect.play","snnn"),("message.send","sss")
];
const DOMAINS:&[&str]=&["hero","npc","enemy","object","map","inventory","skill","form","quest","dialogue","trigger","battle","ui","camera","animation","sound","effect","message","mod"];
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request{
    protocol:u8,mode:String,source:String,
    #[serde(default)]quests:Option<quests::Book>,
    #[serde(default)]event:String,#[serde(default)]data:Json,#[serde(default)]world:Json,
    #[serde(default)]state:Map<String,Json>,#[serde(default)]breakpoints:Vec<usize>
}

fn fail<T>(s:&str)->mlua::Result<T>{Err(Error::runtime(s))}
fn valid_key(k:&str)->bool{!k.is_empty() && k.len()<=96 && k.bytes().all(|b|b.is_ascii_alphanumeric()||b"._-".contains(&b))}
fn scalar(v:Value)->mlua::Result<Json>{
    Ok(match v{
        Value::Boolean(v)=>json!(v),
        Value::Integer(v) if v.unsigned_abs()<=9_007_199_254_740_991=>json!(v),
        Value::Number(v) if v.is_finite()=>json!(v),
        Value::String(s) if s.as_bytes().len()<=2048=>json!(s.to_str()?.as_ref()),
        _=>return fail("expected a finite number, boolean or UTF-8 string up to 2048 bytes")
    })
}
fn validate_state(state:&Map<String,Json>)->mlua::Result<()>{
    if state.len()>256 || state.iter().any(|(k,v)|!valid_key(k)|| !(v.is_boolean()||v.is_number()||v.as_str().is_some_and(|s|s.len()<=2048))) ||
       serde_json::to_vec(state).map_err(Error::external)?.len()>MAX_STATE{return fail("invalid state or state limit exceeded")}
    Ok(())
}
fn check_args(name:&str,signature:&str,args:&[Json])->mlua::Result<()>{
    let valid=signature.len()==args.len() && signature.bytes().zip(args).all(|(t,v)|match t{
        b'i'=>v.as_i64().is_some_and(|i|i>0&&i<=i32::MAX as i64),
        b'k'=>v.as_i64().is_some_and(|i|(-999999..=999999).contains(&i)),
        b'n'=>v.as_f64().is_some_and(|x|x.abs()<=100000.),
        b's'=>v.as_str().is_some_and(|s|!s.trim().is_empty()&&!s.contains('\0')),
        b'b'=>v.is_boolean(),
        _=>false});
    if !valid{return fail(&format!("invalid arguments for svs.{name}"))}
    match name {
        "npc.route"|"enemy.route" if !(0.1..=8.0).contains(&args[1].as_f64().unwrap())=>fail("route speed must be between 0.1 and 8"),
        "ui.panel"|"ui.close" if !valid_key(args[0].as_str().unwrap())=>fail("invalid panel key"),
        "ui.panel" if args[3].as_i64().unwrap()<0 || args[3].as_i64().unwrap()>args[4].as_i64().unwrap()
            || args[4].as_i64().unwrap()>999999=>fail("expected 0 <= value <= maximum <= 999999"),
        "ui.panel" if [1,2,5,6].iter().any(|&i: &usize|{
            let s=args[i].as_str().unwrap();
            s.chars().count()>64 || s.chars().any(|c|c.is_control())
        })=>fail("invalid panel label"),
        "form.set" if !matches!(args[1].as_str(),Some("normal"|"hdd"|"next"))=>fail("expected normal, hdd or next"),
        "hero.stat" if !matches!(args[1].as_str(),Some("hp"|"str"|"vit"|"int"|"men"|"agi"|"luc"|"tec"))=>fail("unknown stat"),
        "inventory.give" if args[1].as_i64().unwrap()>9999=>fail("inventory count"),
        "skill.learn" if args[2].as_i64().unwrap()>99=>fail("level outside 1..99"),
        "camera.focus" if !(0.05..=60.).contains(&args[3].as_f64().unwrap())=>fail("duration outside 0.05..60"),
        "message.send" if !valid_key(args[0].as_str().unwrap())||!valid_key(args[1].as_str().unwrap())=>fail("invalid message address"),
        _=>Ok(())
    }
}

fn send(out:&Json)->io::Result<()>{
    let mut w=io::stdout().lock();serde_json::to_writer(&mut w,out)?;w.write_all(b"\n")?;w.flush()
}
fn line(limit:usize)->io::Result<String>{
    let mut s=String::new();
    io::stdin().lock().take((limit+1) as u64).read_line(&mut s)?;
    if s.len()>limit{return Err(io::Error::other("input exceeds limit"))}
    Ok(s)
}
fn run(req:Request)->mlua::Result<Json>{
    let started=Instant::now();
    if req.protocol==1 && req.mode=="api"{return Ok(json!({"ok":true,"events":EVENTS,"actions":ACTIONS,"domains":DOMAINS,"functions":([quests::FUNCTIONS,scenes::FUNCTIONS].concat())}))}
    if req.protocol!=1 || !matches!(req.mode.as_str(),"check"|"run"|"debug"|"inspect"|"bind"){return fail("unsupported protocol or mode")}
    let read_only=req.mode=="inspect";
    if req.source.len()>MAX_SOURCE || req.source.contains('\0'){return fail("invalid Lua source or source exceeds 128 KiB")}
    let lua=Lua::new_with(StdLib::MATH|StdLib::STRING|StdLib::TABLE|StdLib::UTF8,LuaOptions::default())?;
    lua.set_memory_limit(8*1024*1024)?;
    let globals=lua.globals();
    let env=lua.create_table()?;
    for name in ["assert","error","ipairs","next","pairs","select","tonumber","tostring","type","math","table","string","utf8","_VERSION"]{
        env.set(name,globals.get::<Value>(name)?)?;
    }
    globals.get::<Table>("string")?.raw_remove("dump")?;
    let chunk=lua.load(req.source.strip_prefix('\u{feff}').unwrap_or(&req.source)).set_mode(ChunkMode::Text)
        .set_name("@main.lua").set_environment(env.clone()).into_function()?;
    if req.mode=="check"{return Ok(json!({"ok":true,"checked":true,"version":globals.get::<String>("_VERSION")?}))}
    if !EVENTS.contains(&req.event.as_str()){return fail("unknown event")}
    validate_state(&req.state)?;
    let instruction_blocks=Rc::new(Cell::new(0u32));
    let blocks=instruction_blocks.clone();
    let flow=Rc::new(Cell::new(Duration::ZERO));
    let paused=flow.clone();
    let debug=req.mode=="debug";
    let saved=debug.then(||req.state.clone());
    let state=Rc::new(RefCell::new(req.state));
    let current=state.clone();
    let step=Cell::new(false);
    let detached=Cell::new(false);
    let mut triggers=HookTriggers::new().every_nth_instruction(1000);
    if debug{triggers=triggers.every_line();}
    lua.set_hook(triggers,move |vm,hook|{
        if hook.event()==DebugEvent::Count{
            blocks.set(blocks.get()+1);
            if blocks.get()>=1000 || started.elapsed().saturating_sub(paused.get())>Duration::from_millis(150){
                return fail("script instruction or time limit");
            }
        }else if debug && !detached.get() && hook.event()==DebugEvent::Line{
            let at=hook.current_line().unwrap_or_default();
            if step.get() || req.breakpoints.contains(&at){
                let waiting=Instant::now();
                let vars=json!({"locals":inspect::locals(vm),"saved":saved,"current":*current.borrow()});
                send(&json!({"paused":true,"line":at,"variables":vars})).map_err(Error::external)?;
                let action=line(64).map_err(Error::external)?;
                match action.trim(){
                    "step"=>step.set(true),"continue"=>step.set(false),"detach"=>detached.set(true),
                    _=>return fail("stopped by debugger")
                }
                paused.set(paused.get()+waiting.elapsed());
            }
        }
        Ok(VmState::Continue)
    })?;
    let api=lua.create_table()?;
    let handlers=lua.create_table()?;
    let attached=handlers.clone();
    api.set("on",lua.create_function(move |_,(event,f):(String,Function)|{
        if !EVENTS.contains(&event.as_str()){return fail(&format!("unknown event {event}"))}
        if attached.contains_key(event.as_str())?{return fail("duplicate event handler")}
        attached.set(event,f)
    })?)?;
    let logs=Rc::new(RefCell::new(Vec::<String>::new()));
    let output=logs.clone();
    let log=lua.create_function(move |_,values:Variadic<Value>|{
        if output.borrow().len()>=64 || values.len()>16{return fail("log limit")}
        let mut parts=Vec::new();
        for v in values{
            if v.is_nil(){parts.push("nil".to_owned());continue}
            let val=scalar(v)?;parts.push(val.as_str().map(str::to_owned).unwrap_or_else(||val.to_string()));}
        let entry=parts.join(" ");
        if entry.len()>2048{return fail("log line limit")}
        output.borrow_mut().push(entry);Ok(())
    })?;
    env.set("print",log.clone())?;api.set("log",log)?;
    let read=state.clone();
    let write=state.clone();
    let vars=lua.create_table()?;
    vars.set("get",lua.create_function(move |lua,key:String|match read.borrow().get(&key){
        Some(v)=>lua.to_value(v),None=>Ok(Value::Nil)
    })?)?;
    vars.set("set",lua.create_function(move |_,(key,v):(String,Value)|{
        if read_only{return fail("read-only console")}
        if !valid_key(&key){return fail("invalid state key")}
        let mut map=write.borrow_mut();
        if v.is_nil(){map.remove(&key);}else{map.insert(key,scalar(v)?);}
        validate_state(&map)
    })?)?;
    api.set("state",vars)?;
    let commands=Rc::new(RefCell::new(Vec::<Json>::new()));
    let world=Rc::new(req.world);
    for domain in DOMAINS{
        let section=lua.create_table()?;
        let snap=world.clone();
        let kind=*domain;
        section.set("get",lua.create_function(move |lua,id:Option<u32>|{
            let key=id.map(|n|n.to_string()).unwrap_or_else(||"current".into());
            match snap.get(kind).and_then(|v|v.get(&key)){Some(v)=>lua.to_value(v),None=>Ok(Value::Nil)}
        })?)?;
        for &(name,signature) in ACTIONS{
            let (prefix,method)=name.split_once('.').unwrap();
            if prefix!=kind{continue}
            let list=commands.clone();
            section.set(method,lua.create_function(move |_,values:Variadic<Value>|{
                if read_only{return fail("read-only console")}
                if list.borrow().len()>=32{return fail("command limit")}
                if values.len()!=signature.len(){return fail(&format!("wrong argument count for svs.{name}"))}
                let args=values.into_iter().map(scalar).collect::<mlua::Result<Vec<_>>>()?;
                check_args(name,signature,&args)?;
                list.borrow_mut().push(json!({"op":name,"args":args}));Ok(())
            })?)?;
        }
        api.set(kind,section)?;
    }
    let book=Rc::new(RefCell::new(req.quests.unwrap_or_default()));
    quests::validate(&book.borrow())?;
    quests::install(&lua,&api.get::<Table>("quest")?,book.clone(),commands.clone(),read_only)?;
    scenes::install(&lua,&api,commands.clone(),read_only)?;
    env.set("svs",api)?;
    chunk.call::<()>(())?;
    if req.mode=="bind"{
        let mut events=Vec::new();
        for &name in EVENTS{
            if handlers.contains_key(name)?{events.push(name)}
        }
        if events.is_empty(){return fail("no handlers")}
        return Ok(json!({"ok":true,"events":events}))
    }
    let handler=handlers.get::<Option<Function>>(req.event.as_str())?;
    if let Some(ref f)=handler{f.call::<()>(lua.to_value(&req.data)?)?;}
    quests::check_order(&commands.borrow())?;
    scenes::compile(&mut commands.borrow_mut())?;
    let elapsed=started.elapsed().saturating_sub(flow.get());
    if elapsed>Duration::from_millis(200){return fail("time limit")}
    Ok(json!({"ok":true,"handled":handler.is_some(),"commands":*commands.borrow(),"logs":*logs.borrow(),
        "state":*state.borrow(),"quests":*book.borrow(),"profile":{"micros":elapsed.as_micros(),"memory":lua.used_memory(),
        "instructionBlocks":instruction_blocks.get()}}))
}
fn response(input:&str)->Json{
    match serde_json::from_str::<Request>(input).map_err(Error::external).and_then(run){
        Ok(v)=>v,Err(e)=>{
            let s=e.to_string();
            let at=s.split("main.lua:").skip(1).find_map(|v|v.split(':').next()?.parse::<u32>().ok()).unwrap_or(0);
            json!({"ok":false,"line":at,"error":s.chars().take(2048).collect::<String>()})
        }
    }
}
fn main(){
    loop{
        let msg=match line(MAX_REQUEST){
            Ok(m) if m.is_empty()=>break,Ok(m)=>m,
            Err(e)=>{let _=send(&json!({"ok":false,"line":0,"error":e.to_string()}));break;}
        };
        if send(&response(&msg)).is_err(){break}
    }
}
#[cfg(test)] mod tests;
