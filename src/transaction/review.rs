//! Resolve out-of-band edits only against a fresh view of a pinned transaction.
//! The evidence store is outside transactions so retiring old history cannot
//! discard the user's files. Data blobs have no executable extension.
use super::*;
use backup::{Backup, FileRecord};

#[derive(Serialize)]
struct Change<'a> {
    path: &'a str,
    kind: &'static str,
    before: Option<&'a FileRecord>,
    installed: Option<&'a FileRecord>,
    current: Option<&'a FileRecord>,
}

fn compare<'a>(
    base: &'a Backup,
    installed: &'a BTreeMap<String, FileRecord>,
    live: &'a Backup,
    ids: &BTreeMap<String, FileId>,
    r: &Receipt,
    complete: bool,
) -> Vec<Change<'a>> {
    let old: BTreeMap<_, _> = base.files.iter().map(|f| (f.path.as_str(), f)).collect();
    let now: BTreeMap<_, _> = live.files.iter().map(|f| (f.path.as_str(), f)).collect();
    let targets: BTreeMap<_, _> = r
        .targets
        .iter()
        .map(|t| (t.path.to_lowercase(), &t.identity))
        .collect();
    let paths: BTreeSet<_> = installed
        .keys()
        .map(String::as_str)
        .chain(now.keys().copied())
        .collect();
    paths
        .into_iter()
        .filter_map(|path| {
            let before = old.get(path).copied();
            let current = now.get(path).copied();
            let expected = installed.get(path);
            let kind = match (expected, current) {
                (None, Some(_)) => "added",
                (Some(_), None) if before.is_none() && !complete => return None,
                (Some(_), None) => "missing",
                (Some(a), Some(b)) if a != b => "changed",
                (Some(_), Some(_))
                    if targets
                        .get(&path.to_lowercase())
                        .is_some_and(|id| Some(*id) != ids.get(path)) =>
                {
                    "replaced"
                }
                _ => return None,
            };
            Some(Change {
                path,
                kind,
                before,
                installed: expected,
                current,
            })
        })
        .collect()
}

fn verified_copy(src: &Path, dest: Option<&Path>, record: &FileRecord) -> Result<()> {
    let src = plain(src)?;
    let _hold = backup::pin_directories(src.parent().ok_or("Missing source parent")?)?;
    let (size, digest) = backup::copy_and_hash(&src, dest)?;
    if size != record.size || digest != record.sha256 {
        return Err(format!(
            "SHA-256 · {} · Review again / Повторите проверку",
            record.path
        ));
    }
    Ok(())
}

fn archive(
    loc: &Location,
    txn: &Path,
    r: &Receipt,
    changes: &[Change],
    token: &str,
    manifest: &[u8],
    confirm: bool,
) -> Result<PathBuf> {
    let root = plain(&loc.profile.join("rollback-versions"))?;
    // Out-of-band edits cannot be predicted at install time. Check the
    // extra copies here, before publishing any part of the comparison.
    if !confirm {
        let mut budget = crate::space::Budget::default();
        let disk = budget.at(&root, "history")?;
        let mut seen = BTreeSet::new();
        for row in changes {
            for f in [row.installed, row.current].into_iter().flatten() {
                if seen.insert(&f.sha256)
                    && !exists(&plain(&root.join(format!("{}.bin", f.sha256)))?)?
                {
                    disk.file(crate::space::Kind::Rollback, f.size);
                }
            }
        }
        if !exists(&plain(&root.join(format!("{token}.json")))?)? {
            disk.file(crate::space::Kind::Metadata, manifest.len() as u64);
            disk.reserve(2);
        }
        budget.finish().ensure()?;
    }
    if !confirm && !exists(&root)? {
        fs::create_dir(&root).map_err(at(&root))?;
    }
    let _hold = backup::pin_directories(&root)?;
    let library = &r.library.as_ref().ok_or("Missing library selection")?.root;
    for row in changes {
        for (f, current) in [(row.installed, false), (row.current, true)] {
            let Some(f) = f else { continue };
            let dest = plain(&root.join(format!("{}.bin", f.sha256)))?;
            if !confirm && !exists(&dest)? {
                let src = if current {
                    loc.stand.join(row.path)
                } else if row.before.is_some() {
                    let pool = loc.profile.join(backup::shared::OBJECTS).join(&f.sha256);
                    if exists(&pool)? {
                        pool
                    } else {
                        txn.join("backup/files").join(row.path)
                    }
                } else {
                    library.join("objects").join(&f.sha256)
                };
                let temp = root.join(format!(".{}.tmp", id()));
                verified_copy(&src, Some(&temp), f)?;
                move_new(&temp, &dest)?;
            }
            verified_copy(&dest, None, f)?;
        }
    }
    let file = plain(&root.join(format!("{token}.json")))?;
    if !confirm && !exists(&file)? {
        let temp = root.join(format!(".{}.tmp", id()));
        new_file(&temp, manifest)?;
        move_new(&temp, &file)?;
    }
    if package::sha256_file(&file)? != token {
        return Err("Damaged review / Повреждён отчёт сравнения".into());
    }
    Ok(file)
}

