//! A library stand keeps one private copy of each original file, keyed by SHA-256.
//! Each transaction retains its own pinned logical snapshot of files, targets and directories.
use super::*;
use crate::transaction::{move_new, new_file, plain};
use std::collections::BTreeMap;
use std::fs;
use std::path::PathBuf;

pub(crate) const OBJECTS: &str = "backup-objects";
const MARKER: &str = "shared-v1";
type Result<T> = std::result::Result<T, String>;

fn exists(path: &Path) -> Result<bool> {
    plain(path)?.try_exists().map_err(io_error(path))
}

fn incoming(backup: &Path) -> Result<PathBuf> {
    Ok(backup
        .parent()
        .ok_or("missing backup transaction")?
        .join("backup-incoming"))
}

fn safe_key(path: &str) -> bool {
    (path == ROOT || path.strip_prefix(ROOT).is_some_and(|s| s.starts_with('/')))
        && path.split('/').all(|part| {
            !part.trim_end_matches(['.', ' ']).is_empty() && !part.contains(['\\', ':', '\0'])
        })
}

// Original plugins can have Unicode names. Package destination restrictions
// apply to install targets, while all original paths must stay under ROOT.
fn objects(snapshot: &Backup) -> Result<BTreeMap<&str, &FileRecord>> {
    let dirs: BTreeSet<_> = snapshot.dirs.iter().map(|p| p.to_lowercase()).collect();
    let mut files = BTreeSet::new();
    let mut objects = BTreeMap::<&str, &FileRecord>::new();
    let valid_parent = |p: &str| {
        p.rsplit_once('/')
            .is_some_and(|(dir, _)| dirs.contains(&dir.to_lowercase()))
    };
    if snapshot.format != 1
        || snapshot.root != ROOT
        || !dirs.contains(ROOT.to_lowercase().as_str())
        || dirs.len() != snapshot.dirs.len()
        || snapshot
            .dirs
            .iter()
            .any(|p| !safe_key(p) || (p != ROOT && !valid_parent(p)))
    {
        return Err("invalid original directory list in backup".into());
    }
    for f in &snapshot.files {
        let key = f.path.to_lowercase();
        if !safe_key(&f.path)
            || !valid_parent(&f.path)
            || dirs.contains(&key)
            || !files.insert(key)
            || f.sha256.len() != 64
            || !f
                .sha256
                .bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
        {
            return Err(format!("invalid original file in backup: {}", f.path));
        }
        if objects
            .insert(&f.sha256, f)
            .is_some_and(|other| other.size != f.size)
        {
            return Err(format!("inconsistent size for backup object {}", f.sha256));
        }
    }
    let mut targets = BTreeSet::new();
    for target in &snapshot.targets {
        validate_path(&target.path)?;
        let key = target.path.to_lowercase();
        let previous = if files.contains(&key) {
            "file"
        } else {
            "absent"
        };
        if dirs.contains(&key) || target.previous != previous || !targets.insert(key) {
            return Err(format!("invalid original target state: {}", target.path));
        }
    }
    Ok(objects)
}

fn check(path: &Path, record: &FileRecord) -> Result<()> {
    let (size, sha) = copy_and_hash(path, None)?;
    if size != record.size || sha != record.sha256 {
        return Err(format!(
            "backup object size or SHA-256 mismatch: {}",
            path.display()
        ));
    }
    Ok(())
}

fn ensure_dir(dir: &Path) -> Result<()> {
    if !exists(dir)? {
        fs::create_dir(dir).map_err(io_error(dir))?;
    }
    directory(dir)?;
    Ok(())
}

// A new blob stays inside the transaction until its receipt has a durable
// pointer. A failed or interrupted unpublished install uses normal draft cleanup.
fn prepare(snapshot: &Backup, source: &Path, backup: &Path, pool: &Path) -> Result<()> {
    ensure_dir(pool)?;
    let _pool = pin_directories(pool)?;
    let pending = incoming(backup)?;
    for (hash, record) in objects(snapshot)? {
        let object = pool.join(hash);
        if exists(&object)? {
            check(&object, record)?;
            continue;
        }
        ensure_dir(&pending)?;
        let _pending = pin_directories(&pending)?;
        let staged = pending.join(hash);
        if exists(&staged)? {
            check(&staged, record)?;
            continue;
        }
        // A process may have stopped while adopting an older committed snapshot.
        let temp = pending.join(".writing");
        if exists(&temp)? {
            fs::remove_file(&temp).map_err(io_error(&temp))?;
        }
        let original = source.join(&record.path);
        let _source = pin_directories(original.parent().unwrap())?;
        let (size, sha) = copy_and_hash(&original, Some(&temp))?;
        if size != record.size || sha != hash {
            return Err(format!("original changed during backup: {}", record.path));
        }
        move_new(&temp, &staged)?;
    }
    Ok(())
}

