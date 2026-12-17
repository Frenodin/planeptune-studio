//! Portable v1 packages share immutable payloads across every editor profile.
//! Keep just the bytes between ZIP payloads to allow byte-identical offline export.
use crate::{
    backup,
    package::{self, FileEntry, Manifest, Package},
    plan, transaction,
    version::version_matches,
};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    ffi::OsString,
    fs::{self, File},
    io::{self, Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
};

mod archive;
mod disk;
mod delta;
mod fields;
mod looks;
mod overlap;
mod update;
mod mods;
mod stand;
mod cleanup;
mod snapshots;
mod impact;
mod saves;
mod settings;
mod dependencies;
mod queue;
mod trust;
mod relocate;
mod support;
mod reservations;
pub const USAGE: &str = "svs-mod-manager library ids --library DIRECTORY < REQUEST.json\nsvs-mod-manager library support --library DIRECTORY\nsvs-mod-manager library relocate --library DIRECTORY --target NEW_DIRECTORY [--stand EDITOR_CLIENT] [--cancel-stdin [--hold]]\nsvs-mod-manager library trust --library DIRECTORY [--profile NAME] SHA256 show|allow|block [--expect TOKEN]\nsvs-mod-manager library diagnose --library DIRECTORY --stand EDITOR_CLIENT [--profile NAME] --expect APPROVAL auto|steps|guided\nsvs-mod-manager library queue --library DIRECTORY [--profile NAME] list|add FILE.svsmod ...|check KEY|pause KEY|retry KEY|fail KEY MESSAGE|remove KEY|clear\nsvs-mod-manager library preview|import --library DIRECTORY --profile NAME --job KEY [--expect PREVIEW] FILE.svsmod\nsvs-mod-manager library add|preview --library DIRECTORY [--profile NAME] [--explain | --solution TOKEN] SHA256_OR_PACKAGES...\nsvs-mod-manager library import --library DIRECTORY [--profile NAME] --solution TOKEN --expect PREVIEW ARCHIVE...\nsvs-mod-manager library mod-settings --library DIRECTORY [--profile NAME] SHA256 show|set KEY=VALUE ... --expect TOKEN|reset --expect TOKEN\nsvs-mod-manager library saves --library DIRECTORY [--profile NAME] bind KEY --expect TOKEN|unbind --expect TOKEN|test-seed --output NEW_DIRECTORY|list|backup --slot FILE.sav [--expect SLOT_SHA256]|restore KEY --output NEW_DIRECTORY|pin KEY NAME\nsvs-mod-manager library impact --library DIRECTORY [--profile NAME] [--slot FILE.sav] disable|remove SHA256\nsvs-mod-manager library mod-list --library DIRECTORY [--profile NAME] export SNAPSHOT --output NEW.svslist.json|check FILE.svslist.json\nsvs-mod-manager library snapshot --library DIRECTORY [--profile NAME] list|save NAME|diff [FROM] TO|restore NAME --expect TOKEN|delete NAME --expect TOKEN\nsvs-mod-manager library delta --library DIRECTORY --output FILE.svsdelta BASE_SHA256 TARGET_SHA256\nsvs-mod-manager library cleanup-preview|cleanup --library DIRECTORY --stand EDITOR_CLIENT [--expect PREVIEW] cache|history|unused|orphans ...\nsvs-mod-manager library status|create|preserve|select|preview|import|add|disable|remove|verify|audit|export|export-set --library DIRECTORY [--profile NAME] [--expect PREVIEW] [--output NEW_DIRECTORY] [ARCHIVE... or CACHED_ARCHIVE_SHA256]\nsvs-mod-manager library list|move --library DIRECTORY [--profile NAME] [--target DIRECTORY or SOURCE_SHA256 TARGET_SHA256]\nsvs-mod-manager library stand-status|apply-preview|apply|rollback-preview|rollback|recover --library DIRECTORY --stand EDITOR_CLIENT [--profile NAME] [--expect TRANSACTION] [--decision TOKEN:KR...]\nsvs-mod-manager library preview-file|update-file --library DIRECTORY [--profile NAME] [--expect PREVIEW] ACTIVE_SHA256 NEW_VERSION PACKAGE_PATH REPLACEMENT_FILE\nsvs-mod-manager library resolve-field --library DIRECTORY [--profile NAME] CONFLICT_TOKEN WINNER_SHA256|reset";
type Result<T> = std::result::Result<T, String>;
type Profile = BTreeMap<String, String>; // package ID -> archive SHA-256
fn message(e: impl std::fmt::Display) -> String {
    e.to_string()
}
fn digest_ok(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
}
fn profile_name(s: &str) -> Result<()> {
    if s.trim() != s || s.is_empty() || s.chars().count() > 80 || s.chars().any(char::is_control) {
        return Err("Invalid profile name (use 1–80 printable characters)".into());
    }
    Ok(())
}
#[derive(Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Record {
    manifest: Manifest,
    offsets: Vec<u64>, // in manifest order
    archive_bytes: u64,
}
impl Record {
    fn segments(&self) -> Result<Vec<(u64, &FileEntry)>> {
        if self.offsets.len() != self.manifest.files.len() {
            return Err("Invalid library ZIP layout".into());
        }
        let mut spans: Vec<_> = self
            .offsets
            .iter()
            .copied()
            .zip(&self.manifest.files)
            .collect();
        spans.sort_by_key(|(start, f)| (*start, f.size));
        let mut end = 0;
        for &(start, f) in &spans {
            end = start
                .checked_add(f.size)
                .filter(|n| start >= end && *n <= self.archive_bytes)
                .ok_or("Overlapping or invalid ZIP spans")?;
        }
        Ok(spans)
    }
    fn preview_sha(&self) -> Option<&str> {
        self.manifest.files.iter().filter_map(|file| {
            let path = file.path.to_ascii_lowercase();
            let name = path.rsplit('/').next()?;
            let rank = match name {
                "preview.png" | "icon.png" | "cover.png" => 0,
                n if n.ends_with("-card.png") && !n.ends_with("-hdd-card.png") => 1,
                n if n.ends_with(".png") && !n.contains('-') => 2,
                _ => return None,
            };
            (file.size <= 16 * 1024 * 1024).then_some((rank, file.sha256.as_str()))
        }).min().map(|(_, sha)| sha)
    }
    fn envelope_bytes(&self) -> u64 {
        self.archive_bytes - self.manifest.files.iter().map(|f| f.size).sum::<u64>()
    }
}
#[derive(Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Index {
    format: u32,
    selected_profile: String,
    packages: BTreeMap<String, Record>,
    profiles: BTreeMap<String, Profile>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    disabled: BTreeMap<String, Profile>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    priorities: BTreeMap<String, Vec<String>>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    choices: BTreeMap<String, Profile>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    options: BTreeMap<String, settings::Overrides>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    test_slots: BTreeMap<String,String>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    reservations: reservations::Register,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    trust: trust::Rules,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    snapshots: BTreeMap<String, BTreeMap<String, snapshots::Saved>>,
}
impl Index {
    fn empty() -> Self {
        Self {
            format: 1,
            selected_profile: "default".into(),
            packages: BTreeMap::new(),
            profiles: BTreeMap::from([("default".into(), Profile::new())]),
            disabled: BTreeMap::new(),
            priorities: BTreeMap::new(),
            choices: BTreeMap::new(),
            test_slots: BTreeMap::new(),
            reservations: BTreeMap::new(),
            trust: BTreeMap::new(),
            snapshots: BTreeMap::new(),
            options: BTreeMap::new(),
        }
    }
    fn objects(&self) -> Result<BTreeMap<String, u64>> {
        let mut sizes = BTreeMap::new();
        for r in self.packages.values() {
            for f in &r.manifest.files {
                if sizes
                    .insert(f.sha256.clone(), f.size)
                    .is_some_and(|size| size != f.size)
                {
                    return Err(format!("Conflicting size for {}", f.sha256));
                }
            }
        }
        Ok(sizes)
    }
    fn validate(&self) -> Result<()> {
        if self.format != 1 || !self.profiles.contains_key(&self.selected_profile) {
            return Err("Invalid editor library index".into());
        }
        reservations::validate(self)?;
        if self.test_slots.iter().any(|(name,key)|!self.profiles.contains_key(name)||!digest_ok(key)){
            return Err("Invalid test slot binding / Ошибка привязки тестового слота".into());
        }
        let mut releases = BTreeSet::new();
        for (sha, r) in &self.packages {
            if !digest_ok(sha) || !releases.insert((&r.manifest.id, &r.manifest.version)) {
                return Err("Invalid library release".into());
            }
            package::validate_manifest(&r.manifest)?;
            r.segments()?;
        }
        for (name, members) in &self.profiles {
            profile_name(name)?;
            for (id, sha) in members {
                if self.packages.get(sha).is_none_or(|r| r.manifest.id != *id) {
                    return Err(format!("Missing {id} in profile {name}"));
                }
            }
        }
        self.validate_priorities()?;
        self.objects()?;
        Ok(())
    }
    fn approval(&self,name:&str) -> Result<String> {
        let mut digest=Sha256::new();
        digest.update(Sha256::digest(self.bytes()?));
        digest.update(name.as_bytes());
        Ok(format!("{:x}",digest.finalize()))
    }
    fn bytes(&self) -> Result<Vec<u8>> {
        serde_json::to_vec_pretty(self).map_err(message)
    }
}

