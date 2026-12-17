use super::*;

pub const FUNCTIONS:&[(&str,&str)]=&[("scene.begin","s"),("scene.wait","n"),("scene.finish",""),("scene.cancel","s"),("scene.shot","nnnnnnn")];

pub fn install(lua:&Lua,api:&Table,commands:Rc<RefCell<Vec<Json>>>,read_only:bool)->mlua::Result<()>{
    let section=lua.create_table()?;
    for &(name,sig) in FUNCTIONS{
        let list=commands.clone();
        section.set(name.split_once('.').unwrap().1,lua.create_function(move |_,values:Variadic<Value>|{
            if read_only{return fail("read-only console")}
            if list.borrow().len()>=32{return fail("command limit")}
            let args=values.into_iter().map(scalar).collect::<mlua::Result<Vec<_>>>()?;
            check_args(name,sig,&args)?;
            if sig=="s" && !valid_key(args[0].as_str().unwrap()){return fail("invalid scene key")}
            list.borrow_mut().push(json!({"op":name,"args":args}));
            Ok(())
        })?)?;
    }
    api.set("scene",section)
}

// Convert the flat command stream into one bounded timeline before sending anything to Unity.
pub fn compile(commands:&mut Vec<Json>)->mlua::Result<()>{
    let mut start=None;
    let mut duration=0.;
    let mut ended=false;
    for (i,c) in commands.iter().enumerate(){
        match c["op"].as_str().unwrap(){
            "scene.begin" if start.is_none() && !ended=>start=Some(i),
            "scene.wait" if start.is_some() && !ended=>{
                let delay=c["args"][0].as_f64().unwrap();
                duration+=delay;
                if delay<0.05 || duration>60.{return fail("scene waits must be >= 0.05 s and total <= 60 s")}
            }
            "scene.finish" if start.is_some() && !ended=>{
                if duration==0. || i!=commands.len()-1{return fail("scene needs a wait and must finish last")}
                ended=true
            }
            "scene.cancel" if start.is_none()=>(),
            "scene.shot" if start.is_some() && !ended=>{
                let a=&c["args"];
                let d=(0..3).map(|k|(a[k].as_f64().unwrap()-a[k+3].as_f64().unwrap()).powi(2)).sum::<f64>();
                if d<0.01 || !(0.05..=10.).contains(&a[6].as_f64().unwrap()){return fail("scene shot needs a distinct target and a 0.05..10 second transition")}
            }
            "animation.play"|"camera.focus"|"dialogue.say"|"ui.notify"|"sound.play"|"effect.play"=>(),
            op if start.is_some() || op.starts_with("scene.")=>return fail("invalid scene command or nesting"),
            _=>()
        }
    }
    if let Some(i)=start{
        if !ended{return fail("unfinished scene")}
        let mut steps=commands.split_off(i);
        steps.pop();
        let key=steps.remove(0)["args"][0].take();
        commands.push(json!({"op":"scene.play","args":[key,steps]}));
    }
    Ok(())
}
