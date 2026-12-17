use crate::owners::svsfix_claims;
use crate::package::{Package, sha256_file};
use crate::version::version_matches;
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    fs, io,
    path::{Path, PathBuf},
};

pub(crate) const BUILD: &str = "11797782";
pub(crate) const SDK_API: u32 = 1;
const PLUGINS: &str = "BepInEx/plugins";
const GAME_FILES: [(&str, &str); 2] = [
    (
        "GameAssembly.dll",
        "2fb1da1daeb8497af41bca4271330a24b8cbfc4a34c5f8cf8e298ce3ff2df3a6",
    ),
    (
        "neptunia-sisters-vs-sisters_Data/il2cpp_data/Metadata/global-metadata.dat",
        "6dbd614ba7cb72ba9c8172ad6a8824aba6d5d082ad2b6c07d264678da9813f09",
    ),
];

#[derive(Debug, Serialize)]
pub struct InstallPlan {
    format: u32,
    mode: &'static str,
    stand: PathBuf,
    game_build: &'static str,
    sdk_api: u32,
    pub(crate) requested: Vec<String>,
    pub(crate) steps: Vec<Step>,
}

#[derive(Debug, Serialize)]
pub(crate) struct Step {
    pub(crate) id: String,
    pub(crate) version: String,
    pub(crate) archive_sha256: String,
    reason: &'static str,
    action: &'static str,
    dependencies: Vec<ResolvedDependency>,
    pub(crate) files: Vec<PlannedFile>,
}

#[derive(Debug, Serialize)]
struct ResolvedDependency {
    id: String,
    requirement: String,
    selected_version: String,
}

#[derive(Debug, Serialize)]
pub(crate) struct PlannedFile {
    pub(crate) path: String,
    pub(crate) size: u64,
    pub(crate) sha256: String,
    pub(crate) action: &'static str,
}

#[derive(Debug, Serialize)]
pub(crate) struct PackageOwner {
    id: String,
    version: String,
}

#[derive(Debug, Serialize)]
pub(crate) struct FileConflict {
    kind: &'static str,
    path: String,
    packages: Vec<PackageOwner>,
}

#[derive(Debug, Serialize)]
pub(crate) struct DependencyIssue {
    kind: &'static str,
    package_id: String,
    package_version: String,
    dependency_id: String,
    required: String,
    found: Option<String>,
}

impl DependencyIssue {
    pub(crate) fn message(&self) -> String {
        let needs = format!("{} needs {} {}", self.package_id, self.dependency_id, self.required);
        match &self.found {
            None => format!("missing dependency: {needs}"),
            Some(found) => format!("dependency version mismatch: {needs}, found {found}"),
        }
    }
}

pub(crate) enum Inspection {
    Ready(InstallPlan),
    Conflicts(Vec<FileConflict>),
    DependencyIssues(Vec<DependencyIssue>),
}

impl FileConflict {
    pub(crate) fn message(&self) -> String {
        let names = self.packages.iter().rev().map(|pkg| pkg.id.as_str()).collect::<Vec<_>>();
        format!("file ownership conflict: {} at {}", names.join(" and "), self.path)
    }
}

fn link(meta: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        meta.file_attributes() & 0x400 != 0
    }
    #[cfg(not(windows))]
    {
        meta.file_type().is_symlink()
    }
}

pub(crate) fn metadata(path: &Path) -> Result<fs::Metadata, String> {
    let meta = fs::symlink_metadata(path).map_err(|e| format!("{}: {e}", path.display()))?;
    if link(&meta) {
        return Err(format!("link or reparse point: {}", path.display()));
    }
    Ok(meta)
}

fn stand_entry(stand: &Path, relative: &str) -> Result<PathBuf, String> {
    let mut path = stand.to_owned();
    for part in relative.split('/') {
        path.push(part);
        metadata(&path)?;
    }
    Ok(path)
}