fn warn_code(m:&Manifest,proof:&Value){
    if proof["trusted"]!=true && !package::code_paths(m).is_empty(){
        eprintln!("Warning: executable content from an unverified publisher in {} {}",m.id,m.version);
    }
}
trait Seekable: Read + Seek {}
impl<T: Read + Seek> Seekable for T {}
struct Source {
    signature: serde_json::Value,
    sha: String,
    file: Box<dyn Seekable>,
    patch: Option<delta::Summary>,
    delta: Option<update::Delta>,
}
fn load_sources(paths: &[OsString], index: &mut Index, stop:&queue::Stop) -> Result<Vec<Source>> {
    if paths.is_empty() {
        return Err("Choose at least one .svsmod archive".into());
    }
    let mut ids = BTreeMap::new();
    let mut sources = Vec::new();
    for path in paths {
        let path = Path::new(path);
        let mut file = stop.open(path)?;
        let (p, offsets, signature) =
            package::read_layout(&mut file).map_err(|e| format!("{}: {e}", path.display()))?;
        let m = p.manifest;
        if let Some(other) = ids.insert(m.id.clone(), p.archive_sha256.clone()) {
            if other == p.archive_sha256 {
                continue;
            }
            return Err(format!("Choose one release of {}", m.id));
        }
        if !index.packages.contains_key(&p.archive_sha256) {
            if index
                .packages
                .values()
                .any(|r| r.manifest.id == m.id && r.manifest.version == m.version)
            {
                return Err(format!(
                    "Different archive already registered for {} {}",
                    m.id, m.version
                ));
            }
            let record = Record {
                offsets: m.files.iter().map(|f| offsets[&f.path]).collect(),
                manifest: m,
                archive_bytes: file.seek(SeekFrom::End(0)).map_err(message)?,
            };
            record.segments()?;
            index.packages.insert(p.archive_sha256.clone(), record);
        }
        sources.push(Source {
            signature,
            sha: p.archive_sha256,
            file: Box::new(file),
            patch: None,
            delta: None,
        });
    }
    Ok(sources)
}

/// Explicit packages and existing profile choices are pinned. Try missing
/// dependencies in descending semantic version order. Validate complete plans,
/// including cycles and file conflicts, before committing any selection.
fn resolve(
    root: &Path,
    index: &Index,
    members: Profile,
    fill_dependencies: bool,
) -> Result<Profile> {
    if members.is_empty(){return Ok(members)}
    let mut budget=4096usize;
    fn search(root:&Path,index:&Index,members:&mut Profile,fill:bool,budget:&mut usize,depth:usize)->Result<()> {
        if depth>128 || *budget==0{return Err("Dependency search limit".into())}
        *budget-=1;
        if fill{
            let mut missing=BTreeMap::<String,Vec<String>>::new();
            for sha in members.values(){
                for dep in &index.packages[sha].manifest.dependencies{
                    if let Some(chosen)=members.get(&dep.id){
                        let version=&index.packages[chosen].manifest.version;
                        if !version_matches(version,&dep.version)?{
                            return Err(format!("{} {} requires {} {}, selected {}",index.packages[sha].manifest.id,index.packages[sha].manifest.version,dep.id,dep.version,version));
                        }
                    }else{
                        missing.entry(dep.id.clone()).or_default().push(dep.version.clone());
                    }
                }
            }
            if let Some((id,ranges))=missing.into_iter().next(){
                let mut choices=Vec::new();
                for (sha,p) in &index.packages{
                    let m=&p.manifest;
                    if m.id!=id{continue}
                    if ranges.iter().all(|v|version_matches(&m.version,v).unwrap_or(false)){
                        choices.push((crate::version::release(&m.version)?,sha));
                    }
                }
                choices.sort_unstable_by(|a,b|b.0.cmp(&a.0));
                let mut failure=None;
                for (_,sha) in choices{
                    members.insert(id.clone(),sha.clone());
                    match search(root,index,members,true,budget,depth+1){
                        Ok(())=>return Ok(()),
                        Err(e)=>failure=Some(e),
                    }
                    members.remove(&id);
                    if *budget==0{break}
                }
                return Err(failure.unwrap_or_else(||format!("Missing dependency {id}: {}",ranges.join(", "))));
            }
        }
        let mut packages:Vec<_>=members.values().map(|sha|Package{
            manifest:index.packages[sha].manifest.clone(),archive_sha256:sha.clone()
        }).collect();
        let requested:Vec<_>=members.keys().cloned().collect();
        overlap::for_order(&mut packages)?;
        plan::build_plan(root,&plan::Inventory::default(),&packages,&requested)?;
        Ok(())
    }
    let mut result=members;
    search(root,index,&mut result,fill_dependencies,&mut budget,0)?;
    Ok(result)
}

