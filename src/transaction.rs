use crate::{backup, package, plan};
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::{self, File},
    io::{self, Write},
    path::{Component, Path, PathBuf},
    time::{SystemTime, UNIX_EPOCH},
};

type Result<T> = std::result::Result<T, String>;

pub(crate) mod review;

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
struct FileId {
    volume: u64,
    index: String,
}

#[cfg(windows)]
fn identity(path: &Path) -> Result<FileId> {
    use std::ffi::c_void;
    use std::os::windows::{fs::OpenOptionsExt, io::AsRawHandle};
    #[repr(C)]
    struct FileIdInfo {
        volume: u64,
        id: [u8; 16],
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetFileInformationByHandleEx(
            handle: *mut c_void,
            class: i32,
            info: *mut c_void,
            bytes: u32,
        ) -> i32;
    }
    let file = File::options()
        .access_mode(0x80)
        .share_mode(7)
        .custom_flags(0x02200000)
        .open(path)
        .map_err(at(path))?;
    let mut info = FileIdInfo {
        volume: 0,
        id: [0; 16],
    };
    // FILE_ID_INFO (18) contains the volume serial and the NTFS 128-bit file ID.
    let result = unsafe {
        GetFileInformationByHandleEx(
            file.as_raw_handle(),
            18,
            std::ptr::addr_of_mut!(info).cast(),
            size_of::<FileIdInfo>() as u32,
        )
    };
    if result == 0 {
        return Err(at(path)(io::Error::last_os_error()));
    }
    Ok(FileId {
        volume: info.volume,
        index: format!("{:032x}", u128::from_le_bytes(info.id)),
    })
}

#[cfg(unix)]
fn identity(path: &Path) -> Result<FileId> {
    use std::os::unix::fs::MetadataExt;
    let m = plan::metadata(path)?;
    Ok(FileId {
        volume: m.dev(),
        index: format!("{:032x}", m.ino()),
    })
}

// Publish a flushed file or a prepared directory in a single same-volume operation.
// On Windows MOVEFILE_WRITE_THROUGH without REPLACE_EXISTING also rejects an occupied name.
#[cfg(windows)]
pub(crate) fn move_new(from: &Path, to: &Path) -> Result<()> {
    use std::os::windows::ffi::OsStrExt;
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn MoveFileExW(from: *const u16, to: *const u16, flags: u32) -> i32;
    }
    // Rust's canonical directory path includes the Windows extended-length prefix.
    // Resolve only the parent because the destination itself must not exist yet.
    let wide = |p: &Path| -> Result<Vec<u16>> {
        let parent = p.parent().ok_or("missing publication directory")?;
        let path = fs::canonicalize(parent).map_err(at(parent))?
            .join(p.file_name().ok_or("missing publication filename")?);
        Ok(path.as_os_str()
            .encode_wide()
            .chain(Some(0))
            .collect())
    };
    let source = wide(from)?;
    let destination = wide(to)?;
    if unsafe { MoveFileExW(source.as_ptr(), destination.as_ptr(), 8) } == 0 {
        return Err(at(to)(io::Error::last_os_error()));
    }
    Ok(())
}

#[cfg(not(windows))]
pub(crate) fn move_new(_: &Path, _: &Path) -> Result<()> {
    Err("this release applies profiles on Windows".into())
}