pub(crate) fn verify_stand(stand: &Path) -> Result<(), String> {
    if !metadata(stand)?.is_dir() {
        return Err(format!("not a stand directory: {}", stand.display()));
    }
    for name in [".svs-audit-clone", ".svs-test-stand"] {
        let path = stand_entry(stand, name)?;
        if !path.is_file() {
            return Err(format!("invalid test stand marker: {name}"));
        }
    }
    let build = fs::read_to_string(stand.join(".svs-audit-clone")).map_err(|e| e.to_string())?;
    if build.trim() != BUILD {
        return Err(format!("unsupported stand build: {}", build.trim()));
    }
    for (name, expected) in GAME_FILES {
        let path = stand_entry(stand, name)?;
        if !path.is_file() || sha256_file(&path)? != expected {
            return Err(format!(
                "game build fingerprint mismatch: {name} (expected {expected})"
            ));
        }
    }
    Ok(())
}

fn fs_error(path: &Path, error: io::Error) -> String {
    format!("{}: {error}", path.display())
}

pub(crate) fn stand_svsfix_claims(stand: &Path) -> Result<BTreeMap<String, String>, String> {
    let receipt = stand.join(".svsfix-install.json");
    match fs::symlink_metadata(&receipt) {
        Ok(_) => svsfix_claims(&receipt),
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(BTreeMap::new()),
        Err(error) => Err(fs_error(&receipt, error)),
    }
}

// Both sides name files. A file also cannot become the directory of a
// claimed file, or be created underneath a temporarily missing owned file.
pub(crate) fn svsfix_conflict<'a>(
    claims: &'a BTreeMap<String, String>,
    key: &str,
) -> Option<&'a str> {
    if claims.is_empty() {
        return None;
    }
    let mut path = key;
    loop {
        if let Some(claim) = claims.get(path) {
            return Some(claim);
        }
        match path.rsplit_once('/') {
            Some((parent, _)) => path = parent,
            None => break,
        }
    }
    let child_prefix = format!("{key}/");
    claims
        .range(child_prefix.clone()..)
        .next()
        .filter(|(path, _)| path.starts_with(&child_prefix))
        .map(|(_, claim)| claim.as_str())
}

// Keep the physical path for reading a case-insensitive match. All package
// destination comparisons use Windows filename semantics on every host.
#[derive(Default)]
pub(crate) struct Inventory {
    dirs: BTreeSet<String>,
    files: BTreeMap<String, InventoryFile>,
    dlls: BTreeMap<String, Vec<String>>,
    svsfix: BTreeMap<String, String>,
}

enum InventoryFile {
    Live(PathBuf),
    Verified { size: u64, sha256: String },
}

impl InventoryFile {
    fn matches(&self, size: u64, sha256: &str) -> Result<bool, String> {
        match self {
            Self::Live(path) => Ok(metadata(path)?.len() == size && sha256_file(path)? == sha256),
            Self::Verified {
                size: actual_size,
                sha256: actual_hash,
            } => Ok(*actual_size == size && actual_hash == sha256),
        }
    }
}

impl Inventory {
    pub(crate) fn matches_file(&self, path: &str, file: &crate::package::FileEntry) -> Result<bool, String> {
        match self.files.get(&path.to_lowercase()) {
            Some(entry) => entry.matches(file.size, &file.sha256),
            None => Ok(false),
        }
    }

    pub(crate) fn modules(&self, root: &Path) -> Vec<String> {
        self.files.iter().filter_map(|(key, entry)| {
            if !key.ends_with(".dll") && !key.ends_with(".dll.disabled") { return None; }
            if let InventoryFile::Live(path) = entry {
                return Some(path.strip_prefix(root).ok()?.to_str()?.replace('\\', "/"));
            }
            None
        }).collect()
    }

    fn insert_file(&mut self, key: String, file: InventoryFile) {
        if let Some(name) = dll_name(&key) {
            self.dlls.entry(name.into()).or_default().push(key.clone());
        }
        self.files.insert(key, file);
    }

    pub(crate) fn from_backup(stand: &Path, base: &crate::backup::Backup) -> Result<Self, String> {
        let mut inventory = Self {
            dirs: base.dirs.iter().map(|dir| dir.to_lowercase()).collect(),
            files: BTreeMap::new(),
            dlls: BTreeMap::new(),
            svsfix: stand_svsfix_claims(stand)?,
        };
        for file in &base.files {
            inventory.insert_file(
                file.path.to_lowercase(),
                InventoryFile::Verified {
                    size: file.size,
                    sha256: file.sha256.clone(),
                },
            );
        }
        Ok(inventory)
    }

