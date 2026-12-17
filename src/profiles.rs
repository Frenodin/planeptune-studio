use crate::{package, plan, transaction};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs, io,
    path::{Path, PathBuf},
};
#[path = "preview.rs"]
mod preview;
#[path = "settings.rs"]
mod settings;

type Result<T> = std::result::Result<T, String>;

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Pinned {
    path: PathBuf,
    sha256: String,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Definition {
    name: String,
    requested: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    plan: Option<Pinned>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    candidate_archives: Option<Vec<String>>,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Definitions {
    format: u32,
    archives: Vec<Pinned>,
    profiles: Vec<Definition>,
}

struct Profile {
    requested: Vec<String>,
    plan: Option<(String, Vec<u8>)>,
    archives: Vec<PathBuf>,
    packages: Vec<package::Package>,
}

struct Catalog {
    sha256: String,
    profiles: BTreeMap<String, Profile>,
    clean: String,
    packages: Vec<package::Package>,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Selection {
    format: u32,
    stand: PathBuf,
    catalog_sha256: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    next_catalog_sha256: Option<String>,
    profile: String,
}

impl Selection {
    fn accepts_catalog(&self, hash: &str) -> bool {
        self.catalog_sha256 == hash || self.next_catalog_sha256.as_deref() == Some(hash)
    }
}

fn read(path: &Path) -> Result<Vec<u8>> {
    if !plan::metadata(path)?.is_file() {
        return Err(format!("expected a file: {}", path.display()));
    }
    fs::read(path).map_err(|e| format!("{}: {e}", path.display()))
}

fn digest(data: &[u8]) -> String {
    format!("{:x}", Sha256::digest(data))
}

fn replace(path: &Path, bytes: &[u8]) -> Result<()> {
    let temp = path.with_extension(format!("{}.new", transaction::id()));
    transaction::new_file(&temp, bytes)?;
    let result = fs::rename(&temp, path).map_err(|e| format!("commit {}: {e}", path.display()));
    if result.is_err() {
        let _ = fs::remove_file(temp);
    }
    result
}

type ArchiveIndex = BTreeMap<String, (PathBuf, package::Package)>;

fn resolve_archives(
    saved: &Value,
    requested: &[String],
    index: &ArchiveIndex,
) -> Result<(Vec<PathBuf>, Vec<package::Package>)> {
    let mut ids = BTreeSet::new();
    let mut paths = Vec::new();
    let mut packages = Vec::new();
    for step in saved["steps"].as_array().ok_or("missing plan steps")? {
        let hash = step["archive_sha256"]
            .as_str()
            .ok_or("missing plan archive hash")?;
        let (path, pkg) = index
            .get(hash)
            .ok_or_else(|| format!("unknown plan archive: {hash}"))?;
        if step["id"].as_str() != Some(&pkg.manifest.id)
            || step["version"].as_str() != Some(&pkg.manifest.version)
            || !ids.insert(&pkg.manifest.id)
        {
            return Err(format!(
                "invalid or duplicate package in plan: {}",
                pkg.manifest.id
            ));
        }
        paths.push(path.clone());
        packages.push(pkg.clone());
    }
    if requested.iter().any(|id| !ids.contains(id)) {
        return Err("requested package missing from plan steps".into());
    }
    Ok((paths, packages))
}

impl Catalog {
    fn open(loc: &transaction::Location) -> Result<Self> {
        Self::from_bytes(loc, &read(&loc.profile.join("profiles.json"))?)
    }

    fn from_bytes(loc: &transaction::Location, bytes: &[u8]) -> Result<Self> {
        let definitions: Definitions = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
        if definitions.format != 1 {
            return Err("unsupported profile catalog format".into());
        }
        let mut index = ArchiveIndex::new();
        let mut versions = BTreeSet::new();
        for item in definitions.archives {
            let path = loc.profile.join(item.path);
            let pkg = package::read_package(&path)?;
            if pkg.archive_sha256 != item.sha256 {
                return Err(format!("archive digest mismatch: {}", path.display()));
            }
            if !versions.insert((pkg.manifest.id.clone(), pkg.manifest.version.clone())) {
                return Err(format!(
                    "duplicate package version: {} {}",
                    pkg.manifest.id, pkg.manifest.version
                ));
            }
            index.insert(item.sha256, (path, pkg));
        }
        let mut profiles = BTreeMap::new();
        let mut clean = None;
        let mut plans = BTreeSet::new();
        for def in definitions.profiles {
            if def.name.trim().is_empty()
                || def.name.chars().any(char::is_control)
                || profiles.contains_key(&def.name)
            {
                return Err(format!("invalid or duplicate profile name: {}", def.name));
            }
            let mut requested = def.requested;
            requested.sort();
            if requested.windows(2).any(|p| p[0] == p[1]) {
                return Err(format!("duplicate requested package: {}", def.name));
            }
            let (plan, archives, packages) = if requested.is_empty() {
                if def.plan.is_some() || def.candidate_archives.is_some() || clean.replace(def.name.clone()).is_some() {
                    return Err("expected one empty profile without a plan".into());
                }
                (None, Vec::new(), Vec::new())
            } else if let Some(hashes) = def.candidate_archives {
                if def.plan.is_some() {
                    return Err(format!("candidate profile also specifies an approved plan: {}", def.name));
                }
                let mut packages = Vec::new();
                let mut ids = BTreeSet::new();
                for hash in &hashes {
                    let (_, pkg) = index.get(hash).ok_or_else(|| format!("unknown candidate archive: {hash}"))?;
                    if !ids.insert(&pkg.manifest.id) {
                        return Err(format!("duplicate candidate package: {}", pkg.manifest.id));
                    }
                    packages.push(pkg.clone());
                }
                if requested.iter().any(|id| !ids.contains(id)) {
                    return Err(format!("requested package missing from candidate archives: {}", def.name));
                }
                (None, Vec::new(), packages)
            } else {
                let pinned = def.plan.ok_or("populated profile needs an approved plan")?;
                let data = read(&loc.profile.join(pinned.path))?;
                if digest(&data) != pinned.sha256 || !plans.insert(pinned.sha256.clone()) {
                    return Err(format!("changed or duplicate plan: {}", def.name));
                }
                let saved: Value = serde_json::from_slice(&data).map_err(|e| e.to_string())?;
                let saved_path = Path::new(saved["stand"].as_str().ok_or("missing plan stand")?);
                if !saved_path.is_absolute()
                    || fs::canonicalize(saved_path).map_err(|e| e.to_string())? != loc.stand
                    || saved["requested"] != json!(requested)
                {
                    return Err(format!("plan differs from profile or stand: {}", def.name));
                }
                let (archives, packages) = resolve_archives(&saved, &requested, &index)?;
                (Some((pinned.sha256, data)), archives, packages)
            };
            profiles.insert(
                def.name,
                Profile {
                    requested,
                    plan,
                    archives,
                    packages,
                },
            );
        }
        Ok(Self {
            sha256: digest(bytes),
            profiles,
            clean: clean.ok_or("missing empty profile")?,
            packages: index.into_values().map(|(_, package)| package).collect(),
        })
    }

    fn observed(&self, loc: &transaction::Location, name: &str) -> Result<Value> {
        let profile = &self.profiles[name];
        let steps = plan::installed(
            &loc.stand,
            &profile.packages,
            &profile.requested,
            &self.packages,
        )?;
        let mut active = Vec::new();
        for step in steps {
            let files: Vec<_> = step
                .files
                .iter()
                .map(|f| json!({"path":f.path,"size":f.size,"sha256":f.sha256}))
                .collect();
            active.push(json!({"id":step.id,"version":step.version,"archive_sha256":step.archive_sha256,"files":files}));
        }
        settings::synchronize(loc, name)?;
        Ok(json!({"profile":name,"active_packages":active, "catalog_sha256":self.sha256}))
    }

    fn selection(&self, loc: &transaction::Location) -> Result<Option<Selection>> {
        let path = loc.profile.join("selection.json");
        match fs::symlink_metadata(&path) {
            Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(e.to_string()),
            Ok(_) => (),
        }
        let state: Selection = serde_json::from_slice(&read(&path)?).map_err(|e| e.to_string())?;
        if state.format != 1
            || !state.accepts_catalog(&self.sha256)
            || state.stand != loc.stand
            || !self.profiles.contains_key(&state.profile)
        {
            return Err("selection is bound to another stand or profile catalog".into());
        }
        Ok(Some(state))
    }

    fn commit(&self, loc: &transaction::Location, name: &str) -> Result<()> {
        self.save_selection(loc, name, None)
    }

    fn save_selection(
        &self,
        loc: &transaction::Location,
        name: &str,
        next: Option<&str>,
    ) -> Result<()> {
        let state = Selection {
            format: 1,
            stand: loc.stand.clone(),
            catalog_sha256: self.sha256.clone(),
            next_catalog_sha256: next.map(str::to_owned),
            profile: name.into(),
        };
        let bytes = serde_json::to_vec_pretty(&state).map_err(|e| e.to_string())?;
        replace(&loc.profile.join("selection.json"), &bytes)
    }

    fn current<'a>(&'a self, loc: &transaction::Location) -> Result<&'a str> {
        self.profile_for_plan(loc.active_plan()?.as_deref())
    }

    fn profile_for_plan<'a>(&'a self, hash: Option<&str>) -> Result<&'a str> {
        let Some(hash) = hash else {
            return Ok(&self.clean);
        };
        self.profiles
            .iter()
            .find(|(_, def)| def.plan.as_ref().is_some_and(|(digest, _)| digest == hash))
            .map(|(name, _)| name.as_str())
            .ok_or_else(|| "installed transaction does not belong to this catalog".into())
    }

    fn activate(&self, loc: &transaction::Location, name: &str) -> Result<Value> {
        let profile = &self.profiles[name];
        let Some((_, data)) = &profile.plan else {
            if !profile.requested.is_empty() {
                return Err(format!("profile {name} has no approved installation plan"));
            }
            return self.observed(loc, name);
        };
        transaction::apply_locked(loc, data, &profile.archives, &profile.packages)?;
        // The global catalog may expose a second owner that the version-specific
        // plan could not see. Undo this publication before restoring the former profile.
        self.observed(loc, name).or_else(|error| {
            transaction::rollback_locked(loc)
                .map_err(|rollback| format!("{error}; undo {name}: {rollback}"))?;
            Err(error)
        })
    }
}