#[cfg(feature = "interruption-probe")]
fn pause_after_first_file(path: &str) -> Result<()> {
    if std::env::var("SVS_MANAGER_PAUSE_AFTER_FIRST_FILE").as_deref() != Ok("1") {
        return Ok(());
    }
    let event = json!({"event": "first_file_published", "pid": std::process::id(), "path": path});
    let mut output = io::stdout().lock();
    writeln!(output, "{event}")
        .and_then(|_| output.flush())
        .map_err(|e| format!("publish interruption checkpoint: {e}"))?;
    // The test controller terminates this process while the receipt is incomplete.
    loop {
        std::thread::park();
    }
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Target {
    path: String,
    action: String,
    size: u64,
    sha256: String,
    identity: FileId,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Receipt {
    format: u32,
    stand: PathBuf,
    profile: PathBuf,
    transaction: String,
    plan_sha256: String,
    backup_sha256: String,
    targets: Vec<Target>,
    created_dirs: Vec<String>,
    directory_ids: BTreeMap<String, FileId>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    library: Option<LibrarySelection>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct LibrarySelection {
    #[serde(default,skip_serializing_if="Option::is_none")]
    pub diagnostic: Option<bool>,
    #[serde(default,skip_serializing_if="Option::is_none")]
    pub settings_revision: Option<String>,
    #[serde(default,skip_serializing_if="BTreeMap::is_empty")]
    pub choices: BTreeMap<String,String>,
    pub root: PathBuf,
    pub profile: String,
    pub packages: BTreeMap<String, String>,
}

#[derive(Default, Serialize)]
pub(crate) struct LibraryJournal {
    pub state: &'static str,
    pub selection: Option<LibrarySelection>,
    pub transaction: Option<String>,
    pub directory: Option<PathBuf>,
    pub created_files: usize,
    pub present_files: usize,
}

#[derive(Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
struct Pointer {
    transaction: String,
    receipt_sha256: String,
}

#[derive(Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
struct Owner {
    profile: PathBuf,
    pointer: Pointer,
}

fn at(path: &Path) -> impl Fn(io::Error) -> String + '_ {
    move |err| format!("{}: {err}", path.display())
}

fn exists(path: &Path) -> Result<bool> {
    match fs::symlink_metadata(path) {
        Ok(_) => {
            plan::metadata(path)?;
            Ok(true)
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(at(path)(e)),
    }
}

pub(crate) fn plain(path: &Path) -> Result<PathBuf> {
    let path = std::path::absolute(path).map_err(at(path))?;
    if path.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(format!("unexpected parent component: {}", path.display()));
    }
    for ancestor in path.ancestors() {
        exists(ancestor)?;
    }
    Ok(path)
}

fn read_json<T: DeserializeOwned>(p: &Path) -> Result<T> {
    plan::metadata(p)?;
    serde_json::from_slice(&fs::read(p).map_err(at(p))?)
        .map_err(|e| format!("{}: {e}", p.display()))
}

fn serialise<T: Serialize>(v: &T) -> Result<Vec<u8>> {
    let mut bytes = serde_json::to_vec_pretty(v).map_err(|e| e.to_string())?;
    bytes.push(b'\n');
    Ok(bytes)
}

pub(crate) fn new_file(path: &Path, bytes: &[u8]) -> Result<()> {
    let mut f = File::create_new(path).map_err(at(path))?;
    f.write_all(bytes)
        .and_then(|_| f.sync_all())
        .map_err(at(path))
}

pub(crate) fn id() -> String {
    let time = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    format!("{time:032x}-{:08x}", std::process::id())
}

pub(crate) fn valid_id(id: &str) -> bool {
    id.len() == 41
        && id.as_bytes()[32] == b'-'
        && id
            .bytes()
            .enumerate()
            .all(|(i, b)| i == 32 || b.is_ascii_hexdigit())
}

fn marker(path: &Path) -> Result<()> {
    if !exists(path)? {
        new_file(path, b"1\n")?;
    }
    Ok(())
}

pub(crate) struct Location {
    pub(crate) stand: PathBuf,
    pub(crate) profile: PathBuf,
    owner: PathBuf,
    _lock: File,
    profile_lock: Option<File>,
    _parents: Vec<File>,
}

impl Location {
    pub(crate) fn open(stand: &Path, profile: &Path, init: bool) -> Result<Self> {
        Self::open_locked(stand, profile, init, false)
    }

    pub(crate) fn open_preview(stand: &Path, profile: &Path) -> Result<Self> {
        Self::open_locked(stand, profile, false, true)
    }

    fn lock_profile(path: &Path, create: bool) -> Result<File> {
        let file = File::options()
            .read(true)
            .write(create)
            .create(create)
            .truncate(false)
            .open(path)
            .map_err(at(path))?;
        file.try_lock()
            .map_err(|e| format!("profile transaction is busy: {e}"))?;
        Ok(file)
    }

    // Keep the stand locked across validation and publication. A rejected
    // first switch in a fresh store must leave even profile.lock absent.
    pub(crate) fn lock_for_write(&mut self) -> Result<()> {
        if self.profile_lock.is_none() {
            if !exists(&self.profile)? {
                fs::create_dir_all(&self.profile).map_err(at(&self.profile))?;
                self._parents.extend(backup::pin_directories(&self.profile)?);
            }
            self.profile_lock = Some(Self::lock_profile(&self.profile.join("profile.lock"), true)?);
        }
        Ok(())
    }

    fn open_locked(stand: &Path, profile: &Path, init: bool, read_only: bool) -> Result<Self> {
        let stand = plain(stand)?;
        let profile = plain(profile)?;
        // Compare resolved ancestor identities, also when a caller changes drive-letter casing.
        let stand_id = identity(&stand)?;
        let parent = profile
            .ancestors()
            .find(|p| p.exists())
            .ok_or("missing profile parent")?;
        if parent
            .ancestors()
            .any(|p| identity(p).is_ok_and(|v| v == stand_id))
        {
            return Err("profile must be outside the stand".into());
        }
        if profile.exists() {
            let prof_id = identity(&profile)?;
            if stand
                .ancestors()
                .any(|p| identity(p).is_ok_and(|v| v == prof_id))
            {
                return Err("profile must not contain the stand".into());
            }
        }
        if identity(parent)?.volume != stand_id.volume {
            return Err("profile and stand must share a volume for atomic publication".into());
        }
        let mut parents = backup::pin_directories(&stand)?;
        plan::verify_stand(&stand)?;
        let mark = stand.join(".svs-test-stand");
        let lock = File::open(&mark).map_err(at(&mark))?;
        lock.try_lock()
            .map_err(|e| format!("stand transaction is busy: {e}"))?;
        // A terminated character run releases its OS lock before its saved directories
        // have been returned. Never install a profile into that temporary view.
        if stand.join(".svs-editor-client").is_file()
            && stand.parent().is_some_and(|p| p.join("character-session").exists())
        {
            return Err("interrupted character run: restore the stand with CharacterStand.ps1 -RecoverSharedStand".into());
        }
        if init {
            fs::create_dir_all(&profile).map_err(at(&profile))?;
        }
        // A read-only query on a new store must not create a history directory.
        let profile_parent = if read_only && !profile.exists() {parent} else {profile.as_path()};
        parents.extend(backup::pin_directories(profile_parent)?);
        let lock_path = profile.join("profile.lock");
        // A catalog can be previewed even before its first selection. The
        // stand lock is already held; a first preview need not create a store lock.
        let profile_lock = if exists(&lock_path)? || !read_only {
            Some(Self::lock_profile(&lock_path, !read_only)?)
        } else {
            None
        };
        let stand = fs::canonicalize(&stand).map_err(at(&stand))?;
        let mut physical_profile = fs::canonicalize(profile_parent).map_err(at(profile_parent))?;
        if profile_parent != profile { physical_profile.push(profile.strip_prefix(profile_parent).map_err(|e| e.to_string())?); }
        let profile = physical_profile;
        let owner = stand
            .parent()
            .ok_or("stand cannot be a volume root")?
            .join(format!(
                ".svs-manager-{}-{}.owner.json",
                stand_id.volume, stand_id.index
            ));
        Ok(Self {
            stand,
            profile,
            owner,
            _lock: lock,
            profile_lock,
            _parents: parents,
        })
    }

    /// Only a published, complete transaction is an active package profile.
    pub(crate) fn active_plan(&self) -> Result<Option<String>> {
        Ok(self.active_profile()?.map(|active| active.plan_sha256))
    }

    pub(crate) fn library_journal(&self) -> Result<LibraryJournal> {
        let owner_exists = exists(&self.owner)?;
        let owner: Owner = if owner_exists {
            let current: Owner = read_json(&self.owner)?;
            if current.profile != self.profile {
                return Ok(LibraryJournal { state: "foreign", ..Default::default() });
            }
            current
        } else {
            let pointer = self.profile.join("transaction.json");
            if !exists(&pointer)? { return Ok(LibraryJournal {state:"idle", ..Default::default()}); }
            Owner {profile: self.profile.clone(), pointer: read_json(&pointer)?}
        };
        let (receipt, dir) = self.committed(&owner)?;
        let state = if !owner_exists && exists(&dir.join("rolled_back"))? {
            "rolled_back"
        } else if owner_exists && exists(&dir.join("applied"))? && !exists(&dir.join("rolling_back"))? {
            "applied"
        } else { "interrupted" };
        Ok(LibraryJournal {state, selection:receipt.library, transaction:Some(receipt.transaction),
            directory: Some(dir), created_files:receipt.targets.iter().filter(|t| t.action == "create").count(),
            present_files:receipt.targets.iter().filter(|t| t.action == "present").count()})
    }

    pub(crate) fn active_profile(&self) -> Result<Option<ActiveProfile>> {
        if !exists(&self.owner)? {
            return Ok(None);
        }
        let owner: Owner = read_json(&self.owner)?;
        let (receipt, txn) = self.committed(&owner)?;
        if !exists(&txn.join("applied"))?
            || exists(&txn.join("rolling_back"))?
            || exists(&txn.join("rolled_back"))?
        {
            return Err("interrupted transaction: run rollback for this profile store".into());
        }
        let base = baseline(self, &txn, &receipt, true)?;
        let created = receipt
            .targets
            .into_iter()
            .filter(|file| file.action == "create")
            .map(|file| (file.path, file.sha256))
            .collect();
        Ok(Some(ActiveProfile {
            plan_sha256: receipt.plan_sha256,
            base,
            created,
        }))
    }

    fn committed(&self, own: &Owner) -> Result<(Receipt, PathBuf)> {
        if own.profile != self.profile || !valid_id(&own.pointer.transaction) {
            return Err("active transaction belongs to a different profile".into());
        }
        let txn = self
            .profile
            .join("transactions")
            .join(&own.pointer.transaction);
        let _pins = backup::pin_directories(&txn)?;
        let file = txn.join("receipt.json");
        let actual: Pointer = read_json(&self.profile.join("transaction.json"))?;
        if actual != own.pointer || package::sha256_file(&file)? != actual.receipt_sha256 {
            return Err("transaction pointer or receipt digest mismatch".into());
        }
        let receipt: Receipt = read_json(&file)?;
        if receipt.format != 1
            || receipt.transaction != actual.transaction
            || receipt.profile != self.profile
            || receipt.stand != self.stand
        {
            return Err("transaction receipt is bound to another stand or profile".into());
        }
        Ok((receipt, txn))
    }
}

pub(crate) struct ActiveProfile {
    pub(crate) plan_sha256: String,
    pub(crate) base: backup::Backup,
    pub(crate) created: Vec<(String, String)>,
}

fn validate_file(path: &Path, item: &Target) -> Result<()> {
    if !plan::metadata(path)?.is_file()
        || identity(path)? != item.identity
        || fs::metadata(path).map_err(at(path))?.len() != item.size
        || package::sha256_file(path)? != item.sha256
    {
        return Err(format!("target was replaced or changed: {}", item.path));
    }
    Ok(())
}

fn receipt_backup(loc: &Location, txn: &Path, r: &Receipt) -> Result<backup::Backup> {
    let dir = txn.join("backup");
    if r.library.is_some() {
        backup::shared::verify(&dir, &loc.profile.join(backup::shared::OBJECTS), &r.backup_sha256, false)
    } else {
        backup::verify_pinned(&dir, &r.backup_sha256)
    }
}

fn publish_backup(loc: &Location, txn: &Path, r: &Receipt) -> Result<()> {
    if r.library.is_some() {
        backup::shared::publish_committed(&txn.join("backup"), &loc.profile.join(backup::shared::OBJECTS), &r.backup_sha256)?;
    }
    Ok(())
}

fn baseline(loc: &Location, txn: &Path, r: &Receipt, complete: bool) -> Result<backup::Backup> {
    let base = receipt_backup(loc, txn, r)?;
    let sources: BTreeMap<_, _> = base
        .targets
        .iter()
        .map(|t| (t.path.as_str(), t.previous.as_str()))
        .collect();
    if sources.len() != r.targets.len() {
        return Err("backup target list differs from the receipt".into());
    }
    let mut allowed = Vec::new();
    for t in &r.targets {
        package::validate_path(&t.path)?;
        let prev = if t.action == "create" {
            "absent"
        } else if t.action == "present" {
            "file"
        } else {
            return Err("invalid action".into());
        };
        if sources.get(t.path.as_str()) != Some(&prev) {
            return Err("backup contradicts planned target".into());
        }
        if t.action == "create" {
            allowed.push(t.path.clone());
        }
    }
    backup::verify_base(&loc.stand, &base, &allowed, &r.created_dirs)?;
    for dir in &r.created_dirs {
        package::validate_path(&format!("{dir}/probe"))?;
        let path = loc.stand.join(dir);
        if exists(&path)? {
            if !plan::metadata(&path)?.is_dir()
                || r.directory_ids.get(dir) != Some(&identity(&path)?)
            {
                return Err(format!("destination directory was replaced: {dir}"));
            }
        } else if complete {
            return Err(format!("missing installed directory: {dir}"));
        }
    }
    for target in &r.targets {
        let p = loc.stand.join(&target.path);
        if exists(&p)? {
            validate_file(&p, target)?
        } else if complete || target.action == "present" {
            return Err(format!("missing installed file: {}", target.path));
        }
    }
    Ok(base)
}

fn report(r: &Receipt, txn: &Path, status: &str) -> Value {
    json!({"status":status,"transaction":r.transaction,"stand":r.stand,"profile":r.profile,
        "backup_dir":txn.join("backup"),"backup_sha256":r.backup_sha256,"plan_sha256":r.plan_sha256,
        "created_files":r.targets.iter().filter(|t|t.action=="create").count(),
        "present_files":r.targets.iter().filter(|t|t.action=="present").count()})
}

// A terminated publication can leave verified files in its private staging
// tree. They have never reached the client and are not rollback history.
fn finish_rollback(r: &Receipt, txn: &Path) -> Result<()> {
    if r.library.is_some() {
        let stage = txn.join("stage");
        for target in r.targets.iter().filter(|t| t.action == "create") {
            let file = plain(&stage.join(&target.path))?;
            if exists(&file)? {
                let _parents = backup::pin_directories(file.parent().unwrap())?;
                validate_file(&file, target)?;
                fs::remove_file(&file).map_err(at(&file))?;
            }
        }
        let draft = r.profile.join(format!(".library-preparing-{}", r.transaction));
        if exists(&draft)? { fs::remove_dir(&draft).map_err(at(&draft))?; }
    }
    marker(&txn.join("rolled_back"))
}

fn restore(loc: &Location, r: &Receipt, txn: &Path) -> Result<Value> {
    publish_backup(loc, txn, r)?;
    let base = baseline(loc, txn, r, false)?;
    let mut removals = Vec::new();
    for t in r.targets.iter().rev().filter(|t| t.action == "create") {
        let p = loc.stand.join(&t.path);
        if exists(&p)? {
            removals.push((t, p));
        }
    }
    if !removals.is_empty() {
        let claims = plan::stand_svsfix_claims(&loc.stand)?;
        for (target, _) in &removals {
            if let Some(claim) = plan::svsfix_conflict(&claims, &target.path.to_lowercase()) {
                return Err(format!(
                    "rollback ownership conflict: local.svsfix at {claim} (package path: {})",
                    target.path
                ));
            }
        }
    }
    let mut checked = Vec::new();
    for (target, path) in removals {
        checked.push(review::Removal::prepare(&path, &target.identity, &target.sha256)?);
    }
    marker(&txn.join("rolling_back"))?;
    for removal in checked {
        removal.commit()?;
    }
    for dir in r.created_dirs.iter().rev() {
        let p = loc.stand.join(dir);
        if exists(&p)? {
            let _pins = backup::pin_directories(p.parent().unwrap())?;
            if r.directory_ids.get(dir) != Some(&identity(&p)?) {
                return Err(format!("directory identity changed: {dir}"));
            }
            fs::remove_dir(&p).map_err(at(&p))?;
        }
    }
    backup::verify_restored(&loc.stand, &base)?;
    finish_rollback(r, txn)?;
    if exists(&loc.owner)? {
        fs::remove_file(&loc.owner).map_err(at(&loc.owner))?;
    }
    Ok(report(r, txn, "rolled_back"))
}

pub fn rollback(stand: &Path, profile: &Path) -> Result<Value> {
    let loc = Location::open(stand, profile, false)?;
    let report = rollback_locked(&loc)?;
    crate::profiles::after_rollback(&loc)?;
    Ok(report)
}

pub(crate) fn rollback_locked(loc: &Location) -> Result<Value> {
    let owner_present = exists(&loc.owner)?;
    let owner = if owner_present {
        read_json(&loc.owner)?
    } else {
        Owner {
            profile: loc.profile.clone(),
            pointer: read_json(&loc.profile.join("transaction.json"))?,
        }
    };
    let (r, txn) = loc.committed(&owner)?;
    if !owner_present {
        // Crashes before owner publication cannot have changed the stand. A finished rollback is idempotent.
        publish_backup(loc, &txn, &r)?;
        let b = receipt_backup(loc, &txn, &r)?;
        backup::verify_restored(&loc.stand, &b)?;
        finish_rollback(&r, &txn)?;
        return Ok(report(&r, &txn, "rolled_back"));
    }
    restore(loc, &r, &txn)
}

fn fresh_plan(
    stand: &Path,
    input: &[u8],
    packages: &[package::Package],
) -> Result<plan::InstallPlan> {
    let saved: Value = serde_json::from_slice(input).map_err(|e| e.to_string())?;
    let requested: Vec<String> =
        serde_json::from_value(saved["requested"].clone()).map_err(|e| e.to_string())?;
    let plan = plan::create(stand, packages, &requested)?;
    check_saved_plan(stand, saved, &plan)?;
    Ok(plan)
}

pub(crate) fn check_saved_plan(
    stand: &Path,
    mut saved: Value,
    plan: &plan::InstallPlan,
) -> Result<()> {
    let path = Path::new(saved["stand"].as_str().ok_or("saved plan has no stand")?);
    if !path.is_absolute() || fs::canonicalize(path).map_err(at(path))? != stand {
        return Err("saved plan names another stand".into());
    }
    let fresh = serde_json::to_value(plan).map_err(|e| e.to_string())?;
    saved["stand"] = fresh["stand"].clone();
    if saved != fresh {
        return Err("saved plan differs from the current stand or supplied packages".into());
    }
    Ok(())
}

/// Export the selected package tree for a private run, without modifying the game client.
pub(crate) fn stage(
    stand: &Path,
    output: &Path,
    install: &plan::InstallPlan,
    packages: &[package::Package],
    archives: &[PathBuf],
) -> Result<()> {
    let output = plain(output)?;
    let parent = output.parent().ok_or("missing output parent")?;
    let _parent_handles = backup::pin_directories(parent)?;
    let stand_id = identity(stand)?;
    for ancestor in parent.ancestors() {
        if identity(ancestor)? == stand_id {
            return Err("stage output must be outside the stand".into());
        }
    }
    if exists(&output)? {
        return Err(format!("stage output already exists: {}", output.display()));
    }
    let temp = parent.join(format!(".svs-stage-{}", id()));
    fs::create_dir(&temp).map_err(at(&temp))?;
    let publish = || -> Result<()> {
        {
            let _temp_handles = backup::pin_directories(&temp)?;
            for step in &install.steps {
                let i = packages.iter().position(|pkg| pkg.manifest.id == step.id)
                    .ok_or("missing selected package")?;
                package::stage_package(&archives[i], &packages[i], &temp)?;
            }
        }
        move_new(&temp, &output)
    };
    if let Err(error) = publish() {
        fs::remove_dir_all(&temp).map_err(|cleanup|
            format!("{error}; cleanup {}: {cleanup}", temp.display()))?;
        return Err(error);
    }
    Ok(())
}

pub fn apply(
    stand: &Path,
    profile: &Path,
    saved_plan: &Path,
    archives: &[PathBuf],
) -> Result<Value> {
    let mut loc = Location::open_preview(stand, profile)?;
    let input = fs::read(saved_plan).map_err(at(saved_plan))?;
    let packages = archives
        .iter()
        .map(|p| package::read_package(p))
        .collect::<Result<Vec<_>>>()?;
    if !exists(&loc.owner)? {
        let plan=fresh_plan(&loc.stand,&input,&packages)?;
        crate::space::installation(&loc,&input,&plan,None,&backup::current(&loc.stand)?)?.ensure()?;
    }
    loc.lock_for_write()?;
    apply_locked(&loc, &input, archives, &packages)
}

pub(crate) fn apply_locked(
    loc: &Location,
    input: &[u8],
    archives: &[PathBuf],
    packages: &[package::Package],
) -> Result<Value> {
    let plan_hash = format!("{:x}", Sha256::digest(input));
    if exists(&loc.owner)? {
        let owner: Owner = read_json(&loc.owner)?;
        let (r, txn) = loc.committed(&owner)?;
        if exists(&txn.join("rolling_back"))? || exists(&txn.join("rolled_back"))? {
            restore(loc, &r, &txn)?;
        } else if r.plan_sha256 == plan_hash && exists(&txn.join("applied"))? {
            let recorded: Value = serde_json::from_slice(input).map_err(|e| e.to_string())?;
            let needed = recorded["steps"].as_array().ok_or("missing plan steps")?;
            for step in needed {
                if !packages.iter().any(|p| {
                    Some(p.archive_sha256.as_str()) == step["archive_sha256"].as_str()
                        && Some(p.manifest.id.as_str()) == step["id"].as_str()
                }) {
                    return Err("required archive does not match the installed transaction".into());
                }
            }
            baseline(loc, &txn, &r, true)?;
            return Ok(report(&r, &txn, "applied"));
        } else {
            return Err(
                "profile already has an active or interrupted transaction; roll it back first"
                    .into(),
            );
        }
    }
    let plan = fresh_plan(&loc.stand, input, packages)?;
    crate::space::installation(loc,input,&plan,None,&backup::current(&loc.stand)?)?.ensure()?;
    install_plan(loc, input, &plan, None, |step, stage| {
        let index = packages.iter().position(|p| p.manifest.id == step.id)
            .ok_or("missing verified input")?;
        package::stage_package(&archives[index], &packages[index], stage)
    })
}

// Until the pointer is published, nothing on the stand belongs to this directory.
struct Preparation<'a> { path: &'a Path, marker: Option<PathBuf>, published: bool }
impl Drop for Preparation<'_> {
    fn drop(&mut self) {
        if (self.published || fs::remove_dir_all(self.path).is_ok()) && let Some(marker) = &self.marker {
            let _ = fs::remove_dir(marker);
        }
    }
}