// A transaction stages new immutable files first. The journal lists their final
// names before publication. The atomic index replacement is the commit point.
struct Store {
    root: PathBuf,
    _lock: Option<File>,
    _guards: Vec<File>,
}
impl Store {
    fn open(path: &Path) -> Result<(Self, Index)> {
        let root = transaction::plain(path)?;
        fs::create_dir_all(&root).map_err(message)?;
        let mut guards = backup::pin_directories(&root)?;
        let lock_path = transaction::plain(&root.join("library.lock"))?;
        if !lock_path.try_exists().map_err(message)?
            && fs::read_dir(&root).map_err(message)?.next().is_some()
        {
            return Err("Choose an empty directory or an existing mod library".into());
        }
        let mut lock = File::options()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(&lock_path)
            .map_err(message)?;
        lock.try_lock()
            .map_err(|e| format!("The library is busy: {e}"))?;
        const SIGNATURE: &[u8] = b"Planeptune Studio mod library v1\n";
        if lock.metadata().map_err(message)?.len() == 0 {
            for entry in fs::read_dir(&root).map_err(message)? {
                if entry.map_err(message)?.path() != lock_path {
                    return Err("Unrecognized library directory".into());
                }
            }
            lock.write_all(SIGNATURE)
                .and_then(|_| lock.sync_all())
                .map_err(message)?;
        } else {
            let mut signature = [0u8; SIGNATURE.len()];
            lock.read_exact(&mut signature).map_err(message)?;
            if signature != SIGNATURE {
                return Err("Unrecognized library lock".into());
            }
        }
        for dir in ["objects", "envelopes"] {
            let path = transaction::plain(&root.join(dir))?;
            fs::create_dir_all(&path).map_err(message)?;
            guards.extend(backup::pin_directories(&path)?);
        }
        let store = Self {
            root,
            _lock: Some(lock),
            _guards: guards,
        };
        let path = transaction::plain(&store.root.join("library.json"))?;
        let exists = path.try_exists().map_err(message)?;
        let index = if exists {
            serde_json::from_slice(&fs::read(&path).map_err(message)?).map_err(message)?
        } else {
            Index::empty()
        };
        index.validate()?;
        store.recover(&index)?;
        if !exists {
            let pending = store.begin()?;
            store.save_index(&pending, &index)?;
            store.recover(&index)?;
        }
        Ok((store, index))
    }
    fn entry(&self, key: &str) -> Result<PathBuf> {
        let (dir, sha) = key.split_once('/').ok_or("Invalid library journal entry")?;
        if !matches!(dir, "objects" | "envelopes") || !digest_ok(sha) {
            return Err("Invalid library journal entry".into());
        }
        transaction::plain(&self.root.join(dir).join(sha))
    }
    fn begin(&self) -> Result<PathBuf> {
        let p = self.root.join(".pending");
        fs::create_dir(&p).map_err(message)?;
        Ok(p)
    }
    fn recover(&self, index: &Index) -> Result<()> {
        let p = transaction::plain(&self.root.join(".pending"))?;
        if !p.try_exists().map_err(message)? {
            return Ok(());
        }
        let journal = transaction::plain(&p.join("publish.json"))?;
        if journal.try_exists().map_err(message)? {
            let keys: Vec<String> =
                serde_json::from_slice(&fs::read(&journal).map_err(message)?).map_err(message)?;
            let objects = index.objects()?;
            for key in keys {
                let path = self.entry(&key)?;
                let (dir, sha) = key.split_once('/').unwrap();
                let keep = if dir == "objects" {
                    objects.contains_key(sha)
                } else {
                    index.packages.contains_key(sha)
                };
                if !keep && path.try_exists().map_err(message)? {
                    fs::remove_file(path).map_err(message)?;
                }
            }
        }
        // A pending directory has no subdirectories. Never recursively remove
        // arbitrary content if an unrelated file has appeared there.
        let mut cleanup = Vec::new();
        for entry in fs::read_dir(&p).map_err(message)? {
            let path = transaction::plain(&entry.map_err(message)?.path())?;
            let name = path
                .file_name()
                .and_then(|n| n.to_str())
                .ok_or("Unexpected staging file")?;
            let hashed = name
                .strip_prefix("objects-")
                .or_else(|| name.strip_prefix("envelopes-"));
            if !path.is_file()
                || !(matches!(name, "journal.next" | "index.next" | "publish.json")
                    || hashed.is_some_and(digest_ok))
            {
                return Err(format!("Unexpected staging entry: {}", path.display()));
            }
            cleanup.push(path);
        }
        // Leave the journal until every other file has been dealt with.
        cleanup.sort_by_key(|path| path == &journal);
        for file in cleanup {
            fs::remove_file(file).map_err(message)?;
        }
        fs::remove_dir(p).map_err(message)
    }
    fn save_index(&self, pending: &Path, index: &Index) -> Result<()> {
        let next = pending.join("index.next");
        transaction::new_file(&next, &index.bytes()?)?;
        fs::rename(next, self.root.join("library.json")).map_err(message)
    }
    fn commit(&self, old: &Index, new: &Index, sources: &mut [Source]) -> Result<()> {
        if old.bytes()? == new.bytes()? {
            return Ok(());
        }
        let pending = self.begin()?;
        let result = (|| {
            let mut keys = BTreeSet::new();
            let known = old.objects()?;
            for source in sources.iter_mut() {
                if old.packages.contains_key(&source.sha) {
                    continue;
                }
                let record = &new.packages[&source.sha];
                let key = format!("envelopes/{}", source.sha);
                let mut envelope = File::create_new(staged(&pending, &key)).map_err(message)?;
                keys.insert(key);
                if let Some(delta) = &source.delta {
                    envelope.write_all(&delta.frame).map_err(message)?;
                    envelope.sync_all().map_err(message)?;
                    let key = format!("objects/{}", delta.object);
                    if !known.contains_key(&delta.object) && keys.insert(key.clone()) {
                        let mut blob = File::create_new(staged(&pending, &key)).map_err(message)?;
                        source.file.rewind().map_err(message)?;
                        io::copy(&mut source.file, &mut blob).map_err(message)?;
                        blob.sync_all().map_err(message)?;
                    }
                    continue;
                }
                let mut pos = 0;
                let input = &mut source.file;
                for (offset, f) in record.segments()? {
                    input.seek(SeekFrom::Start(pos)).map_err(message)?;
                    copy_exact(input, &mut envelope, offset - pos)?;
                    let key = format!("objects/{}", f.sha256);
                    if !known.contains_key(&f.sha256) && keys.insert(key.clone()) {
                        let mut blob = File::create_new(staged(&pending, &key)).map_err(message)?;
                        copy_exact(input, &mut blob, f.size)?;
                        blob.sync_all().map_err(message)?;
                    }
                    pos = offset + f.size;
                }
                input.seek(SeekFrom::Start(pos)).map_err(message)?;
                copy_exact(input, &mut envelope, record.archive_bytes - pos)?;
                envelope.sync_all().map_err(message)?;
            }
            // Only transaction-owned missing names may ever be removed by recovery.
            for key in &keys {
                if self.entry(key)?.try_exists().map_err(message)? {
                    return Err(format!("Unregistered library file: {key}"));
                }
            }
            let journal = pending.join("journal.next");
            transaction::new_file(&journal, &serde_json::to_vec(&keys).map_err(message)?)?;
            transaction::move_new(&journal, &pending.join("publish.json"))?;
            for key in &keys {
                transaction::move_new(&staged(&pending, key), &self.entry(key)?)?;
            }
            for source in sources.iter().filter(|s| s.delta.is_some() || s.patch.is_some()) {
                self.verified(&source.sha, &new.packages[&source.sha])?;
            }
            self.save_index(&pending, new)
        })();
        self.recover(if result.is_ok() { new } else { old })?;
        result
    }
}
fn staged(p: &Path, key: &str) -> PathBuf {
    p.join(key.replace('/', "-"))
}
fn copy_exact(input: &mut impl Read, out: &mut impl Write, length: u64) -> Result<()> {
    if io::copy(&mut input.take(length), out).map_err(message)? != length {
        return Err("Truncated library data".into());
    }
    Ok(())
}

impl Store {
    fn verified(&self, sha: &str, record: &Record) -> Result<Package> {
        self.checked(sha,record).map(|(p,_)|p)
    }
    fn signer(&self,sha:&str,record:&Record)->Result<serde_json::Value>{
        // The ZIP trailer is in the envelope. Avoid rehashing legacy unsigned assets on list.
        let mut frame=package::plain_file(&self.entry(&format!("envelopes/{sha}"))?)?;
        if crate::signature::comment(&mut frame)?.is_empty(){return Ok(serde_json::Value::Null)}
        self.checked(sha,record).map(|(_,signer)|signer)
    }
    fn checked(&self,sha:&str,record:&Record)->Result<(Package,serde_json::Value)>{
        let (p, offsets, signature) = package::read_layout(&mut archive::Archive::new(self, sha, record)?)?;
        if p.archive_sha256 != sha
            || p.manifest != record.manifest
            || p.manifest
                .files
                .iter()
                .zip(&record.offsets)
                .any(|(f, offset)| offsets.get(&f.path) != Some(offset))
        {
            return Err(format!(
                "Library archive or manifest mismatch: {}",
                record.manifest.id
            ));
        }
        Ok((p,signature))
    }
    fn export(&self, index: &Index, members: &Profile, output: &Path, report:&fields::Report,collection:Option<&str>) -> Result<Vec<PathBuf>> {
        if members.is_empty() {
            return Err("The profile is empty".into());
        }
        let destination = transaction::plain(output)?;
        if destination.try_exists().map_err(message)? || destination.starts_with(&self.root) {
            return Err("Choose a new export directory outside the library".into());
        }
        let parent = destination.parent().ok_or("Missing export parent")?;
        fs::create_dir_all(parent).map_err(message)?;
        let _guard = backup::pin_directories(parent)?;
        let temp = parent.join(format!(".svs-export-{}", transaction::id()));
        fs::create_dir(&temp).map_err(message)?;
        let result = (|| {
            let mut outputs = Vec::new();
            for (id, sha) in members {
                let r = &index.packages[sha];
                let name = format!("{id}-{}.svsmod", r.manifest.version);
                let path = temp.join(&name);
                let mut file = File::create_new(&path).map_err(message)?;
                copy_exact(
                    &mut archive::Archive::new(self, sha, r)?,
                    &mut file,
                    r.archive_bytes,
                )?;
                file.sync_all().map_err(message)?;
                drop(file);
                if package::read_package(&path)?.archive_sha256 != *sha {
                    return Err(format!("Export hash mismatch: {id}"));
                }
                outputs.push(destination.join(name));
            }
            if let Some(name)=collection {
                let doc=Collection{format:1,packages:members.clone(),order:index.order(&self.root,name)?,choices:report.choices()};
                let bytes=serde_json::to_vec_pretty(&doc).map_err(message)?;
                if bytes.len()>4*1024*1024 || members.len()>4096{return Err("Collection too large".into())}
                transaction::new_file(&temp.join("profile.svscollection.json"),&bytes)?;
                outputs.push(destination.join("profile.svscollection.json"));
            }else{
                fields::Portable::write(&temp,members,report)?;
            }
            transaction::move_new(&temp, &destination)?;
            Ok(outputs)
        })();
        if result.is_err() {
            fs::remove_dir_all(&temp).map_err(message)?;
        }
        result
    }
}
#[derive(Serialize,Deserialize)]
#[serde(deny_unknown_fields)]
struct Collection {
    format:u32,
    packages:Profile,
    order:Vec<String>,
    choices:Profile,
}

impl Collection {
    fn open(path:&Path)->Result<(Self,Vec<OsString>)>{
        let file=package::plain_file(path)?;
        if file.metadata().map_err(message)?.len()>4*1024*1024{return Err("Collection too large".into())}
        let doc:Self=serde_json::from_reader(file).map_err(message)?;
        if doc.format!=1 || doc.packages.is_empty() || doc.packages.len()>4096
            || doc.order.len()!=doc.packages.len()
            || doc.order.iter().collect::<BTreeSet<_>>()!=doc.packages.keys().collect(){
            return Err("Invalid collection order".into())
        }
        let folder=transaction::plain(path.parent().ok_or("Collection directory")?)?;
        let mut files=Vec::new();
        for entry in fs::read_dir(folder).map_err(message)?{
            let path=entry.map_err(message)?.path();
            if path.extension().and_then(|v|v.to_str())==Some("svsmod"){
                files.push(path.into_os_string());
                if files.len()>doc.packages.len(){return Err("Extra package in collection".into())}
            }
        }
        if files.len()!=doc.packages.len(){return Err("Missing collection packages".into())}
        files.sort();
        Ok((doc,files))
    }
}