pub fn status(stand: &Path, profiles: &Path) -> Result<Value> {
    let loc = transaction::Location::open(stand, profiles, false)?;
    let catalog = Catalog::open(&loc)?;
    status_locked(&loc, &catalog)
}

fn status_locked(loc: &transaction::Location, catalog: &Catalog) -> Result<Value> {
    let state = catalog
        .selection(loc)?
        .ok_or("no selected profile: use switch")?;
    let current = catalog.current(loc)?;
    let view = catalog.observed(loc, current)?;
    settings::prune(loc, catalog)?;
    // A previous process may have exited after its transaction but before the
    // selection file was published. Only a verified physical state can repair it.
    if state.profile != current || state.next_catalog_sha256.is_some() {
        catalog.commit(loc, current)?;
    }
    Ok(view)
}

pub fn switch(stand: &Path, profiles: &Path, name: &str) -> Result<Value> {
    apply_switch(stand, profiles, name, None)
}

pub fn preview(stand: &Path, profiles: &Path, name: &str) -> Result<Value> {
    let loc = transaction::Location::open_preview(stand, profiles)?;
    preview::report(&loc, &Catalog::open(&loc)?, name)
}

pub fn switch_checked(stand: &Path, profiles: &Path, name: &str, expected: &str) -> Result<Value> {
    apply_switch(stand, profiles, name, Some(expected))
}