// A checked path must not be swapped between the last hash and deletion.
// Open without sharing writes/deletes, then dispose this exact handle.
pub(super) struct Removal {
    path: PathBuf,
    file: File,
    _parents: Vec<File>,
}

impl Removal {
    #[cfg(windows)]
    pub(super) fn prepare(path: &Path, file_id: &FileId, hash: &str) -> Result<Self> {
        use std::os::windows::fs::OpenOptionsExt;
        let parents = backup::pin_directories(path.parent().ok_or("Missing destination parent")?)?;
        // GENERIC_READ | DELETE, FILE_SHARE_READ, FILE_FLAG_OPEN_REPARSE_POINT.
        let mut file = File::options()
            .access_mode(0x80010000)
            .share_mode(1)
            .custom_flags(0x00200000)
            .open(path)
            .map_err(at(path))?;
        let meta = plan::metadata(path)?;
        if !meta.is_file()
            || meta.permissions().readonly()
            || identity(path)? != *file_id
            || package::hash_reader(&mut file)?.1 != hash
        {
            return Err(format!(
                "File changed or read-only / Файл изменился или защищён от записи · {}",
                path.display()
            ));
        }
        Ok(Self {
            path: path.to_owned(),
            file,
            _parents: parents,
        })
    }

    #[cfg(windows)]
    pub(super) fn commit(self) -> Result<()> {
        use std::os::windows::io::AsRawHandle;
        #[link(name = "kernel32")]
        unsafe extern "system" {
            fn SetFileInformationByHandle(
                h: *mut std::ffi::c_void,
                kind: i32,
                info: *const std::ffi::c_void,
                len: u32,
            ) -> i32;
        }
        let delete = 1i32;
        if unsafe {
            SetFileInformationByHandle(
                self.file.as_raw_handle(),
                4,
                (&delete as *const i32).cast(),
                4,
            )
        } == 0
        {
            return Err(at(&self.path)(io::Error::last_os_error()));
        }
        Ok(())
    }

    #[cfg(not(windows))]
    pub(super) fn prepare(_: &Path, _: &FileId, _: &str) -> Result<Self> {
        Err("Windows stand required".into())
    }
    #[cfg(not(windows))]
    pub(super) fn commit(self) -> Result<()> {
        Err("Windows stand required".into())
    }
}