pub fn run(mut args: impl Iterator<Item = OsString>) -> Result<Value> {
    let action = args
        .next()
        .and_then(|v| v.into_string().ok())
        .ok_or(USAGE)?;
    let (mut root, mut name, mut output, mut expect) = (None, None, None, None);
    let mut solution=None;
    let mut explain=false;
    let mut job=None;
    let mut interruptible=false;
    let mut hold=false;
    let mut decision = None;
    let deploy = matches!(action.as_str(), "apply-preview" | "rollback-preview" | "stand-status" | "apply" | "rollback" | "recover" | "cleanup-preview" | "cleanup");
    let mut target_stand = None;
    let mut slot = None;
    let mut target = None;
    let mut items = Vec::new();
    while let Some(arg) = args.next() {
        match arg.to_str() {
            Some("--library") => crate::option_path(&mut root, "--library", &mut args)?,
            Some("--job") if matches!(action.as_str(),"preview"|"import")=>crate::text_option(&mut job,"--job",&mut args)?,
            Some("--cancel-stdin") if !interruptible=>interruptible=true,
            Some("--explain") if !explain && matches!(action.as_str(),"add"|"preview")=>explain=true,
            Some("--solution") if matches!(action.as_str(),"add"|"preview"|"import")=>crate::text_option(&mut solution,"--solution",&mut args)?,
            Some("--slot") if matches!(action.as_str(), "impact" | "disable" | "remove" | "saves") =>
                crate::option_path(&mut slot, "--slot", &mut args)?,
            Some("--hold") if action=="relocate" && !hold=>hold=true,
            Some("--target") if action == "list" || action=="relocate" => crate::option_path(&mut target, "--target", &mut args)?,
            Some("--profile") => crate::text_option(&mut name, "--profile", &mut args)?,
            Some("--stand") if deploy || action=="diagnose" || action=="relocate" => {
                crate::option_path(&mut target_stand, "--stand", &mut args)?
            }
            Some("--output") if action == "mod-list" || action == "export" || action=="export-set" || action=="delta" || action=="saves" => {
                crate::option_path(&mut output, "--output", &mut args)?
            }
            Some("--decision") if action=="rollback" => crate::text_option(&mut decision, "--decision", &mut args)?,
            Some("--expect") if matches!(action.as_str(), "apply-preview" | "rollback-preview" | "import" | "rollback" | "update-file" | "cleanup" | "apply" | "snapshot" | "disable" | "remove" | "saves" | "mod-settings" | "diagnose" | "trust") => {
                crate::text_option(&mut expect, "--expect", &mut args)?
            }
            Some(value) if value.starts_with("--") => {
                return Err(format!("Unexpected option {value}"));
            }
            _ => items.push(arg),
        }
    }
    if interruptible && action!="queue" && action!="relocate" && job.is_none(){return Err(USAGE.into())}
    let stop=queue::Stop::listen(interruptible);
    if action=="ids" {
        if name.is_some() || !items.is_empty(){return Err(USAGE.into())}
        return reservations::run(root.as_deref().ok_or(USAGE)?)
    }
    if action=="support" {
        if name.is_some() || !items.is_empty(){return Err(USAGE.into())}
        return Ok(support::summary(root.as_deref().ok_or(USAGE)?))
    }
    if action=="relocate" {
        if hold && !interruptible || !items.is_empty() || name.is_some(){return Err(USAGE.into())}
        return relocate::run(root.as_deref().ok_or(USAGE)?,target.as_deref().ok_or(USAGE)?,target_stand.as_deref(),&stop,hold);
    }
    if action=="diagnose"{
        return stand::diagnose::run(root.as_deref().ok_or(USAGE)?,target_stand.as_deref().ok_or(USAGE)?,
            name.as_deref(),expect.as_deref(),&items);
    }
    if action=="queue" {
        let (store,index)=Store::open(root.as_deref().ok_or(USAGE)?)?;
        let profile=name.as_deref().unwrap_or(&index.selected_profile);
        return queue::run(&store,&index,profile,&items,&stop);
    }
    if job.is_some() && (items.len()!=1 || !Path::new(&items[0]).extension().is_some_and(|x|x.eq_ignore_ascii_case("svsmod"))
        || action=="import" && expect.is_none()) {return Err(USAGE.into());}
    let reviewing=explain || solution.is_some();
    if reviewing && ((explain && solution.is_some()) || (action=="import" && expect.is_none()) ||
        (action!="add" && items.iter().any(|arg|!Path::new(arg).extension().is_some_and(|ext|ext.eq_ignore_ascii_case("svsmod"))))){
        return Err(USAGE.into());
    }
    if deploy {
        if action.starts_with("cleanup") {
            if name.is_some(){ return Err("Cleanup always considers every profile".into()); }
            return cleanup::run(root.as_deref().ok_or(USAGE)?, target_stand.as_deref().ok_or(USAGE)?,
                &items, if action=="cleanup" { Some(expect.as_deref().ok_or("Preview cleanup first")?) } else {None});
        }
        if !items.is_empty() {
            return Err(USAGE.into());
        }
        return stand::run(
            &action,
            root.as_deref().ok_or("Missing --library DIRECTORY")?,
            target_stand
                .as_deref()
                .ok_or("Missing --stand EDITOR_CLIENT")?,
            name.as_deref(),
            expect.as_deref(),
            decision.as_deref(),
        );
    }
    if action=="saves" {
        let (store, old) = Store::open(root.as_deref().ok_or("Missing --library DIRECTORY")?)?;
        let name = name.as_deref().unwrap_or(&old.selected_profile);
        return saves::run(&store,&old,name,&items,slot.as_deref(),output.as_deref(),expect.as_deref());
    }
    if action=="impact" {
        let (store, old) = Store::open(root.as_deref().ok_or("Missing --library DIRECTORY")?)?;
        let name = name.as_deref().unwrap_or(&old.selected_profile);
        let [verb,sha]=items.as_slice() else { return Err(USAGE.into()) };
        return impact::review(&store,&old,name,verb.to_str().ok_or(USAGE)?,sha.to_str().ok_or(USAGE)?,slot.as_deref());
    }
    if action=="trust" {
        let (store,index)=Store::open(root.as_deref().ok_or(USAGE)?)?;
        let profile=name.as_deref().unwrap_or(&index.selected_profile);
        return trust::run(&store,&index,profile,&items,expect.as_deref());
    }
    if action=="mod-settings" {
        let (store,index)=Store::open(root.as_deref().ok_or(USAGE)?)?;
        let profile=name.as_deref().unwrap_or(&index.selected_profile);
        return settings::run(&store,&index,profile,&items,expect.as_deref());
    }
    if action=="mod-list" {
        let (store,index)=Store::for_import(root.as_deref().ok_or("Missing --library DIRECTORY")?)?;
        let profile=name.as_deref().unwrap_or(&index.selected_profile);
        return snapshots::portable::run(&store,&index,profile,&items,output.as_deref());
    }
    if action=="snapshot" {
        let (store, old) = Store::open(root.as_deref().ok_or("Missing --library DIRECTORY")?)?;
        let name = name.as_deref().unwrap_or(&old.selected_profile);
        return snapshots::run(&store, &old, name, &items, expect.as_deref());
    }
    if !matches!(
        action.as_str(),
        "status"
            | "delta"
            | "resolve-field"
            | "list"
            | "move"
            | "disable"
            | "select"
            | "create"
            | "preserve"
            | "preview"
            | "preview-file"
            | "update-file"
            | "import"
            | "add"
            | "remove"
            | "verify"
            | "audit"
            | "export"
            | "export-set"
    ) {
        return Err(USAGE.into());
    }
    if !items.is_empty() && !matches!(action.as_str(), "delta" | "preserve" | "preview" | "import" | "preview-file" | "update-file" | "add" | "remove" | "disable" | "move" | "resolve-field") {
        return Err(USAGE.into());
    }
    let importing=matches!(action.as_str(),"preview"|"import"|"preview-file"|"update-file");
    let directory=root.as_deref().ok_or("Missing --library DIRECTORY")?;
    let (mut store, old) = if importing { Store::for_import(directory)? } else {Store::open(directory)?};
    if action=="delta" {
        return delta::publish(&store,&old,&items,output.as_deref().ok_or(delta::HELP)?);
    }
    if action == "audit" {
        if name.is_some() { return Err(USAGE.into()); }
        let mut problems = Vec::new();
        for (sha, record) in &old.packages {
            let m = &record.manifest;
            let label = format!("{} {} [{}]",m.id,m.version,sha);
            if let Err(e) = store.verified(sha,record) {
                problems.push(format!("{label}: {e}"));
            }
            if m.game_build != plan::BUILD || m.sdk_api != plan::SDK_API {
                problems.push(format!("{label}: build {} / SDK {}", m.game_build, m.sdk_api));
            }
        }
        for (profile, members) in &old.profiles {
            if let Err(e) = resolve(&store.root,&old,members.clone(),false)
                .and_then(|_| old.order(&store.root, profile))
                .and_then(|_| fields::scan(&store,&old,profile,&mut []))
                .and_then(|report| report.ready()) {
                problems.push(format!("{profile}: {e}"));
            }
        }
        if !problems.is_empty(){return Err(problems.join("\n"));}
        return Ok(json!({"archives":old.packages.len(),"profiles":old.profiles.len(),
                         "build":plan::BUILD,"sdk":plan::SDK_API}));
    }
    let name = name.unwrap_or_else(|| old.selected_profile.clone());
    profile_name(&name)?;
    let mut jobs=job.as_ref().map(|_|queue::Queue::load(&store,&old,&name)).transpose()?;
    let mut new = old.clone();
    // Atomically pin a historical set without switching the user's active profile.
    if action == "preserve" {
        if items.is_empty() { return Err("Missing archive package hashes".into()); }
        let mut selected = Profile::new();
        for item in &items {
            let hash = item.to_str().ok_or(USAGE)?;
            let record = old.packages.get(hash).ok_or("Missing archive package")?;
            store.verified(hash, record)?;
            if selected.insert(record.manifest.id.clone(),hash.to_owned()).is_some() {
                return Err("Duplicate archive package".into());
            }
        }
        let selected = resolve(&store.root, &old, selected, false)?;
        if let Some(previous) = old.profiles.get(&name) {
            if previous != &selected || old.disabled.get(&name).is_some_and(|p| !p.is_empty()) {
                return Err("The archive profile already exists with different contents".into());
            }
        } else {
            new.profiles.insert(name.clone(), selected);
            new.sync_order(&store.root, &name)?;
        }
        fields::scan(&store,&new,&name,&mut [])?.ready()?;
    }
    let mut collection=None;
    if matches!(action.as_str(),"preview"|"import") && items.len()==1 && Path::new(&items[0]).file_name().is_some_and(|s|s=="profile.svscollection.json"){
        if action=="import" && expect.is_none(){return Err("Preview the collection first".into())}
        let (doc,archives)=Collection::open(Path::new(&items[0]))?;
        collection=Some(doc);
        items=archives;
    }
    if action == "create" || collection.is_some() {
        if new.profiles.contains_key(&name) {
            return Err(format!("Profile already exists: {name}"));
        }
        new.profiles.insert(name.clone(), Profile::new());
    }
    let mut members = new
        .profiles
        .get(&name)
        .ok_or_else(|| format!("Unknown profile: {name}"))?
        .clone();
    let mut sources = Vec::new();
    let mut exports = Vec::new();
    let mut portable = None;
    // Keep the reviewed slot read-locked until the library commit on Windows.
    let _slot_guard = if matches!(action.as_str(),"disable"|"remove") && (slot.is_some() || expect.is_some()) {
        let [sha]=items.as_slice() else { return Err(USAGE.into()) };
        impact::confirm(&store,&old,&name,&action,sha.to_str().ok_or(USAGE)?,slot.as_deref(),expect.take())?
    } else {None};
    match action.as_str() {
        "resolve-field" => {
            let report=fields::scan(&store,&new,&name,&mut [])?;
            report.choose(new.choices.entry(name.clone()).or_default(),&items)?;
        }
        "create" | "select" => new.selected_profile = name.clone(),
        "preview-file" | "update-file" => {
            let source = update::prepare(&store, &mut new, &mut members, &items)?;
            members = resolve(&store.root, &new, members, false)?;
            sources.push(source);
        }
        "preview" | "import" => {
            if let Some(i)=items.iter().position(|v| Path::new(v).file_name().is_some_and(|s|s==fields::SIDECAR)){
                portable=Some(PathBuf::from(items.remove(i)));
            }
            if items.iter().any(|arg| delta::is_path(Path::new(arg))) {
                if items.len()!=1 || portable.is_some() || collection.is_some() {
                    return Err("Choose one .svsdelta file separately / Выберите один файл .svsdelta отдельно".into());
                }
                if action=="import" && expect.is_none() {
                    return Err("Preview the update first / Сначала проверьте обновление".into());
                }
                sources.push(delta::prepare(&store,&mut new,&members,Path::new(&items[0]))?);
            } else {
                sources = load_sources(&items, &mut new,&stop)?;
                if let (Some(q),Some(key))=(&jobs,job.as_deref()){
                    q.validate(key,Path::new(&items[0]),&sources[0])?;
                }
            }
            for source in &sources {
                members.insert(
                    new.packages[&source.sha].manifest.id.clone(),
                    source.sha.clone(),
                );
            }
            if let Some(doc)=&collection{
                if members!=doc.packages{return Err("Collection package hash mismatch".into())}
                new.priorities.insert(name.clone(),doc.order.clone());
                new.selected_profile=name.clone();
                if !doc.choices.is_empty(){new.choices.insert(name.clone(),doc.choices.clone());}
            }
            if reviewing {
                let pinned=sources.iter().map(|s|(new.packages[&s.sha].manifest.id.clone(),s.sha.clone())).collect();
                let review=dependencies::inspect(&store,&new,&name,members,pinned,&mut sources)?;
                if explain{return serde_json::to_value(review).map_err(message)}
                members=review.choose(solution.as_deref().ok_or(USAGE)?)?;
            }else{
                members = resolve(&store.root, &new, members, collection.is_none())?;
            }
        }
        "list" => return mods::list(&store, &new, &name, target.as_deref()),
        "move" => new.move_package(&store.root, &name, &items)?,
        "add" | "remove" | "disable" => {
            if items.len() != 1 {
                return Err("Select one library package".into());
            }
            let sha = items[0].to_str().ok_or("Invalid package hash")?;
            let package_id = new.packages.get(sha).ok_or("Unknown library package")?.manifest.id.clone();
            if action != "add" {
                let id = &package_id;
                if members.get(id).map(String::as_str) == Some(sha) {
                    if action == "disable" {
                        new.remember_order(&store.root, &name)?;
                        new.disabled.entry(name.clone()).or_default().insert(id.clone(), sha.to_owned());
                    }
                    members.remove(id);
                } else if action == "remove" && new.disabled.get(&name).and_then(|d| d.get(id)).map(String::as_str) == Some(sha) {
                    new.disabled.get_mut(&name).unwrap().remove(id);
                } else {
                    return Err("Package is not selected in this profile".into());
                }
            } else {
                members.insert(package_id, sha.to_owned());
            }
            if reviewing {
                let pinned=Profile::from([(new.packages[sha].manifest.id.clone(),sha.to_owned())]);
                let review=dependencies::inspect(&store,&new,&name,members,pinned,&mut sources)?;
                if explain{return serde_json::to_value(review).map_err(message)}
                members=review.choose(solution.as_deref().ok_or(USAGE)?)?;
            }else{
                members = resolve(&store.root, &new, members, action == "add")?;
            }
        }
        "verify" | "export" | "export-set" => {
            resolve(&store.root, &new, members.clone(), false)?;
            let report=fields::scan(&store,&new,&name,&mut [])?;
            report.ready()?;
            if action == "export" || action=="export-set" {
                exports = store.export(
                    &new,
                    &members,
                    output.as_deref().ok_or("Missing --output NEW_DIRECTORY")?,
                    &report,
                    (action=="export-set").then_some(name.as_str()),
                )?;
            } else {
                for sha in members.values() {
                    store.verified(sha, &new.packages[sha])?;
                }
            }
        }
        _ => {}
    }
    new.profiles.insert(name.clone(), members.clone());
    if matches!(action.as_str(),"import"|"preview"|"add"|"remove"|"disable"|"preview-file"|"update-file") {
        trust::observe(&store,&old,&mut new,&name,&sources)?;
    }
    if matches!(action.as_str(), "import" | "preview" | "add" | "remove" | "disable" | "move") {
        new.sync_order(&store.root, &name)?;
    }
    settings::prune(&mut new,&name);
    if let Some(path)=&portable {
        new.choices.insert(name.clone(),fields::Portable::read(path,&members)?);
    }
    let carry=collection.is_none() && portable.is_none()
        && matches!(action.as_str(),"preview"|"import"|"preview-file"|"update-file"|"add");
    let (report,carried)=dependencies::report(&store,&old,&mut new,&name,&mut sources,carry)?;
    let choices=report.choices();
    if let Some(doc)=&collection{
        if choices!=doc.choices || report.unresolved!=0 || new.order(&store.root,&name)?!=doc.order{
            return Err("Invalid collection choices or order".into());
        }
    }
    if portable.is_some() && (report.unresolved!=0 || new.choices.get(&name)!=Some(&choices)) {
        return Err("Invalid or stale field selections".into());
    }
    if matches!(action.as_str(),"import"|"preview"|"add"|"remove"|"disable"|"resolve-field"|"preview-file"|"update-file") {
        if choices.is_empty(){new.choices.remove(&name);}else{new.choices.insert(name.clone(),choices);}
    }
    let before = old.objects()?;
    let after = new.objects()?;
    let added: Vec<_> = after
        .iter()
        .filter(|(sha, _)| !before.contains_key(*sha))
        .collect();
    let object_bytes: u64 = added.iter().map(|(_, n)| **n).sum();
    let frames: u64 = new
        .packages
        .iter()
        .filter(|(sha, _)| !old.packages.contains_key(*sha))
        .map(|(_, r)| r.envelope_bytes())
        .sum();
    let old_bytes = old.bytes()?;
    let new_bytes = new.bytes()?;
    let growth =
        i128::from(object_bytes + frames) + new_bytes.len() as i128 - old_bytes.len() as i128;
    let mut hasher = Sha256::new();
    hasher.update(Sha256::digest(&old_bytes));
    hasher.update(Sha256::digest(&new_bytes));
    hasher.update(name.as_bytes());
    for sha in sources
        .iter()
        .map(|source| &source.sha)
        .collect::<BTreeSet<_>>()
    {
        hasher.update(sha.as_bytes());
    }
    let update=sources.iter().find_map(|s|s.patch.clone());
    if let Some(summary)=&update {
        hasher.update(b"svsdelta-v1");
        hasher.update(summary.base_sha256.as_bytes());
    }
    let token = format!("{:x}", hasher.finalize());
    if expect.is_some_and(|s| s != token) {
        return Err("The selection or library changed. Preview the import again.".into());
    }
    let mut proofs=BTreeMap::new();
    for (sha,r) in &new.packages {
        let proof=if let Some(source)=sources.iter().find(|s|&s.sha==sha){
            source.signature.clone()
        } else {store.signer(sha,r)?};
        if matches!(action.as_str(),"add"|"import"|"update-file") && members.get(&r.manifest.id)==Some(sha) {
            warn_code(&r.manifest,&proof);
        }
        proofs.insert(sha,proof);
    }
    let space=if importing {Some(store.import_space(&old,&new,&sources)?)} else {None};
    if !matches!(action.as_str(), "preview" | "preview-file") {
        if let Some(report)=&space {report.ensure()?;}
        if store._lock.is_none(){
            let (initialized,index)=Store::open(directory)?;
            if index.bytes()?!=old_bytes{return Err("Library changed / Библиотека изменилась".into());}
            store=initialized;
        }
        stop.ensure()?;
        if let (Some(q),Some(key))=(&mut jobs,job.as_deref()){
            q.committing(&store,key)?;
        }
        store.commit(&old, &new, &mut sources)?;
        if jobs.is_some(){queue::Queue::load(&store,&new,&name)?;}
    }
    let mut rows: Vec<_> = new
        .packages
        .iter()
        .map(|(sha, r)| {
            json!({
                "policy":trust::summary(&new,&name,sha,&proofs[sha]),
                "id": r.manifest.id, "version": r.manifest.version, "sha256": sha, "signature": proofs[sha], "code_paths": package::code_paths(&r.manifest),
                "active": members.get(&r.manifest.id) == Some(sha), "files": r.manifest.files.len(),
                "paths": (members.get(&r.manifest.id) == Some(sha))
                    .then(|| r.manifest.files.iter().map(|f| &f.path).collect::<Vec<_>>()),
                "disabled": new.disabled.get(&name).and_then(|d| d.get(&r.manifest.id)) == Some(sha),
                "preview_sha": r.preview_sha(), "bytes": r.archive_bytes, "dependencies": r.manifest.dependencies
            })
        })
        .collect();
    rows.sort_by(|a, b| {
        (a["id"].as_str(), a["version"].as_str()).cmp(&(b["id"].as_str(), b["version"].as_str()))
    });
    Ok(
        json!({ "action": action, "profile": name, "settings_revision":settings::revision(&new,&name)?, "approval":new.approval(&name)?, "profiles": new.profiles.keys().collect::<Vec<_>>(),
        "packages": rows, "active_count": members.len(), "new_objects": added.len(),
        "space":space,"payload_bytes": object_bytes, "added_bytes": i64::try_from(growth).map_err(message)?,
        "token": token, "exports": exports, "unresolved":report.unresolved, "choices":report.choices(), "fields":report.groups,
        "merged_records":report.records, "file_conflicts":report.files, "looks":report.looks, "carried_fields":carried, "update":update }),
    )
}