fn apply_switch(stand: &Path, profiles: &Path, name: &str, expected: Option<&str>) -> Result<Value> {
    let mut loc = transaction::Location::open_preview(stand, profiles)?;
    let catalog = Catalog::open(&loc)?;
    let plan = preview::report(&loc, &catalog, name)?;
    if let Some(reason) = plan["blocked_reason"].as_str() {
        return Err(reason.to_owned());
    }
    if expected.is_some() && plan["token"].as_str() != expected {
        return Err("profile preview changed; refresh the plan before switching".into());
    }
    loc.lock_for_write()?;
    switch_locked(&loc, &catalog, name)
}

fn switch_locked(loc: &transaction::Location, catalog: &Catalog, name: &str) -> Result<Value> {
    if !catalog.profiles.contains_key(name) {
        return Err(format!("unknown profile: {name}"));
    }
    let selected = catalog.selection(loc)?;
    let current = catalog.current(loc)?;
    if selected.is_none() && current != catalog.clean {
        return Err("installed transaction has no profile selection".into());
    }
    let mut view = catalog.observed(loc, current)?;
    settings::prune(loc, catalog)?;
    if selected
        .as_ref()
        .is_none_or(|s| s.profile != current || s.next_catalog_sha256.is_some())
    {
        catalog.commit(loc, current)?;
    }
    if current != name {
        if current != catalog.clean {
            transaction::rollback_locked(loc)?;
            catalog.observed(loc, &catalog.clean)?;
            catalog.commit(loc, &catalog.clean)?;
        }
        view = match catalog.activate(loc, name) {
            Ok(view) => view,
            Err(error) => {
                if current != catalog.clean {
                    catalog
                        .activate(loc, current)
                        .map_err(|restore| format!("{error}; restore {current}: {restore}"))?;
                    catalog.commit(loc, current)?;
                }
                return Err(error);
            }
        };
        catalog.commit(loc, name)?;
    }
    view["changed"] = json!(selected.is_none() || current != name);
    Ok(view)
}

