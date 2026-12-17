//! Public list format. Never serialize Saved, State, a manifest or the library
//! index into an exchange file. This is a read-only comparison, not deployment.
use super::*;

const LIMIT: u64 = 8 * 1024 * 1024;
const SUFFIX: &str = ".svslist.json";
const INVALID: &str = "Invalid mod list / Некорректный список модов";

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Entry {
    id: String,
    version: String,
    sha256: String,
    enabled: bool,
    // Both are 1-based. The load order excludes disabled mods.
    order: Option<usize>,
    slot: Option<usize>,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct List {
    format: u32,
    game_build: String,
    mods: Vec<Entry>,
    checksum: String,
}

fn positions(names: &[String]) -> BTreeMap<&str, usize> {
    names
        .iter()
        .enumerate()
        .map(|(i, id)| (id.as_str(), i + 1))
        .collect()
}

impl List {
    fn digest(&self) -> Result<String> {
        let bytes =
            serde_json::to_vec(&(self.format, &self.game_build, &self.mods)).map_err(message)?;
        Ok(format!("{:x}", Sha256::digest(bytes)))
    }
    fn from_snapshot(saved: &Saved) -> Result<Self> {
        saved.pins()?;
        let state = &saved.state;
        let ranks = positions(&state.order);
        let slots = positions(state.slots.as_deref().unwrap_or_default());
        let mut mods = state
            .releases
            .iter()
            .map(|(id, r)| Entry {
                id: id.clone(),
                version: r.version.clone(),
                sha256: r.sha256.clone(),
                enabled: r.enabled,
                order: ranks.get(id.as_str()).copied(),
                slot: slots.get(id.as_str()).copied(),
            })
            .collect::<Vec<_>>();
        mods.sort_by_key(|r| (r.order.unwrap_or(usize::MAX), r.slot.unwrap_or(usize::MAX)));
        let mut list = Self {
            format: 1,
            game_build: plan::BUILD.to_owned(),
            mods,
            checksum: String::new(),
        };
        list.checksum = list.digest()?;
        list.validate()?;
        Ok(list)
    }
    fn validate(&self) -> Result<()> {
        if self.format != 1 || self.game_build != plan::BUILD {
            return Err(
                "Unsupported list version or game build / Другая версия списка или сборка игры"
                    .into(),
            );
        }
        let mut ids = BTreeSet::new();
        let mut hashes = BTreeSet::new();
        let mut order = BTreeSet::new();
        let mut slots = BTreeSet::new();
        for row in &self.mods {
            package::validate_id(&row.id).map_err(|_| INVALID)?;
            crate::version::release(&row.version).map_err(|_| INVALID)?;
            if !digest_ok(&row.sha256)
                || !ids.insert(&row.id)
                || !hashes.insert(&row.sha256)
                || row.enabled != row.order.is_some()
                || row.order.is_some_and(|n| !order.insert(n))
                || row.slot.is_some_and(|n| !slots.insert(n))
            {
                return Err(INVALID.into());
            }
        }
        if !order.iter().copied().eq(1..=order.len()) || !slots.iter().copied().eq(1..=slots.len())
        {
            return Err(INVALID.into());
        }
        if self.digest()? != self.checksum {
            return Err("List checksum mismatch / Контрольная сумма списка не совпадает".into());
        }
        Ok(())
    }
}

fn filename(path: &Path) -> Result<PathBuf> {
    let name = path.file_name().and_then(|v| v.to_str()).ok_or(INVALID)?;
    if name.len() <= SUFFIX.len()
        || !name.to_ascii_lowercase().ends_with(SUFFIX)
        || name.contains(':')
    {
        return Err("Expected .svslist.json / Выберите файл .svslist.json".into());
    }
    transaction::plain(path)
}

fn read(path: &Path) -> Result<List> {
    let file = package::plain_file(&filename(path)?)?;
    let size = file.metadata().map_err(message)?.len();
    if size == 0 || size > LIMIT {
        return Err(INVALID.into());
    }
    let mut bytes = Vec::with_capacity(size as usize);
    file.take(LIMIT + 1)
        .read_to_end(&mut bytes)
        .map_err(message)?;
    if bytes.len() as u64 != size {
        return Err(INVALID.into());
    }
    let list: List = serde_json::from_slice(&bytes).map_err(|_| INVALID)?;
    list.validate()?;
    Ok(list)
}

fn export(store: &Store, snapshot: &Saved, path: &Path) -> Result<Value> {
    let dest = filename(path)?;
    let parent = dest.parent().ok_or(INVALID)?;
    let _hold = backup::pin_directories(parent)?;
    if fs::canonicalize(parent)
        .map_err(message)?
        .starts_with(fs::canonicalize(&store.root).map_err(message)?)
    {
        return Err("Save outside the library / Выберите папку вне библиотеки".into());
    }
    if dest.try_exists().map_err(message)? {
        return Err("Choose a new file / Файл уже существует. Выберите новое имя".into());
    }
    let list = List::from_snapshot(snapshot)?;
    let data = serde_json::to_vec_pretty(&list).map_err(message)?;
    if data.len() as u64 > LIMIT {
        return Err("List exceeds 8 MiB / Список больше 8 МБ".into());
    }
    let mut budget = crate::space::Budget::default();
    let disk = budget.at(parent, "list")?;
    disk.file(crate::space::Kind::Metadata, data.len() as u64);
    disk.reserve(1);
    budget.finish().ensure()?;
    let tmp = parent.join(format!(".svs-{}{}", transaction::id(), SUFFIX));
    transaction::new_file(&tmp, &data)?;
    let publish = || -> Result<()> {
        if read(&tmp)?.checksum != list.checksum {
            return Err(INVALID.into());
        }
        transaction::move_new(&tmp, &dest)
    };
    if let Err(e) = publish() {
        let _ = fs::remove_file(tmp);
        return Err(e);
    }
    Ok(json!({"count":list.mods.len(),"bytes":data.len(),"checksum":list.checksum}))
}

fn compare(store: &Store, index: &Index, profile: &str, list: List) -> Result<Value> {
    let active = &index.profiles[profile];
    let disabled = index.disabled.get(profile);
    let order = index.order(&store.root, profile)?;
    let ranks = positions(&order);
    let priority = positions(
        index
            .priorities
            .get(profile)
            .map(Vec::as_slice)
            .unwrap_or_default(),
    );
    let mut available = BTreeMap::<&str, BTreeSet<&str>>::new();
    for record in index.packages.values() {
        available
            .entry(&record.manifest.id)
            .or_default()
            .insert(&record.manifest.version);
    }
    let mut exact = 0;
    let mut matched = 0;
    let mut rows = Vec::new();
    let mut remaining: BTreeSet<_> = active
        .keys()
        .chain(disabled.into_iter().flatten().map(|(id, _)| id))
        .collect();
    for entry in &list.mods {
        let id = entry.id.as_str();
        remaining.remove(&entry.id);
        let versions = available.get(id).cloned().unwrap_or_default();
        let status = match index.packages.get(&entry.sha256) {
            Some(rec) if rec.manifest.id != id || rec.manifest.version != entry.version => {
                "mismatch"
            }
            Some(rec) if store.verified(&entry.sha256, rec).is_err() => "damaged",
            Some(_) => "found",
            None if versions.contains(entry.version.as_str()) => "mismatch",
            None if !versions.is_empty() => "other",
            None => "missing",
        };
        let local = active.get(id).or_else(|| disabled.and_then(|m| m.get(id)));
        let enabled = active.contains_key(id);
        let rank = ranks.get(id).copied();
        let slot = priority.get(id).copied();
        let same = status == "found"
            && local == Some(&entry.sha256)
            && enabled == entry.enabled
            && rank == entry.order
            && slot == entry.slot;
        if status == "found" {
            exact += 1;
        }
        if same {
            matched += 1;
        }
        rows.push(json!({"required":entry,"status":status,"versions":versions,
            "local_hash":local,"local_version":local.map(|h|&index.packages[h].manifest.version),
            "local_enabled":enabled,"local_order":rank,"local_slot":slot,"matches":same}));
    }
    Ok(
        json!({"checksum":list.checksum,"count":rows.len(),"found":exact,"needed":rows.len()-exact,
        "matched":matched,"equal":remaining.is_empty()&&matched==rows.len(),"extra":remaining,"rows":rows}),
    )
}

pub(in crate::library) fn run(
    store: &Store,
    index: &Index,
    profile: &str,
    items: &[OsString],
    output: Option<&Path>,
) -> Result<Value> {
    if !index.profiles.contains_key(profile) {
        return Err("Unknown profile / Нет профиля".into());
    }
    match (items, output) {
        ([op, key], Some(dest)) if op == "export" => {
            let snapshot = index
                .snapshots
                .get(profile)
                .and_then(|g| g.get(key.to_str()?))
                .ok_or("Unknown snapshot / Нет снимка")?;
            snapshot.pins()?;
            snapshot.state.verify(store, index)?;
            export(store, snapshot, dest)
        }
        ([op, path], None) if op == "check" => {
            compare(store, index, profile, read(Path::new(path))?)
        }
        _ => Err(USAGE.into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn sample() -> List {
        let mut list = List {
            format: 1,
            game_build: plan::BUILD.into(),
            mods: vec![
                Entry {
                    id: "one.mod".into(),
                    version: "1.0.0".into(),
                    sha256: "a".repeat(64),
                    enabled: true,
                    order: Some(1),
                    slot: Some(2),
                },
                Entry {
                    id: "two.mod".into(),
                    version: "1.1.0".into(),
                    sha256: "b".repeat(64),
                    enabled: false,
                    order: None,
                    slot: Some(1),
                },
            ],
            checksum: String::new(),
        };
        list.checksum = list.digest().unwrap();
        list
    }
    #[test]
    fn rejects_invalid_entries_even_with_updated_checksum() {
        let invalid = |mut list: List| {
            list.checksum = list.digest().unwrap();
            assert!(list.validate().is_err());
        };
        let mut s = sample();
        s.validate().unwrap();
        s.mods[0].version = "1.0.1".into();
        assert!(s.validate().is_err());
        s.mods[0].id = "two.mod".into();
        invalid(s);
        let mut s = sample();
        s.mods[1].order = Some(2);
        invalid(s);
        let mut s = sample();
        s.mods[1].slot = Some(2);
        invalid(s);
        let mut s = sample();
        s.mods[0].id = "../one.mod".into();
        invalid(s);
        let mut s = sample();
        s.mods[0].sha256 = "b".repeat(64);
        invalid(s);
    }
    #[test]
    fn extra_private_fields_are_not_accepted() {
        let mut v = json!(sample());
        v["mods"][0]["settings"] = json!({"local":"data"});
        assert!(serde_json::from_value::<List>(v).is_err());
    }
}
