//! A snapshot pins existing archives, never a deployment or a copy of the client.
use super::*;

pub(super) mod portable;

#[derive(Clone, Deserialize, Serialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
struct Release {
    version: String,
    sha256: String,
    enabled: bool,
    // These are references to immutable files in the object store.
    settings: Profile,
}

#[derive(Clone, Deserialize, Serialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
struct State {
    releases: BTreeMap<String, Release>,
    // None means automatic ordering. Slots can include disabled releases.
    slots: Option<Vec<String>>,
    order: Vec<String>,
    choices: Profile,
    parameters: BTreeMap<String, Option<i32>>,
    #[serde(default, skip_serializing_if="BTreeMap::is_empty")]
    options: settings::Overrides,
    unresolved: usize,
}

#[derive(Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Saved {
    state: State,
    digest: String,
}

impl Saved {
    pub(super) fn capture(store:&Store,index:&Index,profile:&str) -> Result<Self> {
        let state=State::capture(store,index,profile)?;
        let digest=state.digest()?;
        Ok(Self{state,digest})
    }
    pub(super) fn revision(&self) -> &str { &self.digest }
    pub(super) fn save_as(&self,store:&Store,index:&Index,profile:&str,key:&str) -> Result<()> {
        profile_name(key)?;
        self.pins()?;
        self.state.project(store,index,profile)?;
        let mut next=index.clone();
        let group=next.snapshots.entry(profile.into()).or_default();
        if let Some(previous)=group.get(key) {
            if previous.state!=self.state {return Err("Snapshot already exists / Имя снимка занято".into());}
            return Ok(());
        }
        group.insert(key.to_owned(),self.clone());
        store.commit(index,&next,&mut [])
    }

    pub(super) fn pins(&self) -> Result<Vec<String>> {
        if self.state.digest()? != self.digest {
            return Err("Snapshot checksum mismatch / Повреждён снимок профиля".into());
        }
        Ok(self.state.releases.values().map(|r| r.sha256.clone()).collect())
    }
}

impl State {
    fn digest(&self) -> Result<String> {
        Ok(format!("{:x}", Sha256::digest(serde_json::to_vec(self).map_err(message)?)))
    }

    fn capture(store: &Store, index: &Index, profile: &str) -> Result<Self> {
        let active = &index.profiles[profile];
        let report = fields::scan(store, index, profile, &mut [])?;
        let mut releases = BTreeMap::new();
        for (id, hash) in active.iter().chain(index.disabled.get(profile).into_iter().flatten()) {
            let m = &index.packages[hash].manifest;
            let settings = m.files.iter().filter(|file| {
                let name = file.path.to_ascii_lowercase();
                [".json", ".ini", ".cfg", ".toml", ".yaml", ".yml"].iter().any(|ext| name.ends_with(ext))
            }).map(|f| (f.path.clone(), f.sha256.clone())).collect();
            releases.insert(id.clone(), Release {
                version: m.version.clone(),
                sha256: hash.clone(),
                enabled: active.contains_key(id),
                settings,
            });
        }
        Ok(Self {
            releases,
            slots: index.priorities.get(profile).cloned(),
            order: index.order(&store.root, profile)?,
            choices: report.choices(),
            parameters: report.parameters(),
            options: index.options.get(profile).cloned().unwrap_or_default(),
            unresolved: report.unresolved,
        })
    }

    fn verify(&self, store: &Store, index: &Index) -> Result<()> {
        for (id, r) in &self.releases {
            let rec = index.packages.get(&r.sha256)
                .filter(|rec| rec.manifest.id == *id && rec.manifest.version == r.version)
                .ok_or_else(|| format!("Missing release / Нет версии · {id} {} [{}]",r.version,r.sha256))?;
            store.verified(&r.sha256, rec)?;
        }
        Ok(())
    }

