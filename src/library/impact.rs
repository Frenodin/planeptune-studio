//! Read-only save impact review. Only interpret documented party offsets
//! from the two observed PC slot layouts. Never search arbitrary bytes for IDs.
use super::*;

const SLOT_SIZE: usize = 7 << 20;
const ROSTER: usize = 0x64;
const STRIDE: usize = 0x22b0;
const CAPACITY: usize = 64;

#[derive(Debug)]
struct Party {
    leader: u32,
    battle: Vec<u32>,
    support: Vec<u32>,
    roster: Vec<u32>,
}

fn party(data:&[u8]) -> Option<Party> {
    if data.len()!=SLOT_SIZE { return None; }
    let word=|n:usize| u32::from_le_bytes(data[n..n+4].try_into().unwrap());
    if !matches!(word(0),0x650001|0x640001) || word(16)!=3 || word(32)!=3 || word(96)!=CAPACITY as u32 {
        return None;
    }
    let roster:Vec<_>=(0..CAPACITY).map(|i|word(ROSTER+i*STRIDE)).collect();
    let members:BTreeSet<_>=roster.iter().copied().filter(|n|*n!=0).collect();
    let count=word(ROSTER+CAPACITY*STRIDE) as usize;
    let battle:Vec<_>=(0..3).map(|i|word(20+i*4)).collect();
    let support:Vec<_>=(0..3).map(|i|word(36+i*4)).collect();
    let leader=word(12);
    if count!=members.len() || count!=roster.iter().filter(|n|**n!=0).count()
        || !members.contains(&leader) || !battle.contains(&leader)
        || battle.iter().chain(&support).any(|n|*n!=0 && !members.contains(n)) {
        return None;
    }
    Some(Party{leader, battle, support, roster})
}

fn locations(p:&Party,id:u32) -> Vec<String> {
    let mut hits=Vec::new();
    if p.leader==id { hits.push("leader".into()); }
    for (kind,ids) in [("battle",&p.battle),("support",&p.support),("roster",&p.roster)] {
        for (i,n) in ids.iter().enumerate() {
            if *n==id {hits.push(format!("{kind}/{}",i+1));}
        }
    }
    hits
}

// Report a shortest dependency chain. Disabled dependents are informational
// and their own requirements cannot block removing an enabled package.
fn dependents(index:&Index,name:&str,id:&str) -> Vec<Value> {
    let mut paths=BTreeMap::from([(id.to_owned(),vec![id.to_owned()])]);
    let mut pending=std::collections::VecDeque::from([id.to_owned()]);
    let mut edges:BTreeMap<&str,Vec<(&str,bool)>>=BTreeMap::new();
    let active=&index.profiles[name];
    for (key,hash) in active.iter().chain(index.disabled.get(name).into_iter().flatten()) {
        for dep in &index.packages[hash].manifest.dependencies {
            edges.entry(&dep.id).or_default().push((key,active.contains_key(key)));
        }
    }
    let mut rows=Vec::new();
    while let Some(parent)=pending.pop_front() {
        for &(child,on) in edges.get(parent.as_str()).into_iter().flatten() {
            if paths.contains_key(child){continue;}
            let mut path=paths[&parent].clone();
            path.push(child.to_owned());
            rows.push(json!({"id":child,"active":on,"chain":path}));
            paths.insert(child.to_owned(),path);
            if on {pending.push_back(child.to_owned());}
        }
    }
    rows
}

fn read_slot(path:&Path) -> Result<(File,Vec<u8>)> {
    if path.extension().and_then(|v|v.to_str()).is_none_or(|v|!v.eq_ignore_ascii_case("sav")) {
        return Err("Select a .sav file / Выберите файл .sav".into());
    }
    let mut file=package::plain_file(&transaction::plain(path)?)?;
    let size=file.metadata().map_err(message)?.len();
    if !(1..=64*1024*1024).contains(&size) {return Err("Invalid save size / Неверный размер слота".into());}
    let mut data=vec![0;size as usize];
    file.read_exact(&mut data).map_err(message)?;
    Ok((file,data))
}

fn hero_record(store:&Store, file:&FileEntry) -> Result<u32> {
    if file.size>1024*1024 {return Err("hero size".into());}
    let mut object=package::plain_file(&store.entry(&format!("objects/{}",file.sha256))?)?;
    let mut bytes=Vec::new();
    (&mut object).take(file.size+1).read_to_end(&mut bytes).map_err(message)?;
    if bytes.len() as u64!=file.size || format!("{:x}",Sha256::digest(&bytes))!=file.sha256 {return Err("hero hash".into());}
    let doc:Value=serde_json::from_slice(bytes.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&bytes)).map_err(message)?;
    let id=doc["id"].as_u64().filter(|v|*v>0 && *v<=u32::MAX as u64).ok_or("hero id")?;
    if doc["prototype"].as_u64().is_none(){return Err("prototype".into());}
    Ok(id as u32)
}