// The empty marker is created before staging and encodes the exact directory
// owned by the draft. Recover only under the stand and profile locks. A
// published pointer always takes precedence, including before owner publication.
pub(crate) fn recover_library_preparation(profile: &Path) -> Result<usize> {
    let mut cleaned = 0;
    let pointer = profile.join("transaction.json");
    let current = if exists(&pointer)? { Some(read_json::<Pointer>(&pointer)?.transaction) } else { None };
    for entry in fs::read_dir(profile).map_err(at(profile))? {
        let entry = entry.map_err(at(profile))?;
        let name = entry.file_name();
        let Some(id) = name.to_str().and_then(|n| n.strip_prefix(".library-preparing-")) else { continue; };
        let marker = plain(&entry.path())?;
        if !valid_id(id) || !plan::metadata(&marker)?.is_dir() || fs::read_dir(&marker).map_err(at(&marker))?.next().is_some() {
            return Err(format!("Invalid library preparation marker: {}", marker.display()));
        }
        let txn = plain(&profile.join("transactions").join(id))?;
        if current.as_deref() != Some(id) && exists(&txn)? && !exists(&txn.join("applied"))? && !exists(&txn.join("rolled_back"))? {
            fs::remove_dir_all(&txn).map_err(at(&txn))?;
        }
        fs::remove_dir(&marker).map_err(at(&marker))?;
        cleaned += 1;
    }
    Ok(cleaned)
}