pub fn remove(stand: &Path, profiles: &Path, id: &str, version: &str) -> Result<Value> {
    let loc = transaction::Location::open(stand, profiles, false)?;
    let path = loc.profile.join("profiles.json");
    let bytes = read(&path)?;
    let catalog = Catalog::from_bytes(&loc, &bytes)?;
    catalog
        .selection(&loc)?
        .ok_or("no selected profile: use switch")?;
    let current = catalog.current(&loc)?;
    catalog.observed(&loc, current)?;
    let target = catalog
        .packages
        .iter()
        .find(|p| p.manifest.id == id && p.manifest.version == version)
        .ok_or_else(|| format!("unknown package version: {id} {version}"))?;

    let mut withdrawn = BTreeSet::new();
    for (name, profile) in &catalog.profiles {
        if profile
            .packages
            .iter()
            .any(|p| p.archive_sha256 == target.archive_sha256)
        {
            if profile.requested.len() != 1 || profile.requested[0] != id {
                return Err(format!(
                    "profile {name} requires {id} {version}; cannot remove it"
                ));
            }
            withdrawn.insert(name.as_str());
        }
    }
    let mut definitions: Definitions = serde_json::from_slice(&bytes).map_err(|e| e.to_string())?;
    definitions
        .archives
        .retain(|a| a.sha256 != target.archive_sha256);
    definitions
        .profiles
        .retain(|p| !withdrawn.contains(p.name.as_str()));
    let updated = serde_json::to_vec_pretty(&definitions).map_err(|e| e.to_string())?;
    let next = Catalog::from_bytes(&loc, &updated)?;

    let deactivate = withdrawn.contains(current);
    let retained = if deactivate {
        transaction::rollback_locked(&loc)?;
        catalog.observed(&loc, &catalog.clean)?;
        catalog.clean.as_str()
    } else {
        current
    };
    let mut view = next.observed(&loc, retained)?;
    // Both files are replaced atomically. During the gap only these two exact
    // catalogs may open the selection. status/switch finalize the matching hash.
    let publish = catalog
        .save_selection(&loc, retained, Some(&next.sha256))
        .and_then(|()| replace(&path, &updated));
    if let Err(error) = publish {
        if deactivate {
            catalog
                .activate(&loc, current)
                .map_err(|restore| format!("{error}; restore {current}: {restore}"))?;
        }
        catalog.commit(&loc, current)?;
        return Err(error);
    }
    next.commit(&loc, retained)?;
    settings::prune(&loc, &next)?;
    view["removed"] = json!({"id": id, "version": version});
    Ok(view)
}