#[cfg(all(test, windows))]
mod tests {
    use super::*;
    use crate::package::Requirement;
    struct Fixture(PathBuf);
    impl Fixture {
        fn new() -> Self {
            let root = std::env::temp_dir().join(format!("svs-library-test-{}-{:?}", transaction::id(),std::thread::current().id()));
            fs::create_dir(&root).unwrap();
            Self(root)
        }
        fn call(&self, action: &str, args: &[&str]) -> Result<Value> {
            let mut params: Vec<OsString> = vec![
                action.into(),
                "--library".into(),
                self.0.join("library").into_os_string(),
            ];
            params.extend(args.iter().map(OsString::from));
            run(params.into_iter())
        }
        fn archive(&self, id: &str, depends: Option<&str>) -> PathBuf {
            use zip::{CompressionMethod, ZipWriter, write::SimpleFileOptions};
            let dest = format!("BepInEx/plugins/{id}/sample.bin");
            let data = b"same bytes at different destinations";
            let m = Manifest {
                format: 1,
                id: id.into(),
                version: "1.0.0".into(),
                game_build: "11797782".into(),
                sdk_api: 1,
                files: vec![FileEntry {
                    path: dest.clone(),
                    size: data.len() as u64,
                    sha256: format!("{:x}", Sha256::digest(data)),
                    kind: "resource".into(),
                }],
                dependencies: depends
                    .into_iter()
                    .map(|name| Requirement {
                        id: name.into(),
                        version: "1.0.0".into(),
                    })
                    .collect(),
                conflicts: vec![],
            };
            let path = self.0.join(format!("{id}.svsmod"));
            let mut zip = ZipWriter::new(File::create_new(&path).unwrap());
            let options =
                SimpleFileOptions::default().compression_method(CompressionMethod::Stored);
            zip.start_file(format!("payload/{dest}"), options).unwrap();
            zip.write_all(data).unwrap();
            zip.start_file("manifest.json", options).unwrap();
            zip.write_all(&serde_json::to_vec_pretty(&m).unwrap())
                .unwrap();
            zip.set_comment("preserve ZIP metadata");
            zip.finish().unwrap();
            path
        }
    }
    impl Drop for Fixture {
        fn drop(&mut self) {
            fs::remove_dir_all(&self.0).unwrap();
        }
    }