fn resolve(
    loc: &Location,
    r: &Receipt,
    txn: &Path,
    mut base: Backup,
    live: &Backup,
    ids: &BTreeMap<String, FileId>,
    keep: &BTreeSet<String>,
    token: &str,
    choices: &str,
    evidence: BTreeMap<String, String>,
) -> Result<()> {
    let versions = loc.profile.join("rollback-versions");
    let _hold = backup::pin_directories(&versions)?;
    let mut pins = Vec::new();
    // Keep the reviewed copies open until the transaction has finished.
    for (name, digest) in evidence {
        let mut f = package::plain_file(&plain(&versions.join(name))?)?;
        if package::hash_reader(&mut f)?.1 != digest {
            return Err("Archive changed / Архив изменился".into());
        }
        pins.push(f);
    }
    let mut desired: BTreeMap<_, _> = base.files.drain(..).map(|f| (f.path.clone(), f)).collect();
    for path in keep {
        desired.remove(path);
    }
    for f in &live.files {
        if keep.contains(&f.path) {
            desired.insert(
                f.path.clone(),
                FileRecord {
                    path: f.path.clone(),
                    size: f.size,
                    sha256: f.sha256.clone(),
                },
            );
        }
    }
    base.files = desired.into_values().collect();
    let wanted: BTreeMap<_, _> = base.files.iter().map(|f| (&f.path, f)).collect();
    let actual: BTreeMap<_, _> = live.files.iter().map(|f| (&f.path, f)).collect();
    let mut preserve: BTreeSet<_> = base.dirs.iter().cloned().collect();
    for dir in live.dirs.iter().filter(|d| !r.created_dirs.contains(d)) {
        preserve.insert(dir.clone());
    }
    for dir in &r.created_dirs {
        let prefix = format!("{dir}/");
        if base.files.iter().any(|f| f.path.starts_with(&prefix))
            || preserve.iter().any(|d| d.starts_with(&prefix))
        {
            preserve.insert(dir.clone());
        }
    }
    base.dirs = preserve.into_iter().collect();
    let remove: Vec<_> = live
        .files
        .iter()
        .filter(|f| wanted.get(&f.path).copied() != Some(*f))
        .collect();
    let restore: Vec<_> = base
        .files
        .iter()
        .filter(|f| actual.get(&f.path).copied() != Some(*f))
        .collect();
    let claims = plan::stand_svsfix_claims(&loc.stand)?;
    for f in remove.iter().chain(&restore) {
        if let Some(claim) = plan::svsfix_conflict(&claims, &f.path.to_lowercase()) {
            return Err(format!("local.svsfix · {claim} · {}", f.path));
        }
    }
    let mut budget = crate::space::Budget::default();
    let disk = budget.at(&versions, "history")?;
    for f in &restore {
        disk.file(crate::space::Kind::Temporary, f.size);
    }
    disk.file(
        crate::space::Kind::Metadata,
        serialise(keep)?.len() as u64 + choices.len() as u64,
    );
    disk.reserve(4);
    budget.finish().ensure()?;
    // Check and hold every removal before the first change. A locked or
    // read-only user file must not cause a half-applied rollback.
    for row in &live.files {
        if keep.contains(&row.path) {
            pins.push(package::plain_file(&plain(&loc.stand.join(&row.path))?)?);
        }
    }
    backup::verify_restored(&loc.stand, live)?;
    let mut pending = Vec::new();
    for f in remove {
        let p = plain(&loc.stand.join(&f.path))?;
        pending.push(Removal::prepare(&p, &ids[&f.path], &f.sha256)?);
    }
    // Prepare all original replacements outside the client before any mutation.
    let mut ready = Vec::new();
    for f in restore {
        let tmp = versions.join(format!(".{}.restore", id()));
        verified_copy(&versions.join(format!("{}.bin", f.sha256)), Some(&tmp), f)?;
        ready.push((tmp, f));
    }
    let log = versions.join(format!(
        "{token}-{choices_hash}.decision.json",
        choices_hash = format!("{:x}", Sha256::digest(choices.as_bytes()))
    ));
    let bytes = serialise(&json!({"review":token,"choices":choices,"keep":keep}))?;
    if !exists(&log)? {
        new_file(&log, &bytes)?;
    }
    if fs::read(plain(&log)?).map_err(at(&log))? != bytes {
        return Err("Invalid decision record".into());
    }
    marker(&txn.join("rolling_back"))?;
    for removal in pending {
        removal.commit()?;
    }
    for (tmp, f) in ready {
        let dest = plain(&loc.stand.join(&f.path))?;
        let _dir = backup::pin_directories(dest.parent().unwrap())?;
        verified_copy(&tmp, None, f)?;
        move_new(&tmp, &dest)?;
    }
    for dir in r
        .created_dirs
        .iter()
        .rev()
        .filter(|d| !base.dirs.contains(d))
    {
        let path = plain(&loc.stand.join(dir))?;
        if exists(&path)? {
            let _parent = backup::pin_directories(path.parent().unwrap())?;
            if r.directory_ids.get(dir) != Some(&identity(&path)?) {
                return Err(format!("Directory changed: {dir}"));
            }
            fs::remove_dir(&path).map_err(at(&path))?;
        }
    }
    backup::verify_restored(&loc.stand, &base)?;
    finish_rollback(r, txn)?;
    fs::remove_file(&loc.owner).map_err(at(&loc.owner))?;
    Ok(())
}