fn publish(snapshot: &Backup, backup: &Path, pool: &Path) -> Result<()> {
    let pending = incoming(backup)?;
    if !exists(&pending)? {
        return Ok(());
    }
    let _pool = pin_directories(pool)?;
    {
        let _pending = pin_directories(&pending)?;
        for (hash, record) in objects(snapshot)? {
            let staged = pending.join(hash);
            let object = pool.join(hash);
            if exists(&staged)? {
                check(&staged, record)?;
                if exists(&object)? {
                    check(&object, record)?;
                    fs::remove_file(&staged).map_err(io_error(&staged))?;
                } else {
                    move_new(&staged, &object)?;
                }
            } else {
                check(&object, record)?;
            }
        }
        let temp = pending.join(".writing");
        if exists(&temp)? {
            fs::remove_file(&temp).map_err(io_error(&temp))?;
        }
    }
    fs::remove_dir(&pending).map_err(io_error(&pending))
}

pub(crate) fn create(
    stand: &Path,
    backup: &Path,
    targets: &[String],
    pool: &Path,
) -> Result<Backup> {
    let _parent = pin_directories(backup.parent().ok_or("missing backup parent")?)?;
    fs::create_dir(backup).map_err(io_error(backup))?;
    let _backup = directory(backup)?;
    let snapshot = Tree::scan(stand, None)?.snapshot(targets)?;
    prepare(&snapshot, stand, backup, pool)?;
    write_manifest(backup, &snapshot)?;
    new_file(&backup.join(MARKER), b"")?;
    verify_restored(stand, &snapshot)?;
    Ok(snapshot)
}

pub(crate) fn publish_committed(backup: &Path, pool: &Path, digest: &str) -> Result<()> {
    if exists(&backup.join(MARKER))? && exists(&incoming(backup)?)? {
        let _guards = pin_directories(backup)?;
        publish(&read_manifest(backup, Some(digest))?, backup, pool)?;
    }
    Ok(())
}

pub(crate) fn verify(backup: &Path, pool: &Path, digest: &str, preparing: bool) -> Result<Backup> {
    let _guards = pin_directories(backup)?;
    let marker = backup.join(MARKER);
    if !exists(&marker)? {
        return verify_pinned(backup, digest);
    }
    if read_file(&marker)?
        .metadata()
        .map_err(io_error(&marker))?
        .len()
        != 0
    {
        return Err("invalid shared backup layout marker".into());
    }
    if exists(&backup.join("files"))? {
        exact_children(backup, &["files", "manifest.json", MARKER])?;
    } else {
        exact_children(backup, &["manifest.json", MARKER])?;
    }
    let _pool = pin_directories(pool)?;
    let snapshot = read_manifest(backup, Some(digest))?;
    for (hash, record) in objects(&snapshot)? {
        let object = pool.join(hash);
        if preparing && !exists(&object)? {
            let pending = incoming(backup)?;
            let _pending = pin_directories(&pending)?;
            check(&pending.join(hash), record)?;
        } else {
            check(&object, record)?;
        }
    }
    Ok(snapshot)
}

/// Preserve the existing manifest and its digest in the historical receipt.
/// The marker switches readers only after all objects are published and verified.
/// Removing verified legacy files by name also permits resuming a partial migration.
pub(crate) fn adopt(backup: &Path, pool: &Path, digest: &str) -> Result<()> {
    let _backup = pin_directories(backup)?;
    let legacy = backup.join("files");
    if !exists(&legacy)? {
        return Ok(());
    }
    let marker = backup.join(MARKER);
    if !exists(&marker)? {
        let snapshot = verify_pinned(backup, digest)?;
        prepare(&snapshot, &legacy, backup, pool)?;
        publish(&snapshot, backup, pool)?;
        let _pool = pin_directories(pool)?;
        for (hash, record) in objects(&snapshot)? {
            check(&pool.join(hash), record)?;
        }
        new_file(&marker, b"")?;
    }
    let snapshot = verify(backup, pool, digest, false)?;
    for f in &snapshot.files {
        let path = legacy.join(&f.path);
        if exists(&path)? {
            let _dirs = pin_directories(path.parent().unwrap())?;
            check(&path, f)?;
            fs::remove_file(&path).map_err(io_error(&path))?;
        }
    }
    for dir in snapshot
        .dirs
        .iter()
        .rev()
        .map(|d| legacy.join(d))
        .chain([legacy.join("BepInEx"), legacy.clone()])
    {
        if exists(&dir)? {
            let _parent = pin_directories(dir.parent().unwrap())?;
            fs::remove_dir(&dir).map_err(io_error(&dir))?;
        }
    }
    Ok(())
}