    fn project(&self, store: &Store, index: &Index, profile: &str) -> Result<Index> {
        self.verify(store,index)?;
        let mut next=index.clone();
        let (active, disabled): (Profile, Profile) = self.releases.iter()
            .map(|(id,r)| (id.clone(), r.sha256.clone()))
            .partition(|(id,_)| self.releases[id].enabled);
        next.profiles.insert(profile.into(),active);
        next.disabled.remove(profile);
        if !disabled.is_empty() { next.disabled.insert(profile.into(), disabled); }
        next.priorities.remove(profile);
        if let Some(slots)=&self.slots { next.priorities.insert(profile.into(),slots.clone()); }
        next.options.remove(profile);
        if !self.options.is_empty(){next.options.insert(profile.into(),self.options.clone());}
        settings::prune(&mut next,profile);
        next.choices.remove(profile);
        if !self.choices.is_empty() { next.choices.insert(profile.into(),self.choices.clone()); }
        trust::observe(store,index,&mut next,profile,&[])?;
        next.validate()?;
        resolve(&store.root, &next, next.profiles[profile].clone(), false)?;
        if Self::capture(store,&next,profile)? != *self {
            return Err("Snapshot no longer matches / Изменились параметры, порядок или решения конфликтов".into());
        }
        Ok(next)
    }
}

fn token(index:&Index, profile:&str, action:&str, key:&str) -> Result<String> {
    let args=(index.approval(profile)?,profile,action,key);
    Ok(format!("{:x}",Sha256::digest(serde_json::to_vec(&args).map_err(message)?)))
}

pub(super) fn run(store:&Store, index:&Index, profile:&str, items:&[OsString], expect:Option<&str>) -> Result<Value> {
    if !index.profiles.contains_key(profile) { return Err(format!("Unknown profile · {profile}")); }
    let args:Vec<_>=items.iter().map(|s| s.to_str().ok_or(USAGE)).collect::<std::result::Result<_,_>>()?;
    let group=index.snapshots.get(profile);
    let lookup=|key:&str| group.and_then(|m| m.get(key)).ok_or_else(||format!("Unknown snapshot / Нет снимка · {key}"));
    let read=|key:&str| -> Result<&State> {
        let saved=lookup(key)?;
        saved.pins()?;
        Ok(&saved.state)
    };
    let approve=|action:&str,key:&str| -> Result<()> {
        if expect != Some(token(index,profile,action,key)?.as_str()) {
            return Err("Review the current profile again / Сравните с текущим профилем ещё раз".into());
        }
        Ok(())
    };
    match args.as_slice() {
        ["list"] if expect.is_none() => {
            let names=group.into_iter().flat_map(|m|m.keys()).collect::<Vec<_>>();
            Ok(json!({"profile":profile,"names":names}))
        }
        ["save", key] if expect.is_none() => {
            profile_name(key)?;
            if lookup(key).is_ok() { return Err("Snapshot already exists / Это имя уже занято".into()); }
            let state=State::capture(store,index,profile)?;
            state.verify(store,index)?;
            let digest=state.digest()?;
            let mut next=index.clone();
            next.snapshots.entry(profile.into()).or_default().insert((*key).into(),Saved{state,digest:digest.clone()});
            store.commit(index,&next,&mut [])?;
            Ok(json!({"profile":profile,"digest":digest,"bytes":next.bytes()?.len()-index.bytes()?.len()}))
        }
        ["diff", key] if expect.is_none() => {
            let before=State::capture(store,index,profile)?;
            let after=read(key)?;
            Ok(json!({"profile":profile,"before":before,"after":after,"equal":before==*after,
                "restore":token(index,profile,"restore",key)?,"delete":token(index,profile,"delete",key)?}))
        }
        ["diff", a, b] if expect.is_none() => {
            let before=read(a)?;
            let after=read(b)?;
            Ok(json!({"profile":profile,"before":before,"after":after,"equal":before==after}))
        }
        ["restore", key] => {
            approve("restore",key)?;
            let next=read(key)?.project(store,index,profile)?;
            store.commit(index,&next,&mut [])?;
            Ok(json!({"profile":profile,"restored":key}))
        }
        ["delete", key] => {
            approve("delete",key)?;
            lookup(key)?;
            let mut next=index.clone();
            let saved=next.snapshots.get_mut(profile).unwrap();
            saved.remove(*key);
            if saved.is_empty(){next.snapshots.remove(profile);}
            store.commit(index,&next,&mut [])?;
            Ok(json!({"profile":profile,"deleted":key}))
        }
        _=>Err(USAGE.into())
    }
}