// Only completed library receipts in this locked history are eligible. Their
// manifest bytes and the digest saved by the original installer stay valid.
/// Read-only verification for maintenance. No assumption that the last
/// transaction points to the lexically newest directory (clock adjustments).
pub(crate) fn cleanup_snapshot(loc: &Location, id: &str) -> Result<(PathBuf, backup::Backup)> {
    if !valid_id(id) {
        return Err("Invalid transaction name".into());
    }
    let txn = plain(&loc.profile.join("transactions").join(id))?;
    let _guards = backup::pin_directories(&txn)?;
    let receipt: Receipt = read_json(&txn.join("receipt.json"))?;
    if receipt.format != 1 || receipt.transaction != id || receipt.profile != loc.profile
        || receipt.stand != loc.stand || !exists(&txn.join("rolled_back"))?
        || package::sha256_file(&plain(&txn.join("plan.json"))?)? != receipt.plan_sha256
    {
        return Err(format!("Unfinished or invalid historical transaction: {id}"));
    }
    let owner = receipt.library.as_ref().ok_or("Unexpected non-library history")?;
    Ok((owner.root.clone(), receipt_backup(loc, &txn, &receipt)?))
}

fn legacy_backups(loc:&Location,history:&Path,mut visit:impl FnMut(&Path,&str)->Result<()>) -> Result<()> {
    if !exists(history)? { return Ok(()); }
    let _pins=backup::pin_directories(history)?;
    for entry in fs::read_dir(history).map_err(at(history))? {
        let entry = entry.map_err(at(history))?;
        let name = entry.file_name();
        let Some(id) = name.to_str().filter(|id| valid_id(id)) else { continue };
        let txn = plain(&entry.path())?;
        let dir = txn.join("backup");
        if !exists(&txn.join("rolled_back"))? || !exists(&dir.join("files"))? { continue; }
        let _guards = backup::pin_directories(&txn)?;
        let receipt: Receipt = read_json(&txn.join("receipt.json"))?;
        if receipt.library.is_none() { continue; }
        if receipt.format != 1 || receipt.transaction != id || receipt.profile != loc.profile || receipt.stand != loc.stand {
            return Err(format!("historical receipt does not match its stand or transaction: {id}"));
        }
        visit(&dir,&receipt.backup_sha256)?;
    }
    Ok(())
}