    #[test]
    fn field_choices_are_scoped_to_the_contributing_releases_and_profile() {
        use zip::{CompressionMethod, ZipWriter, write::SimpleFileOptions};
        let t=Fixture::new();
        let adapter=t.archive("local.svs.studio.fields",None);
        let make=|id:&str,stat:&str,base:i32,value:i32| {
            let file=t.0.join(format!("{id}.svsmod"));
            let path=format!("BepInEx/plugins/StudioFields/Changes/{id}/a.svsfield.json");
            let bytes=serde_json::to_vec(&json!({"format":1,"table":"DbCharaPlayer","record":1,
                "field":stat,"original":base,"value":value})).unwrap();
            let m=json!({"format":1,"id":id,"version":"1.0.0","game_build":"11797782","sdk_api":1,
                "dependencies":[{"id":"local.svs.studio.fields","version":"1.0.0"}],"conflicts":[],
                "files":[{"path":path,"size":bytes.len(),"kind":"resource","sha256":format!("{:x}",Sha256::digest(&bytes))}]});
            let mut z=ZipWriter::new(File::create_new(&file).unwrap());
            let opt=SimpleFileOptions::default().compression_method(CompressionMethod::Stored);
            z.start_file("manifest.json",opt).unwrap();
            z.write_all(&serde_json::to_vec(&m).unwrap()).unwrap();
            z.start_file(format!("payload/{path}"),opt).unwrap();
            z.write_all(&bytes).unwrap();
            z.finish().unwrap();
            file
        };
        let a=make("a.test","param_.str_",17,22);
        let b=make("b.test","param_.str_",17,27);
        let c=make("c.test","param_.str_",17,22);
        let d=make("d.test","param_.vit_",13,30);
        let bad=make("e.test","param_.str_",99,30);
        let files=[&adapter,&a,&c,&d].map(|p|p.to_str().unwrap());
        let same=t.call("import",&files).unwrap();
        assert_eq!(same["unresolved"],0);
        assert_eq!(same["fields"].as_array().unwrap().len(),2);
        let row = &same["merged_records"][0];
        assert_eq!(row["sources"].as_object().unwrap().len(), 2);
        assert_eq!(row["effective"]["param_.str_"], 22);
        assert_eq!(row["effective"]["param_.vit_"], 30);
        assert_eq!(row["effective"]["param_.hp_"], 396);
        assert!(t.call("import",&[bad.to_str().unwrap()]).is_err());
        let different=t.call("import",&[b.to_str().unwrap()]).unwrap();
        assert_eq!(different["unresolved"],1);
        assert!(different["merged_records"][0]["effective"]["param_.str_"].is_null());
        assert_eq!(different["merged_records"][0]["effective"]["param_.vit_"], 30);
        let group=&different["fields"][0];
        let token=group["token"].as_str().unwrap();
        let winner=group["offers"][1]["sha"].as_str().unwrap();
        assert!(t.call("verify",&[]).is_err());
        assert!(t.call("resolve-field",&[token,"wrong"]).is_err());
        let selected=t.call("resolve-field",&[token,winner]).unwrap();
        assert_eq!(selected["fields"][0]["effective"],27);
        assert_eq!(selected["merged_records"][0]["effective"]["param_.str_"], 27);
        assert_eq!(selected["merged_records"][0]["effective"]["param_.vit_"], 30);
        t.call("snapshot",&["save","resolved"]).unwrap();
        t.call("resolve-field",&[token,"reset"]).unwrap();
        let diff=t.call("snapshot",&["diff","resolved"]).unwrap();
        let key="DbCharaPlayer/1/param_.str_";
        assert!(diff["before"]["parameters"][key].is_null());
        assert_eq!(diff["after"]["parameters"][key],27);
        assert_eq!(diff["after"]["choices"][token],winner);
        t.call("snapshot",&["restore","resolved","--expect",diff["restore"].as_str().unwrap()]).unwrap();
        assert_eq!(t.call("verify",&[]).unwrap()["fields"][0]["effective"],27);
        t.call("create",&["--profile","isolated"]).unwrap();
        let other=t.call("import",&[files[0],files[1],files[2],files[3],b.to_str().unwrap()]).unwrap();
        assert_eq!(other["unresolved"],1);
        assert_eq!(t.call("select",&["--profile","default"]).unwrap()["unresolved"],0);
        assert_eq!(t.call("disable",&[winner]).unwrap()["fields"][0]["effective"],22);
        assert!(t.call("resolve-field",&[token,winner]).is_err());
        assert_eq!(t.call("add",&[winner]).unwrap()["unresolved"],1);
    }