#[cfg(all(test, windows))]
mod tests {
    use super::*;
    use crate::{package::sha256_file, transaction};

    struct Fixture(PathBuf);

    impl Fixture {
        fn new() -> Self {
            let root =
                std::env::temp_dir().join(format!("svs-shared-backup-{}-{:?}", transaction::id(), std::thread::current().id()));
            fs::create_dir(&root).unwrap();
            let plugins = root.join("client").join(ROOT);
            fs::create_dir_all(plugins.join("Old/empty")).unwrap();
            fs::write(plugins.join("A.dll"), b"original").unwrap();
            fs::write(plugins.join("Old/B.dll"), b"original").unwrap();
            Self(root)
        }

        fn backup(&self, id: &str) -> PathBuf {
            let txn = self.0.join(id);
            fs::create_dir(&txn).unwrap();
            txn.join("backup")
        }
    }

    impl Drop for Fixture {
        fn drop(&mut self) {
            let dir = fs::canonicalize(&self.0).unwrap();
            assert_eq!(
                dir.parent().unwrap(),
                fs::canonicalize(std::env::temp_dir()).unwrap()
            );
            fs::remove_dir_all(dir).unwrap();
        }
    }

    #[test]
    fn historical_and_new_snapshots_share_bytes_and_changed_originals_get_a_new_object() {
        let fixture = Fixture::new();
        let stand = fixture.0.join("client");
        let pool = fixture.0.join(OBJECTS);
        let old = fixture.backup("old");
        let targets = vec![format!("{ROOT}/Old/B.dll"), format!("{ROOT}/New/new.dll")];
        let snapshot = super::super::create(&stand, &old, &targets).unwrap();
        let digest = sha256_file(&old.join("manifest.json")).unwrap();
        adopt(&old, &pool, &digest).unwrap();
        assert_eq!(verify(&old, &pool, &digest, false).unwrap(), snapshot);
        assert!(!old.join("files").exists());
        assert_eq!(pool.read_dir().unwrap().count(), 1);
        let next = fixture.backup("next");
        fs::write(stand.join(ROOT).join("A.dll"), b"new original").unwrap();
        let changed = create(&stand, &next, &targets, &pool).unwrap();
        let next_digest = sha256_file(&next.join("manifest.json")).unwrap();
        assert_eq!(verify(&next, &pool, &next_digest, true).unwrap(), changed);
        assert!(verify(&next, &pool, &next_digest, false).is_err());
        publish_committed(&next, &pool, &next_digest).unwrap();
        publish_committed(&next, &pool, &next_digest).unwrap();
        assert_eq!(pool.read_dir().unwrap().count(), 2);
        assert!(!incoming(&next).unwrap().exists());
        assert_eq!(verify(&old, &pool, &digest, false).unwrap(), snapshot);
        assert_eq!(verify(&next, &pool, &next_digest, false).unwrap(), changed);
        let repeated = fixture.backup("repeated");
        create(&stand, &repeated, &targets, &pool).unwrap();
        assert!(!incoming(&repeated).unwrap().exists());
        let original = pool.join(&snapshot.files[0].sha256);
        fs::write(&original, b"tampered").unwrap();
        assert!(verify(&old, &pool, &digest, false).is_err());
        assert!(verify(&next, &pool, &next_digest, false).is_err());
        fs::remove_file(original).unwrap();
        assert!(verify(&old, &pool, &digest, false).is_err());
    }

    #[test]
    fn migration_checks_the_legacy_copy_and_resumes_after_partial_retirement() {
        let fixture = Fixture::new();
        let stand = fixture.0.join("client");
        let pool = fixture.0.join(OBJECTS);
        let old = fixture.backup("old");
        let snapshot = super::super::create(&stand, &old, &[]).unwrap();
        let digest = sha256_file(&old.join("manifest.json")).unwrap();
        let raw = old.join("files");
        let duplicate = raw.join(ROOT).join("A.dll");
        fs::write(&duplicate, b"damaged").unwrap();
        assert!(adopt(&old, &pool, &digest).is_err());
        assert!(duplicate.exists());
        assert!(!old.join(MARKER).exists());
        fs::write(&duplicate, b"original").unwrap();
        prepare(&snapshot, &raw, &old, &pool).unwrap();
        publish(&snapshot, &old, &pool).unwrap();
        new_file(&old.join(MARKER), b"").unwrap();
        fs::remove_file(&duplicate).unwrap();
        assert_eq!(verify(&old, &pool, &digest, false).unwrap(), snapshot);
        adopt(&old, &pool, &digest).unwrap();
        adopt(&old, &pool, &digest).unwrap();
        assert!(!raw.exists());
        assert_eq!(pool.read_dir().unwrap().count(), 1);
        assert_eq!(verify(&old, &pool, &digest, false).unwrap(), snapshot);
    }
}