pub(crate) fn migration_space(loc:&Location,drive:&mut crate::space::Drive,seen:&mut BTreeSet<String>)->Result<()> {
    let pool=loc.profile.join(backup::shared::OBJECTS);
    legacy_backups(loc,&loc.profile.join("transactions"),|dir,hash|{
        let snapshot=backup::shared::verify(dir,&pool,hash,false)?;
        for item in snapshot.files {
            if seen.insert(item.sha256.clone()) && !exists(&plain(&pool.join(&item.sha256))?)? {
                drive.file(crate::space::Kind::Rollback,item.size);
            }
        }
        drive.reserve(2);
        Ok(())
    })
}

pub(crate) fn install_plan(
    loc: &Location, input: &[u8], plan: &plan::InstallPlan, library: Option<LibrarySelection>,
    mut stage_step: impl FnMut(&plan::Step, &Path) -> Result<()>,
) -> Result<Value> {
    if exists(&loc.owner)? { return Err("The stand already has an active transaction".into()); }
    let plan_hash = format!("{:x}", Sha256::digest(input));
    let transaction = id();
    let history = loc.profile.join("transactions");
    if !exists(&history)? {
        fs::create_dir(&history).map_err(at(&history))?;
    }
    let _history = backup::pin_directories(&history)?;
    let txn = history.join(&transaction);
    let pool = loc.profile.join(backup::shared::OBJECTS);
    let draft_marker = if library.is_some() {
        recover_library_preparation(&loc.profile)?;
        legacy_backups(loc,&history,|dir,hash|backup::shared::adopt(dir,&pool,hash))?;
        let path = loc.profile.join(format!(".library-preparing-{transaction}"));
        fs::create_dir(&path).map_err(at(&path))?;
        Some(path)
    } else { None };
    fs::create_dir(&txn).map_err(at(&txn))?;
    let mut preparation = Preparation {path: &txn, marker: draft_marker, published: false};
    let _pinned = backup::pin_directories(&txn)?;
    let stage = txn.join("stage");
    let dirs = txn.join("directories");
    fs::create_dir(&stage).map_err(at(&stage))?;
    fs::create_dir(&dirs).map_err(at(&dirs))?;
    let paths = plan
        .steps
        .iter()
        .flat_map(|s| s.files.iter().map(|f| f.path.clone()))
        .collect::<Vec<_>>();
    let backup_dir = txn.join("backup");
    let base = if library.is_some() {
        backup::shared::create(&loc.stand, &backup_dir, &paths, &pool)?
    } else {
        backup::create(&loc.stand, &backup_dir, &paths)?
    };
    let backup_sha256 = package::sha256_file(&backup_dir.join("manifest.json"))?;
    if library.is_some() {
        backup::shared::verify(&backup_dir, &pool, &backup_sha256, true)?;
    } else {
        backup::verify_pinned(&backup_dir, &backup_sha256)?;
    }
    let mut targets = Vec::new();
    let mut missing = BTreeMap::new();
    let old_dirs: BTreeSet<_> = base.dirs.iter().map(|d| d.to_ascii_lowercase()).collect();
    for step in &plan.steps {
        stage_step(step, &stage)?;
        for file in &step.files {
            for (end, _) in file.path.match_indices('/') {
                let parent = &file.path[..end];
                if parent.starts_with("BepInEx/plugins/")
                    && !old_dirs.contains(&parent.to_ascii_lowercase())
                {
                    if let Some(other) =
                        missing.insert(parent.to_ascii_lowercase(), parent.to_owned())
                        && other != parent
                    {
                        return Err("inconsistent Windows directory spelling".into());
                    }
                }
            }
            let path = if file.action == "present" {
                loc.stand.join(&file.path)
            } else {
                stage.join(&file.path)
            };
            targets.push(Target {
                path: file.path.clone(),
                action: file.action.into(),
                sha256: file.sha256.clone(),
                size: file.size,
                identity: identity(&path)?,
            });
        }
    }
    let mut created_dirs: Vec<_> = missing.into_values().collect();
    created_dirs.sort_by_key(|s| (s.matches('/').count(), s.clone()));
    let mut directory_ids = BTreeMap::new();
    for (index, dir) in created_dirs.iter().enumerate() {
        let p = dirs.join(index.to_string());
        fs::create_dir(&p).map_err(at(&p))?;
        directory_ids.insert(dir.clone(), identity(&p)?);
    }
    let r = Receipt {
        format: 1,
        profile: loc.profile.clone(),
        stand: loc.stand.clone(),
        transaction: transaction.clone(),
        plan_sha256: plan_hash,
        backup_sha256,
        targets,
        created_dirs,
        directory_ids,
        library,
    };
    new_file(&txn.join("plan.json"), input)?;
    let receipt = txn.join("receipt.json");
    new_file(&receipt, &serialise(&r)?)?;
    let owner = Owner {
        profile: loc.profile.clone(),
        pointer: Pointer {
            transaction,
            receipt_sha256: package::sha256_file(&receipt)?,
        },
    };
    let pointer_tmp = txn.join("pointer.new");
    new_file(&pointer_tmp, &serialise(&owner.pointer)?)?;
    let pointer = loc.profile.join("transaction.json");
    if exists(&pointer)? {
        let previous: Pointer = read_json(&pointer)?;
        if !valid_id(&previous.transaction) {
            return Err("invalid previous transaction".into());
        }
        let prior = history.join(&previous.transaction);
        if !exists(&prior.join("rolled_back"))? {
            return Err("profile has an incomplete prior transaction; roll it back first".into());
        }
    }
    fs::rename(&pointer_tmp, &pointer).map_err(at(&pointer))?;
    preparation.published = true;
    let owner_tmp = txn.join("owner.new");
    new_file(&owner_tmp, &serialise(&owner)?)?;
    move_new(&owner_tmp, &loc.owner)?;
    let publish = || -> Result<()> {
        publish_backup(loc, &txn, &r)?;
        baseline(loc, &txn, &r, false)?;
        for (index, dir) in r.created_dirs.iter().enumerate() {
            let dest = loc.stand.join(dir);
            let _pins = backup::pin_directories(dest.parent().unwrap())?;
            move_new(&dirs.join(index.to_string()), &dest)?;
        }
        for t in &r.targets {
            if t.action == "create" {
                let dest = loc.stand.join(&t.path);
                let src = stage.join(&t.path);
                let _from = backup::pin_directories(src.parent().unwrap())?;
                let _to = backup::pin_directories(dest.parent().unwrap())?;
                validate_file(&src, t)?;
                move_new(&src, &dest)?;
                #[cfg(feature = "interruption-probe")]
                pause_after_first_file(&t.path)?;
            }
        }
        baseline(loc, &txn, &r, true)?;
        marker(&txn.join("applied"))
    };
    if let Err(error) = publish() {
        return Err(match restore(loc, &r, &txn) {
            Ok(_) => format!("install failed and was rolled back: {error}"),
            Err(recovery) => {
                format!("install failed: {error}; rollback needs attention: {recovery}")
            }
        });
    }
    Ok(report(&r, &txn, "applied"))
}

