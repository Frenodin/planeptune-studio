//! Profile-local overrides of a package's own declarative data file.
//! Never accept a destination path from a schema or edit the archive on disk.
use super::*;

pub(super) type Values = BTreeMap<String, Value>;
pub(super) type Overrides = BTreeMap<String, Values>; // archive hash -> non-defaults
const BAD: &str = "Invalid settings / Некорректные настройки";
const PREFIX: &str = "BepInEx/plugins/StudioSettings/";
const SUFFIX: &str = ".svssettings.json";

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Field {
    key: String,
    ru: String,
    en: String,
    kind: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    min: Option<i32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    max: Option<i32>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    choices: Vec<String>,
}
#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Schema {
    format: u32,
    fields: Vec<Field>,
    values: Values, // immutable defaults in the archive, effective values on the stand
}
fn code(v: &str) -> bool {
    (1..=48).contains(&v.len())
        && v.bytes()
            .all(|c| c.is_ascii_alphanumeric() || c == b'_' || c == b'-')
}
impl Field {
    fn accepts(&self, value: &Value) -> bool {
        match (self.kind.as_str(), self.min, self.max) {
            ("bool", None, None) => self.choices.is_empty() && value.is_boolean(),
            ("int", Some(a), Some(b)) => {
                self.choices.is_empty()
                    && value
                        .as_i64()
                        .is_some_and(|x| (i64::from(a)..=i64::from(b)).contains(&x))
            }
            ("choice", None, None) => {
                (2..=32).contains(&self.choices.len())
                    && self.choices.iter().all(|x| code(x))
                    && self.choices.iter().collect::<BTreeSet<_>>().len() == self.choices.len()
                    && value
                        .as_str()
                        .is_some_and(|s| self.choices.iter().any(|c| c == s))
            }
            _ => false,
        }
    }
}
impl Schema {
    fn validate(&self) -> Result<()> {
        let mut keys = BTreeSet::new();
        if self.format != 1
            || !(1..=32).contains(&self.fields.len())
            || self.values.len() != self.fields.len()
        {
            return Err(BAD.into());
        }
        for f in &self.fields {
            if !code(&f.key)
                || !f.key.as_bytes()[0].is_ascii_alphabetic()
                || !keys.insert(f.key.to_ascii_lowercase())
                || [&f.ru, &f.en].iter().any(|s| {
                    s.trim().is_empty() || s.chars().count() > 80 || s.chars().any(char::is_control)
                })
                || !self.values.get(&f.key).is_some_and(|v| f.accepts(v))
            {
                return Err(format!("{BAD} · {}", f.key));
            }
        }
        Ok(())
    }
    fn effective(&self, overrides: Option<&Values>) -> Result<Values> {
        let mut result = self.values.clone();
        for (k, v) in overrides.into_iter().flatten() {
            if !self.fields.iter().any(|f| f.key == *k && f.accepts(v)) {
                return Err(format!("{BAD} · {k}"));
            }
            result.insert(k.clone(), v.clone());
        }
        Ok(result)
    }
    fn parse(&self, args: &[OsString]) -> Result<Values> {
        let mut values = Values::new();
        let mut seen = BTreeSet::new();
        for arg in args {
            let (k, text) = arg.to_str().and_then(|s| s.split_once('=')).ok_or(BAD)?;
            let field = self.fields.iter().find(|f| f.key == k).ok_or(BAD)?;
            if !seen.insert(k) {
                return Err(BAD.into());
            }
            let value = match field.kind.as_str() {
                "int" => json!(text.parse::<i32>().map_err(|_| BAD)?),
                "bool" => json!(text.parse::<bool>().map_err(|_| BAD)?),
                _ => json!(text),
            };
            if !field.accepts(&value) {
                return Err(format!("{BAD} · {k}"));
            }
            if value != self.values[k] {
                values.insert(k.to_owned(), value);
            }
        }
        if seen.len() != self.fields.len() {
            return Err(BAD.into());
        }
        Ok(values)
    }
}
fn schema(
    store: &Store,
    index: &Index,
    sha: &str,
    sources: &mut [Source],
) -> Result<Option<(Schema, FileEntry)>> {
    let rec = index.packages.get(sha).ok_or(BAD)?;
    let mut found = None;
    for (f, offset) in rec.manifest.files.iter().zip(&rec.offsets) {
        if !f.path.to_ascii_lowercase().ends_with(SUFFIX) {
            continue;
        }
        if f.kind != "metadata"
            || f.path != format!("{PREFIX}{}{SUFFIX}", rec.manifest.id)
            || found.is_some()
        {
            return Err(format!("{BAD} · {}", f.path));
        }
        let doc: Schema = serde_json::from_slice(&fields::bytes(store, sources, sha, *offset, f)?)
            .map_err(|_| format!("{BAD} · {}", f.path))?;
        doc.validate()?;
        found = Some((doc, f.clone()));
    }
    Ok(found)
}
pub(super) fn prune(index: &mut Index, name: &str) {
    if let Some(set) = index.options.get_mut(name) {
        let members = &index.profiles[name];
        let inactive = index.disabled.get(name);
        set.retain(|sha, _| {
            index.packages.get(sha).is_some_and(|r| {
                let id = &r.manifest.id;
                members.get(id).or_else(|| inactive?.get(id)) == Some(sha)
            })
        });
        if set.is_empty() {
            index.options.remove(name);
        }
    }
}
pub(super) fn revision(index: &Index, name: &str) -> Result<Option<String>> {
    let Some(set) = index.options.get(name) else {
        return Ok(None);
    };
    let active = index.profiles[name]
        .values()
        .filter_map(|sha| Some((sha, set.get(sha)?)))
        .collect::<BTreeMap<_, _>>();
    if active.is_empty() {
        return Ok(None);
    }
    Ok(Some(format!(
        "{:x}",
        Sha256::digest(serde_json::to_vec(&active).map_err(message)?)
    )))
}
#[derive(Default)]
pub(super) struct Generated {
    files: BTreeMap<String, (FileEntry, Vec<u8>)>,
}
impl Generated {
    pub(super) fn expected<'a>(&'a self, f: &'a FileEntry) -> &'a FileEntry {
        self.files.get(&f.path).map(|p| &p.0).unwrap_or(f)
    }
    pub(super) fn project(&self, packages: &mut [Package]) {
        for f in packages.iter_mut().flat_map(|p| &mut p.manifest.files) {
            if let Some((entry, _)) = self.files.get(&f.path) {
                *f = entry.clone();
            }
        }
    }
    pub(super) fn write(&self, file: &plan::PlannedFile, dest: &Path) -> Result<bool> {
        let Some((entry, bytes)) = self.files.get(&file.path) else {
            return Ok(false);
        };
        if file.size != entry.size || file.sha256 != entry.sha256 {
            return Err(BAD.into());
        }
        transaction::new_file(dest, bytes)?;
        Ok(true)
    }
}
pub(super) fn generate(
    store: &Store,
    index: &Index,
    name: &str,
    sources: &mut [Source],
) -> Result<Generated> {
    let mut out = Generated::default();
    for sha in index.profiles[name].values() {
        let values = index.options.get(name).and_then(|set| set.get(sha));
        let doc = schema(store, index, sha, sources)?;
        if values.is_none() {
            continue;
        }
        let (mut doc, mut entry) = doc.ok_or(BAD)?;
        doc.values = doc.effective(values)?;
        let bytes = serde_json::to_vec(&doc).map_err(message)?;
        entry.size = bytes.len() as u64;
        entry.sha256 = format!("{:x}", Sha256::digest(&bytes));
        out.files.insert(entry.path.clone(), (entry, bytes));
    }
    Ok(out)
}
pub(super) fn run(
    store: &Store,
    index: &Index,
    name: &str,
    items: &[OsString],
    expect: Option<&str>,
) -> Result<Value> {
    let [hash, op, args @ ..] = items else {
        return Err(USAGE.into());
    };
    let sha = hash.to_str().ok_or(BAD)?;
    let rec = index.packages.get(sha).ok_or(BAD)?;
    let id = &rec.manifest.id;
    if index
        .profiles
        .get(name)
        .and_then(|p| p.get(id))
        .or_else(|| index.disabled.get(name)?.get(id))
        .map(String::as_str)
        != Some(sha)
    {
        return Err("Select this release in the profile / Выберите эту версию в профиле".into());
    }
    let (doc, _) = schema(store, index, sha, &mut [])?
        .ok_or("No settings schema / Автор не задал настройки")?;
    let token = index.approval(name)?;
    let current = index.options.get(name).and_then(|s| s.get(sha));
    let values = doc.effective(current)?;
    let next = match op.to_str() {
        Some("show") if args.is_empty() && expect.is_none() => {
            return Ok(
                json!({"profile":name,"fields":doc.fields,"defaults":doc.values,"values":values,"token":token}),
            );
        }
        Some("reset") if args.is_empty() => Values::new(),
        Some("set") => doc.parse(args)?,
        _ => return Err(USAGE.into()),
    };
    if expect != Some(token.as_str()) {
        return Err("Reopen settings / Профиль изменился. Откройте настройки заново".into());
    }
    let mut updated = index.clone();
    let group = updated.options.entry(name.into()).or_default();
    if next.is_empty() {
        group.remove(sha);
    } else {
        group.insert(sha.into(), next);
    }
    prune(&mut updated, name);
    store.commit(index, &updated, &mut [])?;
    Ok(json!({"profile":name,"changed":index.options!=updated.options}))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn sample() -> Schema {
        serde_json::from_value(json!({"format":1,"fields":[
        {"key":"amount","kind":"int","min":-2,"max":5,"ru":"Число","en":"Amount"},
        {"key":"visible","kind":"bool","ru":"Видимость","en":"Visibility"},
        {"key":"style","kind":"choice","choices":["one","two"],"ru":"Вид","en":"Style"}],
        "values":{"amount":0,"visible":true,"style":"one"}}))
        .unwrap()
    }
    #[test]
    fn strict_values() {
        let d = sample();
        d.validate().unwrap();
        let parse =
            |s: &str| d.parse(&s.split_whitespace().map(OsString::from).collect::<Vec<_>>());
        assert_eq!(parse("amount=-2 visible=true style=two").unwrap().len(), 2);
        for bad in [
            "amount=6",
            "amount=-3",
            "amount=0.1",
            "visible=1",
            "style=three",
            "other=7",
            "amount=5 amount=0",
        ] {
            let mut s = vec!["amount=5", "visible=false", "style=two"];
            s[match bad.split_once('=').unwrap().0 {
                "amount" => 0,
                "visible" => 1,
                _ => 2,
            }] = bad;
            assert!(parse(&s.join(" ")).is_err());
        }
        assert!(parse("visible=true").is_err());
    }
    #[test]
    fn strict_schema() {
        let mut bad = sample();
        bad.fields[0].key = "--library".into();
        bad.values.remove("amount");
        bad.values.insert("--library".into(), json!(0));
        assert!(bad.validate().is_err());
        let mut d = sample();
        d.fields[0].min = Some(6);
        assert!(d.validate().is_err());
        let mut d = sample();
        d.values.insert("visible".into(), json!("true"));
        assert!(d.validate().is_err());
        let mut d = sample();
        d.fields[1].key = "amount".into();
        assert!(d.validate().is_err());
        let mut d = sample();
        d.fields[2].choices.push("one".into());
        assert!(d.validate().is_err());
    }
}
