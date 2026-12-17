use super::*;

#[derive(Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Owner {
    id: String,
    title: String,
}
type Entries = BTreeMap<u32, Owner>;
pub(super) type Register = BTreeMap<String, BTreeMap<String, Entries>>;

fn bounds(kind: &str) -> Result<(u32, u32)> {
    Ok(match kind {
        "item" => (600001, 699999),
        "shop" => (95000, 99999),
        "story" => (80001, 89999),
        "effect" => (31, 999),
        "skill" => (15000, 19999),
        _ => return Err("Unknown ID type".into()),
    })
}
impl Owner {
    fn check(&self) -> Result<()> {
        if self.id.len() != 32 || !self.id.bytes().all(|c| matches!(c,b'0'..=b'9'|b'a'..=b'f')) {
            return Err("Invalid project ID".into());
        }
        profile_name(&self.title)
    }
}
pub(super) fn validate(index: &Index) -> Result<()> {
    for (profile, kinds) in &index.reservations {
        if !index.profiles.contains_key(profile) {
            return Err("Unknown ID profile".into());
        }
        for (kind, entries) in kinds {
            let (lo, hi) = bounds(kind)?;
            for (id, owner) in entries {
                if !(lo..=hi).contains(id) {
                    return Err("Invalid ID reservation".into());
                }
                owner.check()?;
            }
        }
    }
    Ok(())
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    owner: Owner,
    kind: String,
    action: String,
    number: Option<u32>,
    profile: Option<String>,
    occupied: BTreeSet<u32>,
    used: BTreeSet<u32>,
}

fn update(index: &mut Index, r: Request) -> Result<Value> {
    let profile = &index.selected_profile;
    if r.profile.as_ref().is_some_and(|p| p != profile) {
        return Err(
            "Профиль изменился. Обновите список ID. / Profile changed. Refresh IDs.".into(),
        );
    }
    r.owner.check()?;
    let (lo, hi) = bounds(&r.kind)?;
    let entries = index
        .reservations
        .entry(profile.clone())
        .or_default()
        .entry(r.kind.clone())
        .or_default();
    let conflict = |n: u32, owner: &Owner| {
        format!(
            "{} #{n} · ID занят / ID reserved · {} [{}] · {profile}",
            r.kind, owner.title, owner.id
        )
    };
    let check = |n: u32| -> Result<()> {
        if !(lo..=hi).contains(&n) {
            return Err(format!("ID #{n} · {lo}…{hi}"));
        }
        if r.occupied.contains(&n) {
            return Err(format!("ID #{n} · Занят игрой / Used by game"));
        }
        Ok(())
    };
    let available = |entries: &Entries| {
        let valid = |n: &u32| !r.used.contains(n) && !r.occupied.contains(n);
        entries
            .iter()
            .find(|(n, o)| o.id == r.owner.id && valid(n))
            .map(|(n, _)| *n)
            .or_else(|| (lo..=hi).find(|n| valid(n) && !entries.contains_key(n)))
    };
    let mut selected = None;
    match r.action.as_str() {
        "list" => {}
        "release" | "reserve" => {
            let n = r
                .number
                .or_else(|| available(entries))
                .ok_or("Нет свободных ID / No free IDs")?;
            check(n)?;
            if let Some(other) = entries.get(&n) {
                if other.id != r.owner.id {
                    return Err(conflict(n, other));
                }
            }
            if r.used.contains(&n) {
                return Err(format!(
                    "ID #{n} · Используется проектом / In use by project"
                ));
            }
            if r.action == "release" {
                if r.number.is_none() || entries.remove(&n).is_none() {
                    return Err("Нет резерва / Not reserved".into());
                }
            } else {
                entries.insert(n, r.owner.clone());
                selected = Some(n)
            }
        }
        "sync" => {
            // Validate every new record of this type before publishing any claim.
            for &n in &r.used {
                check(n)?;
                if let Some(other) = entries.get(&n) {
                    if other.id != r.owner.id {
                        return Err(conflict(n, other));
                    }
                }
            }
            for &n in &r.used {
                entries.insert(n, r.owner.clone());
            }
        }
        _ => return Err("Unknown ID action".into()),
    }
    Ok(
        json!({"profile":profile,"next":selected.or_else(||available(entries)),"entries":entries,"range":[lo,hi]}),
    )
}