    pub(crate) fn project(&mut self, steps: &[Step]) {
        for file in steps
            .iter()
            .flat_map(|step| &step.files)
            .filter(|f| f.action == "create")
        {
            let key = file.path.to_lowercase();
            for (end, _) in key.match_indices('/') {
                self.dirs.insert(key[..end].to_owned());
            }
            self.insert_file(
                key,
                InventoryFile::Verified {
                    size: file.size,
                    sha256: file.sha256.clone(),
                },
            );
        }
    }

    pub(crate) fn scan(stand: &Path) -> Result<Self, String> {
        let root = stand_entry(stand, PLUGINS)?;
        let mut inventory = Self {
            dirs: BTreeSet::new(),
            files: BTreeMap::new(),
            dlls: BTreeMap::new(),
            svsfix: stand_svsfix_claims(stand)?,
        };
        let mut pending = vec![root];
        while let Some(dir) = pending.pop() {
            for entry in fs::read_dir(&dir).map_err(|e| fs_error(&dir, e))? {
                let path = entry.map_err(|e| fs_error(&dir, e))?.path();
                let key = path
                    .strip_prefix(stand)
                    .map_err(|e| e.to_string())?
                    .to_str()
                    .ok_or("non-Unicode plugin path")?
                    .replace('\\', "/")
                    .to_lowercase();
                if inventory.dirs.contains(&key) || inventory.files.contains_key(&key) {
                    return Err(format!("ambiguous case-insensitive path in stand: {key}"));
                }
                let meta = metadata(&path)?;
                if meta.is_dir() {
                    inventory.dirs.insert(key);
                    pending.push(path);
                } else if meta.is_file() {
                    inventory.insert_file(key, InventoryFile::Live(path));
                } else {
                    return Err(format!("unsupported plugin entry: {}", path.display()));
                }
            }
        }
        Ok(inventory)
    }

    fn exact_package(&self, pkg: &Package) -> Result<bool, String> {
        for file in &pkg.manifest.files {
            let key = file.path.to_lowercase();
            if svsfix_conflict(&self.svsfix, &key).is_some() {
                return Ok(false);
            }
            let Some(entry) = self.files.get(&key) else {
                return Ok(false);
            };
            if !entry.matches(file.size, &file.sha256)? {
                return Ok(false);
            }
        }
        Ok(!pkg.manifest.files.is_empty())
    }
}

fn dll_name(path: &str) -> Option<&str> {
    path.rsplit('/')
        .next()
        .filter(|name| name.ends_with(".dll"))
}

type Catalog<'a> = BTreeMap<String, &'a Package>;

fn dependencies<'a>(
    id: &str,
    catalog: &Catalog<'a>,
    open: &mut Vec<String>,
    done: &mut BTreeSet<String>,
    ordered: &mut Vec<&'a Package>,
    issues: &mut Vec<DependencyIssue>,
) -> Result<(), String> {
    if done.contains(id) {
        return Ok(());
    }
    if let Some(start) = open.iter().position(|node| node == id) {
        return Err(format!(
            "dependency cycle: {} -> {id}",
            open[start..].join(" -> ")
        ));
    }
    let pkg = *catalog
        .get(id)
        .ok_or_else(|| format!("no verified package provided for {id}"))?;
    let manifest = &pkg.manifest;
    if manifest.game_build != BUILD || manifest.sdk_api != SDK_API {
        return Err(format!(
            "incompatible {id}: build {}, SDK API {}; stand {BUILD}, SDK API {SDK_API}",
            manifest.game_build, manifest.sdk_api
        ));
    }
    open.push(id.into());
    let mut requires: Vec<_> = manifest.dependencies.iter().collect();
    requires.sort_by_key(|r| &r.id);
    for req in requires {
        let found = catalog.get(&req.id).map(|p| p.manifest.version.as_str());
        if let Some(version) = found
            && version_matches(version, &req.version)?
        {
            dependencies(&req.id, catalog, open, done, ordered, issues)?;
        } else {
            issues.push(DependencyIssue {
                kind: if found.is_some() { "incompatible" } else { "missing" },
                package_id: manifest.id.clone(),
                package_version: manifest.version.clone(),
                dependency_id: req.id.clone(),
                required: req.version.clone(),
                found: found.map(str::to_owned),
            });
        }
    }
    open.pop();
    done.insert(id.into());
    ordered.push(pkg);
    Ok(())
}