    #[test]
    fn delta_requires_exact_base_and_reconstructs_archive_in_another_library() {
        let t = Fixture::new();
        let receiver = Fixture::new();
        let path = t.archive("sample.patch", None);
        let first = t.call("import", &[path.to_str().unwrap()]).unwrap();
        let base = first["packages"][0]["sha256"].as_str().unwrap();
        let input = t.0.join("replacement.bin");
        fs::write(&input, b"version two").unwrap();
        let mut args = vec![base, "1.0.1", "BepInEx/plugins/sample.patch/sample.bin", input.to_str().unwrap()];
        let change = t.call("preview-file", &args).unwrap();
        args.extend(["--expect", change["token"].as_str().unwrap()]);
        let next = t.call("update-file", &args).unwrap();
        let target = next["packages"][1]["sha256"].as_str().unwrap();
        let file = t.0.join("update.svsdelta");
        let patch = file.to_str().unwrap();
        let report = t.call("delta", &["--output", patch, base, target]).unwrap();
        assert_eq!(report["update"]["changed_bytes"], 11);
        assert!(receiver.call("preview", &[patch]).is_err());
        receiver.call("import", &[path.to_str().unwrap()]).unwrap();
        let preview = receiver.call("preview", &[patch]).unwrap();
        let approve = ["--expect", preview["token"].as_str().unwrap(), patch];
        let mut bytes = fs::read(&file).unwrap();
        *bytes.last_mut().unwrap() ^= 1;
        fs::write(&file, &bytes).unwrap();
        assert!(receiver.call("import", &approve).is_err());
        assert_eq!(receiver.call("status", &[]).unwrap()["packages"], first["packages"]);
        *bytes.last_mut().unwrap() ^= 1;
        fs::write(&file, &bytes).unwrap();
        let applied = receiver.call("import", &approve).unwrap();
        assert_eq!(applied["packages"], next["packages"]);
        receiver.call("verify", &[]).unwrap();
        assert!(receiver.call("preview", &[patch]).is_err());
    }

    #[test]
    fn single_file_release_checks_preview_and_can_switch_back_offline() {
        let t = Fixture::new();
        let path = t.archive("sample.patch", None);
        let first = t.call("import", &[path.to_str().unwrap()]).unwrap();
        let sha = first["packages"][0]["sha256"].as_str().unwrap();
        fs::remove_file(path).unwrap();
        let input = t.0.join("replacement.bin");
        let args = [sha, "1.0.1", "BepInEx/plugins/sample.patch/sample.bin", input.to_str().unwrap()];
        fs::write(&input, b"same bytes at different destinations").unwrap();
        assert!(t.call("preview-file", &args).is_err());
        fs::write(&input, b"version two").unwrap();
        let p = t.call("preview-file", &args).unwrap();
        assert_eq!(p["new_objects"], 1);
        assert_eq!(p["payload_bytes"], 11);
        let mut apply = args.to_vec();
        apply.extend(["--expect", p["token"].as_str().unwrap()]);
        fs::write(&input, b"changed").unwrap();
        assert!(t.call("update-file", &apply).is_err());
        assert_eq!(t.call("status", &[]).unwrap()["packages"], first["packages"]);
        fs::write(&input, b"version two").unwrap();
        let v2 = t.call("update-file", &apply).unwrap();
        assert_eq!(v2["added_bytes"], p["added_bytes"]);
        assert_eq!(v2["packages"][1]["active"], true);
        fs::remove_file(input).unwrap();
        t.call("verify", &[]).unwrap();
        let restored = t.call("add", &[sha]).unwrap();
        assert_eq!(restored["new_objects"], 0);
        assert_eq!(restored["packages"][0]["active"], true);
        t.call("verify", &[]).unwrap();
    }

