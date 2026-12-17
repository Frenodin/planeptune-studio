//! Mod-scoped objectives. A successful response is committed by the host after game actions.
use super::*;
use std::collections::BTreeMap;
use serde::Serialize;

pub const FUNCTIONS: &[(&str,&str)] = &[
    ("quest.create","sssiii"), ("quest.status","s"), ("quest.advance","sk"), ("quest.claim","s")
];

#[derive(Deserialize,Serialize)]
#[serde(deny_unknown_fields)]
pub struct Quest {
    ru:String, en:String, stage:u32, total:u32, item:u32, count:u32, claimed:bool,
}
impl Quest {
    fn valid(&self)->bool{
        [self.ru.as_str(),self.en.as_str()].iter().all(|s|!s.trim().is_empty() && s.chars().count()<=64 && !s.chars().any(char::is_control))
            && (1..=999999).contains(&self.total) && self.stage<=self.total
            && (!self.claimed || self.stage==self.total)
            && (1..=i32::MAX as u32).contains(&self.item) && (1..=9999).contains(&self.count)
    }
}
pub type Book=BTreeMap<String,Quest>;
pub type Shared=Rc<RefCell<Book>>;

pub fn validate(book:&Book)->mlua::Result<()>{
    if book.len()>64 || book.iter().any(|(key,q)|!valid_key(key) || !q.valid()){
        return fail("invalid dynamic quest data or quest limit");
    }
    Ok(())
}
pub fn install(lua:&Lua,api:&Table,book:Shared,commands:Rc<RefCell<Vec<Json>>>,read_only:bool)->mlua::Result<()> {
    for &(name,sig) in FUNCTIONS{
        let quests=book.clone();
        let list=commands.clone();
        api.set(name.split_once('.').unwrap().1,lua.create_function(move |lua,values:Variadic<Value>|{
            if read_only && name!="quest.status"{return fail("read-only console")}
            let args=values.into_iter().map(scalar).collect::<mlua::Result<Vec<_>>>()?;
            check_args(name,sig,&args)?;
            let key=args[0].as_str().unwrap();
            if !valid_key(key){return fail("invalid quest key")}
            let mut rows=quests.borrow_mut();
            if name=="quest.status" {
                return match rows.get(key){Some(q)=>lua.to_value(q),None=>Ok(Value::Nil)};
            }
            if name=="quest.create"{
                let q=Quest{ru:args[1].as_str().unwrap().into(),en:args[2].as_str().unwrap().into(),
                    stage:0,total:args[3].as_u64().unwrap() as u32,item:args[4].as_u64().unwrap() as u32,
                    count:args[5].as_u64().unwrap() as u32,claimed:false};
                if !q.valid(){return fail("invalid quest title, stage count or reward")}
                if let Some(old)=rows.get_mut(key){
                    if (old.total,old.item,old.count)!=(q.total,q.item,q.count){return fail("quest key reused with a different objective or reward")}
                    old.ru=q.ru;old.en=q.en;
                    return Ok(Value::Boolean(false));
                }
                if rows.len()>=64{return fail("quest limit")}
                rows.insert(key.to_owned(),q);
                return Ok(Value::Boolean(true));
            }
            let Some(q)=rows.get_mut(key) else{return fail("unknown quest key")};
            if q.claimed{return Ok(Value::Boolean(false))}
            if name=="quest.advance"{
                let expected=args[1].as_i64().unwrap();
                if expected<0{return fail("expected nonnegative stage")}
                if expected!=q.stage as i64 || q.stage==q.total{return Ok(Value::Boolean(false))}
                q.stage+=1;
            }else{
                if q.stage!=q.total{return Ok(Value::Boolean(false))}
                if list.borrow().len()>=32{return fail("command limit")}
                list.borrow_mut().push(json!({"op":"quest.reward","args":[q.item,q.count,key]}));
                q.claimed=true;
            }
            Ok(Value::Boolean(true))
        })?)?;
    }
    Ok(())
}

pub fn check_order(commands:&[Json])->mlua::Result<()>{
    if let Some(index)=commands.iter().position(|c|c["op"]=="quest.reward"){
        if index+1!=commands.len() || commands.iter().any(|c|c["op"]=="mod.disable"){
            return fail("claim one quest reward as the final action of an enabled mod");
        }
    }
    Ok(())
}