#[derive(Deserialize)]
#[serde(untagged)]
enum Command {
    One(Request),
    Many(Vec<Request>),
}

fn batch(old: &Index, requests: Vec<Request>) -> Result<Index> {
    let mut updated = old.clone();
    let first = requests.first().ok_or("Missing ID requests")?;
    let owner = first.owner.id.clone();
    if requests.len() > 5 {
        return Err("Too many ID types".into());
    }
    let mut seen = BTreeSet::new();
    for r in requests {
        if r.action != "sync" || r.owner.id != owner || !seen.insert(r.kind.clone()) {
            return Err("Invalid ID batch".into());
        }
        update(&mut updated, r)?;
    }
    Ok(updated)
}

pub(super) fn run(root: &Path) -> Result<Value> {
    let cmd: Command =
        serde_json::from_reader(io::stdin().lock().take(4 * 1024 * 1024)).map_err(message)?;
    let (store, old) = Store::open(root)?;
    match cmd {
        Command::One(r) => {
            let write = r.action != "list";
            let mut index = old.clone();
            let report = update(&mut index, r)?;
            if write {
                store.commit(&old, &index, &mut [])?
            }
            Ok(report)
        }
        Command::Many(requests) => {
            let index = batch(&old, requests)?;
            store.commit(&old, &index, &mut [])?;
            Ok(json!({"profile":old.selected_profile}))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn req(owner: &str, action: &str, number: Option<u32>) -> Request {
        Request {
            kind: "effect".into(),
            owner: Owner {
                id: owner.repeat(32),
                title: owner.into(),
            },
            action: action.into(),
            number,
            profile: None,
            occupied: BTreeSet::from([31]),
            used: BTreeSet::new(),
        }
    }
    #[test]
    fn multiple_kinds_commit_together() {
        let mut i = Index::empty();
        update(&mut i, req("b", "reserve", Some(32))).unwrap();
        let make = |n| {
            let mut item = req("a", "sync", None);
            item.kind = "item".into();
            item.used.insert(600002);
            let mut effect = req("a", "sync", None);
            effect.used.insert(n);
            vec![item, effect]
        };
        assert!(batch(&i, make(32)).is_err());
        assert!(!i.reservations["default"].contains_key("item"));
        let next = batch(&i, make(33)).unwrap();
        assert_eq!(
            next.reservations["default"]["item"][&600002].id,
            "a".repeat(32)
        );
        assert_eq!(
            next.reservations["default"]["effect"][&33].id,
            "a".repeat(32)
        );
    }
    #[test]
    fn id_owners_and_profile_isolation() {
        let mut i = Index::empty();
        assert_eq!(
            update(&mut i, req("a", "reserve", None)).unwrap()["next"],
            32
        );
        assert_eq!(
            update(&mut i, req("b", "reserve", None)).unwrap()["next"],
            33
        );
        for n in [30, 31, 32] {
            assert!(update(&mut i, req("b", "reserve", Some(n))).is_err())
        }
        assert!(update(&mut i, req("b", "release", Some(32))).is_err());
        let mut r = req("a", "release", Some(32));
        r.used.insert(32);
        assert!(update(&mut i, r).is_err());
        let mut r = req("a", "sync", None);
        r.used.extend([32, 33, 34]);
        assert!(update(&mut i, r).is_err());
        assert!(!i.reservations["default"]["effect"].contains_key(&34));
        i.profiles.insert("second".into(), Profile::new());
        i.selected_profile = "second".into();
        let mut r = req("b", "reserve", None);
        r.profile = Some("default".into());
        assert!(update(&mut i, r).is_err());
        assert_eq!(
            update(&mut i, req("b", "reserve", None)).unwrap()["next"],
            32
        );
        i.validate().unwrap();
    }
}