pub fn config(
    stand: &Path,
    profiles: &Path,
    key: &str,
    change: Option<(&str, &str)>,
    all_profiles: bool,
) -> Result<Value> {
    if key != settings::KEY {
        return Err(format!("unknown profile setting: {key}"));
    }
    let assignment = change
        .map(|(name, token)| settings::value(token).map(|v| (name, v)))
        .transpose()?;
    let loc = transaction::Location::open(stand, profiles, false)?;
    let catalog = Catalog::open(&loc)?;
    if let Some((name, _)) = assignment
        && !catalog.profiles.contains_key(name)
    {
        return Err(format!("unknown profile: {name}"));
    }
    status_locked(&loc, &catalog)?;
    let current = catalog.current(&loc)?;
    match assignment {
        Some((name, number)) => settings::set(&loc, current, name, number),
        None if all_profiles => settings::list(&loc, current, &catalog),
        None => settings::get(&loc, current),
    }
}

pub(crate) fn after_rollback(loc: &transaction::Location) -> Result<()> {
    if settings::managed(loc)? {
        status_locked(loc, &Catalog::open(loc)?)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn prepared_catalog_transition_accepts_only_the_two_pinned_hashes() {
        let mut selection = Selection {
            format: 1,
            stand: PathBuf::from("client"),
            catalog_sha256: "old".into(),
            next_catalog_sha256: Some("new".into()),
            profile: "clean".into(),
        };
        assert!(selection.accepts_catalog("old"));
        assert!(selection.accepts_catalog("new"));
        assert!(!selection.accepts_catalog("tampered"));
        selection.catalog_sha256 = "new".into();
        selection.next_catalog_sha256 = None;
        assert!(!selection.accepts_catalog("old"));
        assert!(selection.accepts_catalog("new"));
    }

    #[test]
    fn resolves_only_the_archive_approved_for_each_version() {
        let id = "example.signal-b";
        let mut index = ArchiveIndex::new();
        for (version, hash) in [("1.0.0", "old"), ("2.0.0", "new")] {
            let package = package::Package {
                archive_sha256: hash.into(),
                manifest: package::Manifest {
                    format: 1,
                    id: id.into(),
                    version: version.into(),
                    game_build: "11797782".into(),
                    sdk_api: 1,
                    dependencies: Vec::new(),
                    conflicts: Vec::new(),
                    files: Vec::new(),
                },
            };
            index.insert(hash.into(), (PathBuf::from(hash), package));
        }
        let step = json!({"id": id, "version": "2.0.0", "archive_sha256": "new"});
        let requested = [id.to_owned()];
        let mut saved = json!({"steps": [step.clone()]});
        let (paths, selected) = resolve_archives(&saved, &requested, &index).unwrap();
        assert_eq!(paths, [PathBuf::from("new")]);
        assert_eq!(selected[0].manifest.version, "2.0.0");
        saved["steps"][0]["archive_sha256"] = json!("old");
        assert!(resolve_archives(&saved, &requested, &index).is_err());
        saved["steps"] = json!([step, {"id": id, "version": "1.0.0", "archive_sha256": "old"}]);
        assert!(resolve_archives(&saved, &requested, &index).is_err());
    }
}