fn inspect(store:&Store,index:&Index,name:&str,action:&str,sha:&str,path:Option<&Path>) -> Result<(Value,Option<File>)> {
    let record=index.packages.get(sha).ok_or("Unknown package")?;
    let id=&record.manifest.id;
    let active=index.profiles.get(name).ok_or("Unknown profile")?.get(id).is_some_and(|s|s==sha);
    if !(active && matches!(action,"disable"|"remove") ||
         action=="remove" && index.disabled.get(name).and_then(|d|d.get(id)).is_some_and(|s|s==sha)) {
        return Err("Review the current profile / Проверьте текущий состав профиля".into());
    }
    let users=dependents(index,name,id);
    let blocked=active && users.iter().any(|d|d["active"]==true);
    let slot=path.map(read_slot).transpose()?;
    let digest=slot.as_ref().map(|(_,b)|format!("{:x}",Sha256::digest(b)));
    let parsed=slot.as_ref().and_then(|(_,b)|party(b));
    let mut heroes=Vec::new();
    let mut unknown=Vec::new();
    let mut targets=vec![(id.as_str(),sha)];
    for user in &users {
        let key=user["id"].as_str().ok_or("dependency")?;
        if let Some(dep)=index.profiles[name].get(key){targets.push((key,dep));}
    }
    for (key,hash) in targets {
        for entry in &index.packages[hash].manifest.files {
            let filename=entry.path.to_ascii_lowercase();
            let Some((_,suffix))=filename.rsplit_once("/resources/hero") else {continue};
            if !suffix.strip_suffix(".json").is_some_and(|n|n.bytes().all(|c|c.is_ascii_digit())){continue;}
            match hero_record(store,entry) {
                Ok(n)=>heroes.push(json!({"id":n,"owner":key,"hits":parsed.as_ref().map(|p|locations(p,n)).unwrap_or_default()})),
                Err(_)=>unknown.push(entry.path.clone())
            }
        }
    }
    let mut report=json!({
        "action":action,"package":id,"version":record.manifest.version,"active":active,
        "dependents":users,"blocked":blocked,"heroes":heroes,"unreadable":unknown,
        "slot_hash":digest,"recognized":parsed.is_some(),"revision":index.approval(name)?,
        "unknown_sections":["inventory","quests","world","lua","custom"]
    });
    let approval=(index.approval(name)?,name,sha,&report);
    report["token"]=json!(format!("{:x}",Sha256::digest(serde_json::to_vec(&approval).map_err(message)?)));
    Ok((report,slot.map(|(file,_)|file)))
}

pub(super) fn review(store:&Store,index:&Index,name:&str,action:&str,sha:&str,path:Option<&Path>)->Result<Value>{
    inspect(store,index,name,action,sha,path).map(|r|r.0)
}

pub(super) fn confirm(store:&Store,index:&Index,name:&str,action:&str,sha:&str,path:Option<&Path>,token:Option<String>)->Result<Option<File>> {
    let (review,guard)=inspect(store,index,name,action,sha,path)?;
    if review["token"].as_str()!=token.as_deref() || review["blocked"]==true {
        return Err("Review the profile and slot again / Повторите проверку профиля и сохранения".into());
    }
    Ok(guard)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_structured_party_references() {
        let mut b=vec![0;SLOT_SIZE];
        fn put(b:&mut [u8],p:usize,n:u32){b[p..p+4].copy_from_slice(&n.to_le_bytes());}
        for (p,n) in [(0,0x650001),(12,5),(16,3),(20,5),(32,3),(36,14),(96,64),
            (ROSTER,5),(ROSTER+STRIDE,14),(ROSTER+STRIDE*2,12),(ROSTER+STRIDE*64,3),(800,35)] {
            put(&mut b,p,n);
        }
        let p=party(&b).unwrap();
        assert_eq!(locations(&p,14),["support/1","roster/2"]);
        assert_eq!(locations(&p,12),["roster/3"]);
        assert!(locations(&p,35).is_empty());
        put(&mut b,0,0x640001);
        assert!(party(&b).is_some());
        put(&mut b,0,0);
        assert!(party(&b).is_none());
        put(&mut b,0,0x650001);
        put(&mut b,ROSTER+STRIDE*2,5);
        assert!(party(&b).is_none());
        assert!(party(&b[..100]).is_none());
    }
}
