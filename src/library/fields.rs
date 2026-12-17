//! A field contribution is one stored, hashed file. Never infer edits from a DLL
//! or suppress an entire package to settle a single field.
use super::*;

const PREFIX: &str = "BepInEx/plugins/StudioFields/Changes/";
const MAX: u64 = 16 * 1024;
pub(super) const SIDECAR: &str = "profile.svschoices.json";

#[derive(Deserialize)]
struct Stock {
    ru: String,
    en: String,
    stats: BTreeMap<String, i32>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Edit {
    format: u32,
    table: String,
    record: u32,
    field: String,
    original: i32,
    value: i32,
}

#[derive(Serialize)]
struct Candidate {
    owner: String,
    version: String,
    sha: String,
    path: String,
    value: i32,
}

#[derive(Serialize)]
pub(super) struct Group {
    key: String,
    ru: String,
    en: String,
    table: String,
    record: u32,
    field: String,
    original: i32,
    offers: Vec<Candidate>,
    token: String,
    conflict: bool,
    selected: Option<String>,
    effective: Option<i32>,
}

// A profile is a projection over the stock record, never over the previous
// profile. Disabling a mod therefore also restores the fields it alone owned.
#[derive(Serialize)]
pub(super) struct MergedRecord {
    table: String,
    record: u32,
    ru: String,
    en: String,
    original: BTreeMap<String, i32>,
    effective: BTreeMap<String, Option<i32>>,
    // Exactly one physical contribution for every decided field, including
    // the case where multiple releases propose the same value.
    sources: BTreeMap<String, String>,
}

impl MergedRecord {
    fn new(group: &Group, stock: &Stock) -> Self {
        Self {
            table: group.table.clone(),
            record: group.record,
            ru: stock.ru.clone(),
            en: stock.en.clone(),
            original: stock.stats.clone(),
            effective: stock
                .stats
                .iter()
                .map(|(k, v)| (k.clone(), Some(*v)))
                .collect(),
            sources: BTreeMap::new(),
        }
    }
}

#[derive(Default, Serialize)]
pub(super) struct Report {
    #[serde(skip)]
    pub generated: settings::Generated,
    pub looks: Vec<looks::Slot>,
    pub groups: Vec<Group>,
    pub files: Vec<overlap::FileChoice>,
    pub records: Vec<MergedRecord>,
    pub unresolved: usize,
}

impl Report {
    pub(super) fn parameters(&self) -> BTreeMap<String, Option<i32>> {
        self.groups.iter().map(|g| (g.key.clone(), g.effective)).collect()
    }

