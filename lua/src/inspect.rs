//! Read the paused frame only. Never expose the Lua debug library to mods.
use mlua::{Lua, ffi};
use serde_json::{Value, json};
use std::ffi::CStr;

// SAFETY: called under the locked VM on a valid stack index. Do not convert
// non-string keys with lua_tolstring, which would invalidate lua_next.
unsafe fn display(l:*mut ffi::lua_State, i:i32)->String{
    unsafe {
        match ffi::lua_type(l,i){
            ffi::LUA_TBOOLEAN=>(ffi::lua_toboolean(l,i)!=0).to_string(),
            ffi::LUA_TNUMBER if ffi::lua_isinteger(l,i)!=0=>ffi::lua_tointeger(l,i).to_string(),
            ffi::LUA_TNUMBER=>ffi::lua_tonumber(l,i).to_string(),
            ffi::LUA_TSTRING=>{
                let mut len=0;
                let ptr=ffi::lua_tolstring(l,i,&mut len);
                let bytes=std::slice::from_raw_parts(ptr.cast::<u8>(),len.min(256));
                let text=String::from_utf8_lossy(bytes);
                format!("{:?}{}",text,if len>256{"…"}else{""})
            }
            ffi::LUA_TNIL=>"nil".into(),
            ffi::LUA_TTABLE=>"<table>".into(),
            ffi::LUA_TFUNCTION=>"<function>".into(),
            _=>"<opaque>".into()
        }
    }
}

pub(super) fn locals(lua:&Lua)->Vec<Value>{
    let mut rows=Vec::new();
    // SAFETY: the line hook is synchronous. Reserve stack space for one local
    // and a raw key/value pair. Copy owned strings, pop all values before
    // returning, never call a metamethod, and never follow a nested reference.
    lua.exec_raw_lua(|raw| unsafe{
        let l=raw.state();
        let top=ffi::lua_gettop(l);
        let mut frame=std::mem::zeroed::<ffi::lua_Debug>();
        if ffi::lua_checkstack(l,4)==0 || ffi::lua_getstack(l,0,&mut frame)==0{return}
        let mut budget=24576usize;
        for slot in 1..=256{
            let key=ffi::lua_getlocal(l,&frame,slot);
            if key.is_null(){break}
            let raw_name=CStr::from_ptr(key).to_bytes();
            if !raw_name.starts_with(b"("){
                let name=String::from_utf8_lossy(&raw_name[..raw_name.len().min(128)]);
                let mut value=display(l,-1);
                if ffi::lua_type(l,-1)==ffi::LUA_TTABLE{
                    let mut fields=Vec::new();
                    ffi::lua_pushnil(l);
                    while ffi::lua_next(l,top+1)!=0{
                        if fields.len()==12{
                            fields.push("…".to_string());
                            break
                        }
                        fields.push(format!("{} = {}",display(l,-2),display(l,-1)));
                        ffi::lua_pop(l,1);
                    }
                    fields.sort();
                    value=format!("{{{}}}",fields.join(", "));
                }
                let size=value.len()+name.len();
                if size>budget || rows.len()>=64{
                    rows.push(json!({"name":"…","value":"…"}));
                    ffi::lua_settop(l,top);
                    break
                }
                budget-=size;
                rows.push(json!({"name":name,"value":value}));
            }
            ffi::lua_settop(l,top);
        }
        debug_assert_eq!(ffi::lua_gettop(l),top);
    });
    rows
}