#[cfg(all(test, windows))]
mod tests {
    use super::*;
    #[test]
    fn recovery_discards_only_unpublished_library_data() {
        let root = std::env::temp_dir().join(format!("svs-library-journal-{}", id()));
        fs::create_dir(&root).unwrap();
        let history = root.join("transactions");
        fs::create_dir(&history).unwrap();
        let draft = id();
        let active = id();
        for key in [&draft, &active] {
            fs::create_dir(root.join(format!(".library-preparing-{key}"))).unwrap();
            fs::create_dir(history.join(key)).unwrap();
        }
        let dir = history.join(&active);
        let pointer = Pointer { transaction: active.clone(), receipt_sha256: "0".repeat(64) };
        fs::write(root.join("transaction.json"), serialise(&pointer).unwrap()).unwrap();
        assert_eq!(recover_library_preparation(&root).unwrap(), 2);
        assert_eq!(recover_library_preparation(&root).unwrap(), 0);
        assert!(!history.join(draft).exists());
        assert!(dir.is_dir());
        let path = "BepInEx/plugins/sample/file.bin";
        let staged = dir.join("stage").join(path);
        fs::create_dir_all(staged.parent().unwrap()).unwrap();
        fs::write(&staged, b"saved").unwrap();
        let receipt = Receipt {format: 1, stand:root.join("stand"), profile:root.clone(), transaction:active,
            plan_sha256:String::new(), backup_sha256:String::new(), targets:vec![Target {path:path.into(), action:"create".into(),
                size:5,sha256:package::sha256_file(&staged).unwrap(),identity:identity(&staged).unwrap()}],
            created_dirs:vec![], directory_ids:BTreeMap::new(), library:Some(LibrarySelection {diagnostic:None,settings_revision:None,root:root.join("library"), profile:"test".into(),packages:BTreeMap::new(),choices:BTreeMap::new()})};
        fs::write(&staged, b"other").unwrap();
        assert!(finish_rollback(&receipt,&dir).is_err());
        assert!(!dir.join("rolled_back").exists());
        fs::write(&staged, b"saved").unwrap();
        finish_rollback(&receipt,&dir).unwrap();
        assert!(!staged.exists());
        assert!(dir.join("rolled_back").is_file());
        fs::remove_dir_all(root).unwrap();
    }
}