    pub fn choices(&self) -> Profile {
        self.groups
            .iter()
            .filter(|g| g.conflict)
            .filter_map(|g| Some((g.token.clone(), g.selected.clone()?)))
            .chain(self.files.iter().filter(|f| f.conflict)
                .filter_map(|f| Some((f.token.clone(), f.selected.clone()?))))
            .chain(self.looks.iter().filter_map(|s| Some((s.token.clone(),s.selected.clone()?))))
            .collect()
    }
    // Tokens still bind a click and exported choices to exact releases. Rebind
    // only a saved field decision from this profile's immediately prior state.
    pub fn carry_from(&self, before: &Report) -> Profile {
        let decided: BTreeMap<_,_> = before.groups.iter()
            .filter(|g| g.conflict && g.selected.is_some()).map(|g| (&g.key, g)).collect();
        let mut carried = Profile::new();
        for g in self.groups.iter().filter(|g| g.conflict && g.selected.is_none()) {
            let Some(old) = decided.get(&g.key) else { continue };
            // scan() iterates the BTreeMap of package IDs, never the load order.
            if old.original != g.original || old.offers.len() != g.offers.len()
                || !old.offers.iter().zip(&g.offers).all(|(a,b)| a.owner == b.owner && a.value == b.value) {
                continue;
            }
            if let Some(i) = old.offers.iter().position(|o| Some(&o.sha) == old.selected.as_ref()) {
                carried.insert(g.token.clone(), g.offers[i].sha.clone());
            }
        }
        carried
    }
    pub(super) fn blockers(&self)->Vec<String>{
        self.groups.iter().filter(|g|g.effective.is_none()).map(|g|g.key.clone())
            .chain(self.files.iter().filter(|f|f.selected.is_none()).map(|f|f.key.clone())).collect()
    }
    pub fn ready(&self) -> Result<()> {
        if let Some(g) = self.groups.iter().find(|g| g.effective.is_none()) {
            return Err(format!(
                "Unresolved field {}. Open Mods → Conflicts / Моды → Конфликты",
                g.key
            ));
        }
        if let Some(file) = self.files.iter().find(|f| f.selected.is_none()) {
            return Err(format!("Unresolved resource {}. Open Mods → Conflicts / Моды → Конфликты", file.key));
        }
        Ok(())
    }
    pub fn filter(&self, plan: &mut plan::InstallPlan) -> Result<()> {
        self.ready()?;
        looks::filter(&self.looks,plan)?;
        let mut selected: BTreeSet<_> = self
            .records
            .iter()
            .flat_map(|r| r.sources.values().map(String::as_str))
            .collect();
        for step in &mut plan.steps {
            step.files.retain(|file| {
                !file.path.ends_with(".svsfield.json") || selected.remove(file.path.as_str())
            });
        }
        if let Some(path) = selected.first() {
            return Err(format!("Missing merged contribution: {path}"));
        }
        Ok(())
    }
    pub fn choose(&self, choices: &mut Profile, args: &[OsString]) -> Result<()> {
        let [token, sha] = args else {
            return Err("Expected conflict token and winner SHA-256 or reset".into());
        };
        let key = token.to_str().ok_or("Invalid conflict token")?;
        let valid = if let Some(g) = self.groups.iter().find(|g| g.conflict && key == g.token) {
            g.offers.iter().any(|o| sha.to_str() == Some(&o.sha))
        } else if let Some(slot) = self.looks.iter().find(|s| key == s.token) {
            slot.offers.iter().any(|o|sha.to_str()==Some(&o.sha))
        } else if let Some(f) = self.files.iter().find(|f| f.conflict && key == f.token) {
            f.offers.iter().any(|o| sha.to_str() == Some(&o.sha))
        } else {
            return Err("Conflict changed. Refresh the profile.".into());
        };
        if sha == "reset" {
            choices.remove(key);
        } else if valid {
            choices.insert(key.into(), sha.to_str().unwrap().into());
        } else {
            return Err("Unknown field or resource candidate".into());
        }
        Ok(())
    }
}

pub(super) fn bytes(
    store: &Store,
    sources: &mut [Source],
    sha: &str,
    offset: u64,
    f: &FileEntry,
) -> Result<Vec<u8>> {
    if f.size == 0 || f.size > MAX {
        return Err(format!("Invalid field size: {}", f.path));
    }
    let mut buffer = vec![0; f.size as usize];
    let input = sources.iter_mut().find(|s| s.sha == sha);
    if let Some(src) = input.filter(|s| s.delta.as_ref().is_none_or(|d| d.object == f.sha256)) {
        src.file
            .seek(SeekFrom::Start(if src.delta.is_some() {
                0
            } else {
                offset
            }))
            .map_err(message)?;
        src.file.read_exact(&mut buffer).map_err(message)?;
    } else {
        let mut file = package::plain_file(&store.entry(&format!("objects/{}", f.sha256))?)?;
        if file.metadata().map_err(message)?.len() != f.size {
            return Err(format!("Invalid size: {}", f.path));
        }
        file.read_exact(&mut buffer).map_err(message)?;
    }
    if format!("{:x}", Sha256::digest(&buffer)) != f.sha256 {
        return Err(format!("SHA-256 mismatch: {}", f.path));
    }
    Ok(buffer)
}

pub(super) fn scan(
    store: &Store,
    index: &Index,
    name: &str,
    sources: &mut [Source],
) -> Result<Report> {
    let mut catalog: Option<BTreeMap<String, Stock>> = None;
    let mut groups = BTreeMap::<String, Group>::new();
    for (owner, sha) in &index.profiles[name] {
        let r = &index.packages[sha];
        for (f, offset) in r.manifest.files.iter().zip(&r.offsets) {
            if !f.path.to_ascii_lowercase().ends_with(".svsfield.json") {
                continue;
            }
            let prefix = format!("{PREFIX}{owner}/");
            if !f
                .path
                .strip_prefix(&prefix)
                .is_some_and(|s| !s.contains('/') && s.ends_with(".svsfield.json"))
                || f.kind != "resource"
                || !r
                    .manifest
                    .dependencies
                    .iter()
                    .any(|d| d.id == "local.svs.studio.fields")
            {
                return Err(format!(
                    "Invalid field path or missing adapter dependency: {}",
                    f.path
                ));
            }
            let edit: Edit = serde_json::from_slice(&bytes(store, sources, sha, *offset, f)?)
                .map_err(|e| format!("{}: {e}", f.path))?;
            if catalog.is_none() {
                catalog = Some(
                    serde_json::from_str(include_str!("fields-11797782.json")).map_err(message)?,
                );
            }
            let row = format!("{}/{}", edit.table, edit.record);
            let key = format!("{row}/{}", edit.field);
            let stock = catalog
                .as_ref()
                .unwrap()
                .get(&row)
                .ok_or_else(|| format!("{owner}: unknown record {row}"))?;
            if matches!(edit.table.as_str(), "DbItem" | "DbSkill") {
                if let Some(adapter) = index.profiles[name].get("local.svs.studio.fields") {
                    let version = &index.packages[adapter].manifest.version;
                    if !crate::version::version_matches(version, ">=1.1.0 <2.0.0")? {
                        return Err(
                            "DbItem / DbSkill require StudioFields 1.1.x or newer (1.x)".into()
                        );
                    }
                }
            }
            if edit.format != 1
                || stock.stats.get(&edit.field) != Some(&edit.original)
                || edit.value < 0
                || (matches!(
                    edit.field.as_str(),
                    "param_.hp_" | "hit_count_" | "stock_max_"
                ) && edit.value == 0)
                || (edit.field == "stock_max_" && edit.value > 999)
                || (matches!(edit.field.as_str(), "money_buy_" | "money_sell_")
                    && edit.value > 99999999)
            {
                return Err(format!(
                    "{owner}: invalid field, value or original for {key} (11797782)"
                ));
            }
            let g = groups.entry(key.clone()).or_insert_with(|| Group {
                key,
                ru: stock.ru.clone(),
                en: stock.en.clone(),
                table: edit.table,
                record: edit.record,
                field: edit.field,
                original: edit.original,
                offers: Vec::new(),
                conflict: false,
                token: String::new(),
                selected: None,
                effective: None,
            });
            if g.offers.last().is_some_and(|c| c.owner == *owner) {
                return Err(format!("{owner}: duplicate edit {}", g.key));
            }
            g.offers.push(Candidate {
                owner: owner.clone(),
                version: r.manifest.version.clone(),
                sha: sha.clone(),
                path: f.path.clone(),
                value: edit.value,
            });
        }
    }
    let mut report = Report {generated:settings::generate(store,index,name,sources)?, ..Default::default()};
    report.looks=looks::scan(store,index,name,sources)?;
    let mut records = BTreeMap::new();
    for mut group in groups.into_values() {
        let row = format!("{}/{}", group.table, group.record);
        let stock = &catalog.as_ref().unwrap()[&row];
        let merged = records
            .entry((group.table.clone(), group.record))
            .or_insert_with(|| MergedRecord::new(&group, stock));
        let first = &group.offers[0];
        group.conflict = group.offers.iter().any(|c| c.value != first.value);
        group.token = format!(
            "{:x}",
            Sha256::digest(serde_json::to_vec(&(&group.key, &group.offers)).map_err(message)?)
        );
        let winner = if group.conflict {
            let selected = index.choices.get(name).and_then(|v| v.get(&group.token));
            group.offers.iter().find(|c| Some(&c.sha) == selected)
        } else {
            Some(first)
        };
        if let Some(c) = winner {
            group.effective = Some(c.value);
            group.selected = Some(c.sha.clone());
            merged.sources.insert(group.field.clone(), c.path.clone());
        } else {
            report.unresolved += 1;
        }
        merged
            .effective
            .insert(group.field.clone(), group.effective);
        report.groups.push(group);
    }
    report.records = records.into_values().collect();
    report.files = overlap::groups(index.profiles[name].values()
        .map(|sha| (&index.packages[sha].manifest, sha.as_str())), index.choices.get(name))?;
    report.unresolved += report.files.iter().filter(|f| f.selected.is_none()).count();
    Ok(report)
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Portable {
    format: u32,
    packages: Profile,
    choices: Profile,
}

impl Portable {
    pub fn write(dir: &Path, members: &Profile, report: &Report) -> Result<()> {
        let choices = report.choices();
        if choices.is_empty() {
            return Ok(());
        }
        let doc = Self {
            format: 1,
            packages: members.clone(),
            choices,
        };
        transaction::new_file(
            &dir.join(SIDECAR),
            &serde_json::to_vec_pretty(&doc).map_err(message)?,
        )
    }
    pub fn read(path: &Path, members: &Profile) -> Result<Profile> {
        let file = package::plain_file(path)?;
        if file.metadata().map_err(message)?.len() > 4 * 1024 * 1024 {
            return Err("Choices file too large".into());
        }
        let doc: Self = serde_json::from_reader(file).map_err(message)?;
        if doc.format != 1 || &doc.packages != members {
            return Err("Profile does not match the exported releases".into());
        }
        Ok(doc.choices)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn edition(version: &str, chosen: bool) -> Report {
        let offers = [("a",22),("b",27)].into_iter().map(|(id,value)| Candidate {
            owner: id.into(), version: version.into(), sha: format!("{id}-{version}"),
            path: format!("{id}/{version}.svsfield.json"), value,
        }).collect();
        let group = Group {
            key: "DbCharaPlayer/1/param_.str_".into(), ru: String::new(), en: String::new(),
            table: "DbCharaPlayer".into(), record: 1, field: "param_.str_".into(),
            original: 17, offers, token: version.into(), conflict: true,
            selected: chosen.then(||format!("a-{version}")), effective: chosen.then_some(22),
        };
        Report { groups: vec![group], ..Default::default() }
    }

    #[test]
    fn carry_requires_same_original_key_owners_and_all_values() {
        let old = edition("v1",true);
        let next = edition("v2",false);
        assert_eq!(next.carry_from(&old)["v2"], "a-v2");
        assert!(next.carry_from(&edition("v1",false)).is_empty());
        assert!(edition("v2",true).carry_from(&old).is_empty());
        for change in 0..6 {
            let mut other = edition("v2",false);
            let g = &mut other.groups[0];
            match change {
                0 => g.original += 1,
                1 => g.key.push('x'),
                2 => g.offers[1].owner = "c".into(),
                3 => g.offers[0].value += 1,
                4 => g.offers[1].value += 1,
                _ => { g.offers.pop(); }
            }
            assert!(other.carry_from(&old).is_empty(), "case {change}");
        }
    }
}