pub(crate) fn run(
    loc: &Location,
    journal: &LibraryJournal,
    preview: bool,
    decision: Option<&str>,
) -> Result<Option<Value>> {
    if !exists(&loc.owner)? {
        if journal.state != "interrupted" || decision.is_some() {
            return Err("No active rollback".into());
        }
        if preview {
            return Ok(Some(json!({"changes":[]})));
        }
        rollback_locked(loc)?;
        return Ok(None);
    }
    let own: Owner = read_json(&loc.owner)?;
    let (r, txn) = loc.committed(&own)?;
    if r.library.is_none()
        || r.library != journal.selection
        || Some(&r.transaction) != journal.transaction.as_ref()
    {
        return Err("Transaction changed / Установка изменилась".into());
    }
    publish_backup(loc, &txn, &r)?;
    let base = receipt_backup(loc, &txn, &r)?;
    let live = backup::current(&loc.stand)?;
    let complete = journal.state == "applied";
    for dir in &base.dirs {
        if !live.dirs.contains(dir) {
            return Err(format!(
                "Missing original directory / Нет исходной папки · {dir}"
            ));
        }
    }
    for dir in &r.created_dirs {
        package::validate_path(&format!("{dir}/probe"))?;
        let path = plain(&loc.stand.join(dir))?;
        if exists(&path)? {
            if !live.dirs.contains(dir) || r.directory_ids.get(dir) != Some(&identity(&path)?) {
                return Err(format!("Directory replaced / Папка заменена · {dir}"));
            }
        }
    }
    let mut installed = BTreeMap::new();
    for f in &base.files {
        installed.insert(
            f.path.clone(),
            FileRecord {
                path: f.path.clone(),
                size: f.size,
                sha256: f.sha256.clone(),
            },
        );
    }
    for t in &r.targets {
        package::validate_path(&t.path)?;
        match t.action.as_str() {
            "create" if !installed.contains_key(&t.path) => {
                installed.insert(
                    t.path.clone(),
                    FileRecord {
                        path: t.path.clone(),
                        size: t.size,
                        sha256: t.sha256.clone(),
                    },
                );
            }
            "present"
                if base
                    .files
                    .iter()
                    .any(|f| f.path.eq_ignore_ascii_case(&t.path) && f.sha256 == t.sha256) => {}
            _ => return Err(format!("Inconsistent receipt · {}", t.path)),
        }
    }
    let dirs: BTreeSet<_> = live.dirs.iter().map(|d| d.to_lowercase()).collect();
    let mut names = BTreeMap::new();
    for path in installed.keys().chain(live.files.iter().map(|f| &f.path)) {
        if names
            .insert(path.to_lowercase(), path)
            .is_some_and(|s| s != path)
            || dirs.contains(&path.to_lowercase())
        {
            return Err(format!("Ambiguous path / Неоднозначный путь · {path}"));
        }
    }
    let mut ids = BTreeMap::new();
    for f in &live.files {
        ids.insert(f.path.clone(), identity(&plain(&loc.stand.join(&f.path))?)?);
    }
    let changes = compare(&base, &installed, &live, &ids, &r, complete);
    let stale = "Review changed / Данные изменились. Повторите проверку";
    if changes.is_empty() {
        if decision.is_some() {
            return Err(stale.into());
        }
        if preview {
            return Ok(Some(json!({"changes":[]})));
        }
        rollback_locked(loc)?;
        return Ok(None);
    }
    let manifest = serialise(
        &json!({"format":1,"transaction":r.transaction,"receipt":own.pointer.receipt_sha256,
        "state":journal.state,"changes":changes,"live":live,"identities":ids}),
    )?;
    let token = format!("{:x}", Sha256::digest(&manifest));
    let choices = if let Some(value) = decision {
        let (seen, flags) = value.split_once(':').ok_or(stale)?;
        if token != seen
            || flags.len() != changes.len()
            || !flags.bytes().all(|b| b == b'K' || b == b'R')
        {
            return Err(stale.into());
        }
        Some(flags)
    } else {
        None
    };
    let file = archive(
        loc,
        &txn,
        &r,
        &changes,
        &token,
        &manifest,
        choices.is_some(),
    )?;
    if preview {
        return Ok(Some(
            json!({"changes":changes,"token":token,"archive":file}),
        ));
    }
    let flags = choices.ok_or_else(|| {
        format!(
            "Review required / Проверьте сторонние изменения · rollback-preview · {}",
            file.display()
        )
    })?;
    let keep = changes
        .iter()
        .zip(flags.bytes())
        .filter(|(_, flag)| *flag == b'K')
        .map(|(row, _)| row.path.to_owned())
        .collect();
    let mut evidence = BTreeMap::from([(format!("{token}.json"), token.clone())]);
    for row in &changes {
        for f in [row.installed, row.current].into_iter().flatten() {
            evidence.insert(format!("{}.bin", f.sha256), f.sha256.clone());
        }
    }
    resolve(
        loc, &r, &txn, base, &live, &ids, &keep, &token, flags, evidence,
    )?;
    Ok(None)
}

#[cfg(all(test, windows))]
mod tests {
    use super::*;

    #[test]
    fn rollback_pins_the_reviewed_handle_and_rejects_replacement() {
        let temp = std::env::temp_dir().join(format!("svs-review-{}", id()));
        fs::create_dir(&temp).unwrap();
        let path = temp.join("sample.json");
        let original = temp.join("before");
        fs::write(&path, b"first").unwrap();
        let fid = identity(&path).unwrap();
        let hash = package::sha256_file(&path).unwrap();
        let hold = Removal::prepare(&path, &fid, &hash).unwrap();
        assert!(fs::write(&path, b"later").is_err());
        assert!(fs::rename(&path, &original).is_err());
        drop(hold);
        fs::rename(&path, &original).unwrap();
        fs::write(&path, b"first").unwrap();
        assert!(Removal::prepare(&path, &fid, &hash).is_err());
        fs::write(&path, b"later").unwrap();
        assert!(Removal::prepare(&path, &identity(&path).unwrap(), &hash).is_err());
        assert_eq!(fs::read(&path).unwrap(), b"later");
        Removal::prepare(&original, &fid, &hash)
            .unwrap()
            .commit()
            .unwrap();
        assert!(!original.exists());
        fs::remove_file(path).unwrap();
        fs::remove_dir(temp).unwrap();
    }
}