pub fn create(
    stand: &Path,
    packages: &[Package],
    requested: &[String],
) -> Result<InstallPlan, String> {
    verify_stand(stand)?;
    let inventory = Inventory::scan(stand)?;
    build_plan(stand, &inventory, packages, requested)
}

/// Enumerate what is active from this catalog. Reject partial remnants or a
/// second DLL at another path before reporting a clean or selected profile.
pub(crate) fn installed(
    stand: &Path,
    packages: &[Package],
    requested: &[String],
    all_versions: &[Package],
) -> Result<Vec<Step>, String> {
    let inventory = Inventory::scan(stand)?;
    installed_on(stand, &inventory, packages, requested, all_versions)
}

pub(crate) fn installed_on(
    stand: &Path,
    inventory: &Inventory,
    packages: &[Package],
    requested: &[String],
    all_versions: &[Package],
) -> Result<Vec<Step>, String> {
    let steps = if requested.is_empty() {
        Vec::new()
    } else {
        build_plan(stand, inventory, packages, requested)?.steps
    };
    let mut paths = BTreeSet::new();
    for step in &steps {
        for file in &step.files {
            if file.action != "present" {
                return Err(format!("missing installed file: {}", file.path));
            }
            paths.insert(file.path.to_lowercase());
        }
    }
    for pkg in all_versions {
        if !steps.is_empty()
            && !steps.iter().any(|step| step.id == pkg.manifest.id)
            && inventory.exact_package(pkg)?
        {
            return Err(format!(
                "unselected package is installed: {}",
                pkg.manifest.id
            ));
        }
        for file in &pkg.manifest.files {
            let key = file.path.to_lowercase();
            if !paths.contains(&key)
                && svsfix_conflict(&inventory.svsfix, &key).is_none()
                && (inventory.files.contains_key(&key) || inventory.dirs.contains(&key))
            {
                return Err(format!(
                    "inactive package path still present: {}",
                    file.path
                ));
            }
            if let Some(found) = dll_name(&key).and_then(|name| inventory.dlls.get(name)) {
                if let Some(path) = found
                    .iter()
                    .find(|p| !paths.contains(*p) && !inventory.svsfix.contains_key(*p))
                {
                    return Err(format!("unmanaged copy of catalog DLL: {path}"));
                }
            }
        }
    }
    Ok(steps)
}

pub(crate) fn build_plan(
    stand: &Path,
    inventory: &Inventory,
    packages: &[Package],
    requested: &[String],
) -> Result<InstallPlan, String> {
    ready(inspect(stand, inventory, packages, requested)?)
}

pub(crate) fn priority_plan(
    stand: &Path, inventory: &Inventory, packages: &[Package], priority: &[String],
) -> Result<InstallPlan, String> {
    ready(inspect_impl(stand, inventory, packages, priority, true)?)
}

fn ready(result: Inspection) -> Result<InstallPlan, String> {
    match result {
        Inspection::Ready(plan) => Ok(plan),
        Inspection::Conflicts(conflicts) => Err(conflicts[0].message()),
        Inspection::DependencyIssues(issues) => Err(issues[0].message()),
    }
}

pub(crate) fn inspect(
    stand: &Path,
    inventory: &Inventory,
    packages: &[Package],
    requested: &[String],
) -> Result<Inspection, String> {
    inspect_impl(stand, inventory, packages, requested, false)
}