    #[test]
    fn package_manifest_read_from_library_must_authenticate_cached_destinations() {
        let t = Fixture::new();
        let path = t.archive("sample.trust", None);
        t.call("import", &[path.to_str().unwrap()]).unwrap();
        fs::remove_file(path).unwrap();
        let index_file = t.0.join("library/library.json");
        let mut index: Index = serde_json::from_slice(&fs::read(&index_file).unwrap()).unwrap();
        index.packages.values_mut().next().unwrap().manifest.files[0].path =
            "BepInEx/plugins/other/sample.bin".into();
        fs::write(index_file, index.bytes().unwrap()).unwrap();
        assert!(
            t.call("verify", &[])
                .unwrap_err()
                .contains("manifest mismatch")
        );
    }
    #[test]
    fn shared_payload_and_offline_export_survive_source_removal_and_profile_changes() {
        let t = Fixture::new();
        let core = t.archive("sample.core", None);
        let hero = t.archive("sample.hero", Some("sample.core"));
        let hash = package::sha256_file(&hero).unwrap();
        let sources = [hero.to_str().unwrap(), core.to_str().unwrap()];
        assert!(t.call("import", &sources[..1]).is_err());
        let preview = t.call("preview", &sources).unwrap();
        assert_eq!(t.call("status", &[]).unwrap()["active_count"], 0);
        t.call("create", &["--profile", "second"]).unwrap();
        assert!(
            t.call(
                "import",
                &[
                    "--expect",
                    preview["token"].as_str().unwrap(),
                    sources[0],
                    sources[1]
                ]
            )
            .is_err()
        );
        let imported = t.call("import", &sources).unwrap();
        assert_eq!(imported["new_objects"], 1);
        assert_eq!(t.call("import", &sources).unwrap()["added_bytes"], 0);
        let core_sha = package::sha256_file(&core).unwrap();
        assert!(t.call("remove", &[&core_sha]).is_err());
        fs::remove_file(core).unwrap();
        fs::remove_file(hero).unwrap();
        assert_eq!(
            t.call("add", &["--profile", "default", &hash]).unwrap()["active_count"],
            2
        );
        t.call("remove", &[&hash]).unwrap();
        assert_eq!(
            t.call("status", &["--profile", "default"]).unwrap()["active_count"],
            2
        );
        assert_eq!(t.call("add", &[&hash]).unwrap()["new_objects"], 0);
        t.call("verify", &[]).unwrap();
        let dest = t.0.join("exports");
        t.call("export", &["--output", dest.to_str().unwrap()])
            .unwrap();
        assert_eq!(
            package::sha256_file(&dest.join("sample.hero-1.0.0.svsmod")).unwrap(),
            hash
        );
        assert!(
            t.call("export", &["--output", dest.to_str().unwrap()])
                .is_err()
        );
        let blob = fs::read_dir(t.0.join("library/objects"))
            .unwrap()
            .next()
            .unwrap()
            .unwrap()
            .path();
        let mut bytes = fs::read(&blob).unwrap();
        bytes[0] ^= 1;
        fs::write(blob, bytes).unwrap();
        assert!(t.call("verify", &[]).is_err());
        let blocked = t.0.join("incomplete");
        assert!(
            t.call("export", &["--output", blocked.to_str().unwrap()])
                .is_err()
        );
        assert!(!blocked.exists());
    }
    #[test]
    fn support_summary_contains_no_personal_strings() {
        let f=Fixture::new();
        let package=f.archive("private.identifier",None);
        f.call("create",&["--profile","Sensitive name"]).unwrap();
        f.call("import",&[package.to_str().unwrap()]).unwrap();
        let summary=f.call("support",&[]).unwrap();
        assert_eq!(summary["library"]["status"],"ok");
        assert!(digest_ok(summary["library"]["active"][0]["archive_sha256"].as_str().unwrap()));
        for private in ["private.identifier","Sensitive name","BepInEx",f.0.to_str().unwrap()]{
            assert!(!summary.to_string().contains(private))
        }
    }
    #[test]
    fn test_slot_selection_is_atomic_with_its_profile() {
        let f=Fixture::new();
        let slot=f.0.join("SAVE002.sav");
        fs::write(&slot,b"sample").unwrap();
        let saves=|args:&[&str]|f.call("saves",args);
        let doc=saves(&["backup","--slot",slot.to_str().unwrap()]).unwrap();
        let id=doc["key"].as_str().unwrap();
        let list=saves(&["list"]).unwrap();
        let approval=list["approval"].as_str().unwrap();
        saves(&["bind",id,"--expect",approval]).unwrap();
        assert!(saves(&["unbind","--expect",approval]).is_err());
        let target=f.0.join("seed");
        let seed=||saves(&["test-seed","--output",target.to_str().unwrap()]);
        f.call("create",&["--profile","other"]).unwrap();
        assert_eq!(seed().unwrap()["isolated"],false);
        assert!(!target.exists());
        let other=saves(&["list"]).unwrap();
        assert!(saves(&["bind",id,"--expect",other["approval"].as_str().unwrap()]).is_err());
        f.call("select",&["--profile","default"]).unwrap();
        assert_eq!(seed().unwrap()["key"],id);
        assert_eq!(fs::read(target.join("SAVE001.sav")).unwrap(),b"sample");
        assert_eq!(fs::read(slot).unwrap(),b"sample");
        assert!(seed().is_err());
    }
    #[test]
    fn save_bundle_binds_profile_and_rejects_mismatched_sidecar() {
        let f = Fixture::new();
        let slot=f.0.join("SAVE001.sav");
        let side=f.0.join("SAVE001.sav.svsquests.json");
        fs::write(&slot,b"sample").unwrap();
        let backup=||f.call("saves",&["backup","--slot",slot.to_str().unwrap()]);
        fs::write(&side,br#"{"format":1,"sha256":"bad","mods":{}}"#).unwrap();
        assert!(backup().is_err());
        let digest=format!("{:X}",Sha256::digest(b"sample"));
        let doc=json!({"format":1,"sha256":digest,"mods":{"example":{}}});
        fs::write(&side,serde_json::to_vec(&doc).unwrap()).unwrap();
        let saved=backup().unwrap();
        assert_eq!(saved["files"],2);
        assert_eq!(backup().unwrap()["reused"],true);
        let id=saved["key"].as_str().unwrap();
        let dest=f.0.join("recovered");
        let restore=||f.call("saves",&["restore",id,"--output",dest.to_str().unwrap()]);
        f.call("create",&["--profile","other"]).unwrap();
        assert!(restore().is_err());
        assert!(!dest.exists());
        f.call("select",&["--profile","default"]).unwrap();
        restore().unwrap();
        assert_eq!(fs::read(dest.join("SAVE001.sav")).unwrap(),b"sample");
        assert_eq!(fs::read(dest.join("SAVE001.sav.svsquests.json")).unwrap(),fs::read(side).unwrap());
        assert!(restore().is_err());
        assert!(f.call("saves",&["restore","../other","--output",dest.to_str().unwrap()]).is_err());
    }
    #[test]
    fn snapshot_is_scoped_pins_disabled_slots_and_checks_stale_reviews() {
        let f = Fixture::new();
        let files = [f.archive("test.core", None), f.archive("test.a", Some("test.core")), f.archive("test.b", Some("test.core"))];
        let args = files.iter().map(|p| p.to_str().unwrap()).collect::<Vec<_>>();
        let initial = f.call("import", &args).unwrap();
        let rows = initial["packages"].as_array().unwrap();
        let sha = |id: &str| rows.iter().find(|r| r["id"] == id).unwrap()["sha256"].as_str().unwrap();
        let snap=|args:&[&str]| f.call("snapshot",args);
        let (a,b)=(sha("test.a"),sha("test.b"));
        f.call("move",&[b,a]).unwrap();
        f.call("disable",&[b]).unwrap();
        snap(&["save","first"]).unwrap();
        assert!(snap(&["save","first"]).is_err());
        let review=snap(&["diff","first"]).unwrap();
        f.call("remove",&[b]).unwrap();
        snap(&["save","second"]).unwrap();
        let diff=snap(&["diff","first","second"]).unwrap();
        assert_eq!(diff["before"]["releases"]["test.b"]["enabled"],false);
        assert!(diff["after"]["releases"]["test.b"].is_null());
        assert!(diff["restore"].is_null());
        assert!(snap(&["restore","first","--expect",review["restore"].as_str().unwrap()]).is_err());
        assert!(snap(&["restore","first"]).is_err());
        f.call("create",&["--profile","isolated"]).unwrap();
        assert_eq!(snap(&["list"]).unwrap()["names"],json!([]));
        f.call("select",&["--profile","default"]).unwrap();
        let diff=snap(&["diff","first"]).unwrap();
        let restore=["restore","first","--expect",diff["restore"].as_str().unwrap()];
        let dir=f.0.join("library");
        let frame=dir.join("envelopes").join(b);
        let bytes=fs::read(&frame).unwrap();
        let prior=fs::read(dir.join("library.json")).unwrap();
        fs::write(&frame,b"invalid").unwrap();
        assert!(snap(&restore).is_err());
        assert_eq!(fs::read(dir.join("library.json")).unwrap(),prior);
        fs::write(frame,bytes).unwrap();
        snap(&restore).unwrap();
        let same=snap(&["diff","first"]).unwrap();
        assert_eq!(same["equal"],true);
        assert!(snap(&["delete","first","--expect",same["restore"].as_str().unwrap()]).is_err());
        snap(&["delete","first","--expect",same["delete"].as_str().unwrap()]).unwrap();
        f.call("add",&[b]).unwrap();
        assert_eq!(f.call("list",&[]).unwrap()["order"],json!(["test.core","test.b","test.a"]));
    }
    #[test]
    fn priority_survives_reopen_toggle_and_reimport_but_not_exclusion() {
        let f = Fixture::new();
        let files = [f.archive("test.core", None), f.archive("test.a", Some("test.core")), f.archive("test.b", Some("test.core"))];
        let args = files.iter().map(|p| p.to_str().unwrap()).collect::<Vec<_>>();
        let initial = f.call("import", &args).unwrap();
        let rows = initial["packages"].as_array().unwrap();
        let sha = |id: &str| rows.iter().find(|r| r["id"] == id).unwrap()["sha256"].as_str().unwrap();
        let list = || f.call("list", &[]).unwrap();
        assert_eq!(list()["order"], json!(["test.core","test.a","test.b"]));
        assert!(f.call("move", &[sha("test.a"), sha("test.core")]).is_err());
        assert!(f.call("disable", &[sha("test.core")]).is_err());
        f.call("move", &[sha("test.b"), sha("test.a")]).unwrap();
        f.call("disable", &[sha("test.b")]).unwrap();
        assert_eq!(list()["order"], json!(["test.core","test.a"]));
        let status = f.call("status", &[]).unwrap();
        let entry = status["packages"].as_array().unwrap().iter().find(|r| r["id"] == "test.b").unwrap();
        assert_eq!(entry["disabled"], true);
        assert_eq!(entry["active"], false);
        f.call("add", &[sha("test.b")]).unwrap();
        assert_eq!(f.call("import", &args).unwrap()["added_bytes"], 0);
        assert_eq!(list()["order"], json!(["test.core","test.b","test.a"]));
        f.call("create", &["--profile", "other"]).unwrap();
        assert_eq!(list()["order"], json!([]));
        f.call("select", &["--profile", "default"]).unwrap();
        f.call("disable", &[sha("test.b")]).unwrap();
        f.call("remove", &[sha("test.b")]).unwrap();
        f.call("add", &[sha("test.b")]).unwrap();
        assert_eq!(list()["order"], json!(["test.core","test.a","test.b"]));
    }

    #[test]
    fn interrupted_publish_keeps_only_indexed_objects_and_preserves_unrelated_directories() {
        let t = Fixture::new();
        fs::create_dir(t.0.join("library")).unwrap();
        let foreign = t.0.join("library/keep.txt");
        fs::write(&foreign, b"keep").unwrap();
        assert!(t.call("status", &[]).is_err());
        assert_eq!(fs::read(&foreign).unwrap(), b"keep");
        fs::remove_file(foreign).unwrap();
        let source = t.archive("sample.asset", None);
        t.call("import", &[source.to_str().unwrap()]).unwrap();
        let (store, index) = Store::open(&t.0.join("library")).unwrap();
        let kept = format!(
            "objects/{}",
            index.objects().unwrap().keys().next().unwrap()
        );
        let extra = format!("objects/{}", "a".repeat(64));
        let pending = store.begin().unwrap();
        fs::write(store.entry(&extra).unwrap(), b"orphan").unwrap();
        fs::write(
            pending.join("publish.json"),
            serde_json::to_vec(&[&extra, &kept]).unwrap(),
        )
        .unwrap();
        drop(store);
        t.call("verify", &[]).unwrap();
        assert!(!pending.exists());
        assert!(!t.0.join("library").join(extra).exists());
        assert!(t.0.join("library").join(kept).is_file());
    }
}