fn inspect_impl(
    stand: &Path, inventory: &Inventory, packages: &[Package],
    requested: &[String], preserve_order: bool,
) -> Result<Inspection, String> {
    let mut catalog = Catalog::new();
    for pkg in packages {
        if catalog.insert(pkg.manifest.id.clone(), pkg).is_some() {
            return Err(format!("duplicate package ID: {}", pkg.manifest.id));
        }
    }
    let roots: BTreeSet<String> = requested.iter().cloned().collect();
    if roots.is_empty() || roots.len() != requested.len() {
        return Err("provide a nonempty list of unique requested package IDs".into());
    }
    let mut selected = BTreeSet::new();
    let mut ordered = Vec::new();
    let mut issues = Vec::new();
    let order = if preserve_order { requested.to_vec() } else { roots.iter().cloned().collect() };
    for root in &order {
        dependencies(root, &catalog, &mut Vec::new(), &mut selected, &mut ordered, &mut issues)?;
    }
    if !issues.is_empty() {
        return Ok(Inspection::DependencyIssues(issues));
    }
    let mut active = selected.clone();
    for (id, pkg) in &catalog {
        if !selected.contains(id) && inventory.exact_package(pkg)? {
            active.insert(id.clone());
        }
    }
    for id in &active {
        for conflict in &catalog[id].manifest.conflicts {
            if active.contains(&conflict.id)
                && version_matches(&catalog[&conflict.id].manifest.version, &conflict.version)?
            {
                return Err(format!(
                    "declared conflict: {id} with {} {}",
                    conflict.id, conflict.version
                ));
            }
        }
    }

    // Collect every owner of a Windows destination before checking DLL aliases.
    // The same index controls both plan refusal and the conflict rows shown by the GUI.
    let mut owners: BTreeMap<String, (&str, Vec<&Package>)> = BTreeMap::new();
    for id in &active {
        let pkg = catalog[id];
        for file in &pkg.manifest.files {
            owners.entry(file.path.to_lowercase()).or_insert_with(|| (&file.path, Vec::new())).1.push(pkg);
        }
    }
    let conflicts: Vec<_> = owners.values().filter(|(_, packages)| packages.len() > 1)
        .map(|(path, packages)| FileConflict {
            kind: "file_path",
            path: (*path).to_owned(),
            packages: packages.iter().map(|p| PackageOwner { id: p.manifest.id.clone(), version: p.manifest.version.clone() }).collect(),
        }).collect();
    if !conflicts.is_empty() {
        return Ok(Inspection::Conflicts(conflicts));
    }

    let mut planned_dirs = BTreeSet::new();
    let mut dll_owners = BTreeMap::new();
    for id in &active {
        for file in &catalog[id].manifest.files {
            let key = file.path.to_lowercase();
            if let Some(claim) = svsfix_conflict(&inventory.svsfix, &key) {
                return Err(format!(
                    "file ownership conflict: {id} and local.svsfix at {claim} (package path: {})",
                    file.path
                ));
            }
            for (end, _) in key.match_indices('/') {
                planned_dirs.insert(key[..end].to_owned());
            }
            if let Some(name) = dll_name(&key) {
                if let Some(other) = dll_owners.insert(name.to_owned(), key.clone()) {
                    return Err(format!("duplicate plugin filename: {key} and {other}"));
                }
                if let Some(existing) = inventory.dlls.get(name) {
                    if let Some(other) = existing.iter().find(|other| **other != key) {
                        return Err(format!(
                            "plugin already exists at another path: {key} and {other}"
                        ));
                    }
                }
            }
        }
    }
    for dir in planned_dirs {
        if owners.contains_key(&dir) || inventory.files.contains_key(&dir) {
            return Err(format!("file blocks destination directory: {dir}"));
        }
    }
    let mut steps = Vec::new();
    for pkg in ordered {
        let manifest = &pkg.manifest;
        let mut files = Vec::new();
        let mut present = 0;
        let mut declared: Vec<_> = manifest.files.iter().collect();
        declared.sort_by_key(|f| f.path.to_lowercase());
        for file in declared {
            let key = file.path.to_lowercase();
            if inventory.dirs.contains(&key) {
                return Err(format!(
                    "directory occupies destination file: {}",
                    file.path
                ));
            }
            let action = if let Some(existing) = inventory.files.get(&key) {
                if !existing.matches(file.size, &file.sha256)? {
                    return Err(format!("destination content conflict: {}", file.path));
                }
                present += 1;
                "present"
            } else {
                "create"
            };
            files.push(PlannedFile {
                path: file.path.clone(),
                size: file.size,
                sha256: file.sha256.clone(),
                action,
            });
        }
        let mut required: Vec<_> = manifest
            .dependencies
            .iter()
            .map(|r| ResolvedDependency {
                id: r.id.clone(),
                requirement: r.version.clone(),
                selected_version: catalog[&r.id].manifest.version.clone(),
            })
            .collect();
        required.sort_by(|a, b| a.id.cmp(&b.id));
        steps.push(Step {
            id: manifest.id.clone(),
            version: manifest.version.clone(),
            archive_sha256: pkg.archive_sha256.clone(),
            reason: if roots.contains(&manifest.id) {
                "requested"
            } else {
                "dependency"
            },
            action: if present == 0 {
                "install"
            } else if present == files.len() {
                "present"
            } else {
                "complete"
            },
            dependencies: required,
            files,
        });
    }
    Ok(Inspection::Ready(InstallPlan {
        format: 1,
        mode: "dry-run",
        stand: std::path::absolute(stand).map_err(|e| e.to_string())?,
        game_build: BUILD,
        sdk_api: SDK_API,
        requested: order,
        steps,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::package::{FileEntry, Manifest, Requirement};

    fn empty() -> Inventory {
        Inventory {
            dirs: BTreeSet::new(),
            files: BTreeMap::new(),
            dlls: BTreeMap::new(),
            svsfix: BTreeMap::new(),
        }
    }

    fn needs(id: &str) -> Requirement {
        Requirement {
            id: id.into(),
            version: ">=1.0.0 <2.0.0".into(),
        }
    }

    fn package(id: &str, dependency: Option<&str>) -> Package {
        Package {
            archive_sha256: "a".repeat(64),
            manifest: Manifest {
                format: 1,
                id: id.into(),
                version: "1.0.0".into(),
                game_build: BUILD.into(),
                sdk_api: SDK_API,
                dependencies: dependency.into_iter().map(needs).collect(),
                conflicts: Vec::new(),
                files: vec![FileEntry {
                    path: format!("BepInEx/plugins/{id}/main-{id}.dll"),
                    size: 2,
                    sha256: "b".repeat(64),
                    kind: "plugin".into(),
                }],
            },
        }
    }

    fn plan(inventory: &Inventory, packages: &[Package], id: &str) -> Result<InstallPlan, String> {
        build_plan(Path::new("."), inventory, packages, &[id.into()])
    }

    #[test]
    fn orders_transitive_dependencies_and_ignores_unused_candidates() {
        let pkgs = [
            package("voices", Some("dialogues")),
            package("unused", None),
            package("core", None),
            package("dialogues", Some("core")),
        ];
        let result = plan(&empty(), &pkgs, "voices").unwrap();
        let names: Vec<_> = result.steps.iter().map(|s| s.id.as_str()).collect();
        assert_eq!(names, ["core", "dialogues", "voices"]);
        assert_eq!(result.steps[0].reason, "dependency");
        assert_eq!(result.steps[2].reason, "requested");
    }

    #[test]
    fn reports_unmet_requirements_once_per_reachable_edge() {
        let first = package("first", Some("consumer"));
        let second = package("second", Some("consumer"));
        let mut consumer = package("consumer", Some("absent"));
        consumer.manifest.version = "1.5.0".into();
        consumer.manifest.dependencies.push(needs("provider"));
        let mut provider = package("provider", Some("unreachable"));
        provider.manifest.version = "2.0.0".into();
        let unused = package("unused", Some("also-unreachable"));
        let roots = ["second".into(), "first".into()];
        let packages = [first, second, consumer, provider, unused];
        let result = inspect(Path::new("."), &empty(), &packages, &roots).unwrap();
        let Inspection::DependencyIssues(issues) = result else {
            panic!("expected missing and incompatible requirements");
        };
        assert_eq!(issues[0].message(), "missing dependency: consumer needs absent >=1.0.0 <2.0.0");
        assert_eq!(issues[1].message(), "dependency version mismatch: consumer needs provider >=1.0.0 <2.0.0, found 2.0.0");
        assert_eq!(serde_json::to_value(issues).unwrap(), serde_json::json!([
            {"kind":"missing","package_id":"consumer","package_version":"1.5.0",
             "dependency_id":"absent","required":">=1.0.0 <2.0.0","found":null},
            {"kind":"incompatible","package_id":"consumer","package_version":"1.5.0",
             "dependency_id":"provider","required":">=1.0.0 <2.0.0","found":"2.0.0"}
        ]));
    }

    #[test]
    fn rejects_missing_versions_cycles_and_duplicate_ids() {
        let mut a = package("a", Some("b"));
        let mut b = package("b", Some("a"));
        assert!(
            plan(&empty(), &[a.clone()], "a")
                .unwrap_err()
                .contains("missing dependency")
        );
        assert!(
            plan(&empty(), &[a.clone(), b.clone()], "a")
                .unwrap_err()
                .contains("cycle")
        );
        assert!(
            plan(&empty(), &[b.clone(), b.clone()], "b")
                .unwrap_err()
                .contains("duplicate package ID")
        );
        b.manifest.version = "2.0.0".into();
        assert!(
            plan(&empty(), &[a.clone(), b], "a")
                .unwrap_err()
                .contains("version mismatch")
        );
        a.manifest.sdk_api = 2;
        assert!(
            plan(&empty(), &[a], "a")
                .unwrap_err()
                .contains("incompatible")
        );
    }

    #[test]
    fn rejects_colliding_paths_aliases_and_dll_copies() {
        let a = package("a", Some("b"));
        let mut b = package("b", None);
        b.manifest.files[0].path = a.manifest.files[0].path.to_uppercase();
        assert!(
            plan(&empty(), &[a.clone(), b.clone()], "a")
                .unwrap_err()
                .contains("ownership")
        );
        b.manifest.files[0].path = "BepInEx/plugins/b/main-a.dll".into();
        assert!(
            plan(&empty(), &[a.clone(), b.clone()], "a")
                .unwrap_err()
                .contains("duplicate plugin")
        );
        b.manifest.files[0].path = format!("{}/data", a.manifest.files[0].path);
        assert!(
            plan(&empty(), &[a.clone(), b], "a")
                .unwrap_err()
                .contains("blocks destination")
        );
        let known = package("b", None);
        let mut stand = empty();
        stand.dlls.insert(
            "main-b.dll".into(),
            vec!["bepinex/plugins/else/main-b.dll".into()],
        );
        assert!(
            plan(&stand, &[known], "b")
                .unwrap_err()
                .contains("another path")
        );
    }

    #[test]
    fn groups_conflicts_by_windows_path_and_includes_transitive_owners() {
        let a = package("root", Some("middle"));
        let mut b = package("middle", Some("leaf"));
        let mut c = package("leaf", None);
        c.manifest.version = "1.5.0".into();
        let unused = package("unused", None);
        b.manifest.files[0].path = a.manifest.files[0].path.to_ascii_uppercase();
        c.manifest.files[0].path = a.manifest.files[0].path.clone();
        for pkg in [&mut b, &mut c] {
            let mut additional = pkg.manifest.files[0].clone();
            additional.path = "BepInEx/plugins/shared/data.json".into();
            pkg.manifest.files.push(additional);
        }
        let pkgs = [c, unused, a, b];
        let Inspection::Conflicts(rows) = inspect(Path::new("."), &empty(), &pkgs, &["root".into()]).unwrap() else {
            panic!("expected shared destinations");
        };
        assert_eq!(rows.len(), 2);
        assert_eq!(rows[0].path, "BepInEx/plugins/root/main-root.dll");
        assert_eq!(rows[0].packages.iter().map(|p| (p.id.as_str(), p.version.as_str())).collect::<Vec<_>>(),
            [("leaf","1.5.0"),("middle","1.0.0"),("root","1.0.0")]);
        assert_eq!(rows[1].path, "BepInEx/plugins/shared/data.json");
        assert_eq!(rows[1].message(), "file ownership conflict: middle and leaf at BepInEx/plugins/shared/data.json");
    }

    #[test]
    fn svsfix_claim_prevents_adoption_or_creation_and_does_not_activate_a_candidate() {
        let mut candidate = package("demo", None);
        let file = &mut candidate.manifest.files[0];
        file.path = "BepInEx/plugins/SvsFix.dll".into();
        let source = Path::new(env!("CARGO_MANIFEST_DIR")).join("src/plan.rs");
        file.size = fs::metadata(&source).unwrap().len();
        file.sha256 = sha256_file(&source).unwrap();
        let key = file.path.to_lowercase();
        let mut stand = empty();
        stand.svsfix.insert(key.clone(), file.path.clone());
        for existing in [false, true] {
            if existing {
                stand
                    .files
                    .insert(key.clone(), InventoryFile::Live(source.clone()));
            }
            let error = plan(&stand, std::slice::from_ref(&candidate), "demo").unwrap_err();
            assert!(error.contains("demo and local.svsfix at BepInEx/plugins/SvsFix.dll"));
            assert!(!stand.exact_package(&candidate).unwrap());
        }
        let mut allowed = package("allowed", None);
        allowed.manifest.conflicts.push(needs("demo"));
        let result = plan(&stand, &[allowed, candidate], "allowed").unwrap();
        assert_eq!(result.steps.len(), 1);
        assert_eq!(result.steps[0].id, "allowed");
        assert!(svsfix_conflict(&stand.svsfix, "bepinex/plugins").is_some());
        assert!(svsfix_conflict(&stand.svsfix, "bepinex/plugins/svsfix.dll/data").is_some());
        assert!(svsfix_conflict(&stand.svsfix, "bepinex/plugins/svsfix.dllx").is_none());
    }

    #[test]
    fn matches_installed_bytes_and_honors_installed_candidate_conflicts() {
        let file = Path::new(env!("CARGO_MANIFEST_DIR")).join("src/plan.rs");
        let mut installed = package("b", None);
        installed.manifest.files[0].size = fs::metadata(&file).unwrap().len();
        installed.manifest.files[0].sha256 = sha256_file(&file).unwrap();
        let mut stand = empty();
        stand.files.insert(
            installed.manifest.files[0].path.to_lowercase(),
            InventoryFile::Live(file),
        );
        let ok = plan(&stand, &[installed.clone()], "b").unwrap();
        assert_eq!(ok.steps[0].action, "present");
        assert_eq!(ok.steps[0].files[0].action, "present");
        let mut fresh = package("a", None);
        fresh.manifest.conflicts.push(needs("b"));
        assert!(
            plan(&stand, &[fresh, installed.clone()], "a")
                .unwrap_err()
                .contains("declared conflict")
        );
        installed.manifest.files[0].sha256 = "0".repeat(64);
        assert!(
            plan(&stand, &[installed], "b")
                .unwrap_err()
                .contains("destination content conflict")
        );
    }

    #[test]
    fn preview_keeps_baseline_files_and_validates_projected_catalog_owners() {
        let kept = package("kept", None);
        let mut archive = package("new", None);
        archive.manifest.files.extend(kept.manifest.files.clone());
        let file = &kept.manifest.files[0];
        let base = crate::backup::Backup {
            format: 1,
            root: PLUGINS.into(),
            dirs: vec![PLUGINS.into()],
            files: vec![crate::backup::FileRecord {
                path: file.path.clone(),
                size: file.size,
                sha256: file.sha256.clone(),
            }],
            targets: vec![],
        };
        let root = Path::new(env!("CARGO_MANIFEST_DIR"));
        let mut inventory = Inventory::from_backup(root, &base).unwrap();
        let only_new = std::slice::from_ref(&archive);
        let fresh = plan(&inventory, only_new, "new").unwrap();
        let actions: Vec<_> = fresh.steps[0].files.iter().map(|f| f.action).collect();
        assert_eq!(actions, ["present", "create"]);
        inventory.project(&fresh.steps);
        let wanted = ["new".to_owned()];
        assert!(installed_on(root, &inventory, only_new, &wanted, only_new).is_ok());
        let shadows = [archive.clone(), kept];
        let error = installed_on(root, &inventory, only_new, &wanted, &shadows).unwrap_err();
        assert!(error.contains("unselected package is installed"));
    }
}
