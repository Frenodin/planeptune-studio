//! Copy to a private sibling, verify before atomic publication, never remove the original.
use super::*;
use crate::{space, transaction::Location};
use queue::Stop;

#[derive(Default, Serialize, PartialEq, Eq)]
struct Tree {
    dirs: BTreeSet<PathBuf>,
    files: BTreeMap<PathBuf, (u64, String)>,
}
impl Tree {
    fn scan(base: &Path, lock: &str, stop: &Stop) -> Result<Self> {
        let mut result = Self::default();
        if base.try_exists().map_err(message)? {
            result.walk(base, Path::new(""), lock, stop)?
        }
        Ok(result)
    }
    fn walk(&mut self, base: &Path, rel: &Path, lock: &str, stop: &Stop) -> Result<()> {
        if rel.components().count() > 128 {
            return Err("Library nesting limit".into());
        }
        let dir = base.join(rel);
        let _pins = backup::pin_directories(&dir)?;
        for entry in fs::read_dir(&dir).map_err(message)? {
            stop.ensure()?;
            let sub = rel.join(entry.map_err(message)?.file_name());
            if sub == Path::new(lock) {
                continue;
            }
            let path = base.join(&sub);
            let meta = plan::metadata(&path)?;
            if meta.is_dir() {
                self.walk(base, &sub, lock, stop)?;
                self.dirs.insert(sub);
            } else if meta.is_file() {
                let pair = package::hash_reader(&mut stop.open(&path)?)?;
                self.files.insert(sub, pair);
            } else {
                return Err("Unexpected library entry".into());
            }
        }
        Ok(())
    }
    fn digest(&self) -> Result<String> {
        Ok(format!(
            "{:x}",
            Sha256::digest(serde_json::to_vec(self).map_err(message)?)
        ))
    }
}

#[cfg(windows)]
fn unique(file: &File) -> Result<()> {
    use std::{ffi::c_void, os::windows::io::AsRawHandle};
    #[repr(C)]
    #[derive(Default)]
    struct Standard {
        allocation: i64,
        end: i64,
        links: u32,
        deleting: u8,
        directory: u8,
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetFileInformationByHandleEx(
            handle: *mut c_void,
            class: i32,
            info: *mut c_void,
            size: u32,
        ) -> i32;
    }
    let mut info = Standard::default();
    if unsafe {
        GetFileInformationByHandleEx(
            file.as_raw_handle(),
            1,
            std::ptr::addr_of_mut!(info).cast(),
            std::mem::size_of::<Standard>() as u32,
        )
    } == 0
        || info.links != 1
        || info.directory != 0
        || info.deleting != 0
    {
        return Err("Unsafe staging file".into());
    }
    Ok(())
}
#[cfg(unix)]
fn unique(file: &File) -> Result<()> {
    use std::os::unix::fs::MetadataExt;
    if file.metadata().map_err(message)?.nlink() != 1 {
        return Err("Unsafe staging file".into());
    }
    Ok(())
}

const MISMATCH: &str = "Copy differs. Choose a new folder / Копия отличается. Выберите новую папку";
fn resume(source: &Path, out: &Path, size: u64, stop: &Stop) -> Result<u64> {
    let _guard = backup::pin_directories(out.parent().ok_or(USAGE)?)?;
    let mut input = stop.open(source)?;
    let mut options = File::options();
    options.read(true).write(true).truncate(false);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        options.share_mode(0).custom_flags(0x00200000);
    }
    if !out.try_exists().map_err(message)? {
        options.create_new(true);
    } else {
        plan::metadata(out)?;
    }
    let mut dst = options.open(out).map_err(message)?;
    unique(&dst)?;
    let prefix = dst.metadata().map_err(message)?.len();
    if prefix > size {
        return Err(MISMATCH.into());
    }
    // Never truncate. Compare the entire existing prefix, including a partial final block.
    let mut chunk = vec![0; 256 * 1024];
    let mut check = vec![0; chunk.len()];
    let mut left = prefix;
    while left > 0 {
        let n = left.min(chunk.len() as u64) as usize;
        input.read_exact(&mut chunk[..n]).map_err(message)?;
        dst.read_exact(&mut check[..n]).map_err(message)?;
        if chunk[..n] != check[..n] {
            return Err(MISMATCH.into());
        }
        left -= n as u64;
    }
    if prefix != size {
        loop {
            stop.ensure()?;
            let n = input.read(&mut chunk).map_err(message)?;
            if n == 0 {
                break;
            }
            dst.write_all(&chunk[..n]).map_err(message)?;
        }
        dst.sync_all().map_err(message)?;
    }
    Ok(prefix)
}
fn separate(a: &Path, b: &Path) -> Result<()> {
    let key = |p: &Path| PathBuf::from(p.to_string_lossy().to_lowercase());
    let (a, b) = (key(a), key(b));
    if a.starts_with(&b) || b.starts_with(&a) {
        return Err("Overlapping directories / Папки пересекаются".into());
    }
    Ok(())
}
pub(super) fn run(
    from: &Path,
    to: &Path,
    stand_path: Option<&Path>,
    stop: &Stop,
    hold: bool,
) -> Result<Value> {
    let source = fs::canonicalize(transaction::plain(from)?).map_err(message)?;
    for key in ["library.lock", "library.json"] {
        plan::metadata(&source.join(key))?;
    }
    let to = transaction::plain(to)?;
    let parent = fs::canonicalize(to.parent().ok_or(USAGE)?).map_err(message)?;
    let _parents = backup::pin_directories(&parent)?;
    let leaf = to.file_name().and_then(|v| v.to_str()).ok_or(USAGE)?;
    if leaf.ends_with(['.', ' ']) || leaf.contains(':') {
        return Err("Invalid destination".into());
    }
    let target = parent.join(leaf);
    let key = format!(
        "{:x}",
        Sha256::digest(serde_json::to_vec(&(&source, &target)).map_err(message)?)
    );
    let session = parent.join(format!(".svs-transfer-{}", &key[..24]));
    let stage = session.join("payload");
    for path in [&target, &session] {
        separate(&source, path)?;
    }
    separate(&target, &session)?;
    let mut stand_guard = None;
    let mut history_path = None;
    if let Some(client) = stand_path {
        let (client, history, _) = stand::storage_paths(&source, client)?;
        for path in [&target, &session] {
            separate(&client, path)?;
            separate(&history, path)?;
        }
        let loc = Location::open_preview(&client, &history)?;
        if !matches!(loc.library_journal()?.state, "idle" | "rolled_back") {
            return Err("Roll back the stand first / Сначала откатите установку на стенде".into());
        }
        stand_guard = Some(loc);
        history_path = Some(history);
    }
    let history = || match &history_path {
        Some(p) => Tree::scan(p, "profile.lock", stop),
        None => Ok(Tree::default()),
    };
    let (store, index) = Store::open(&source)?;
    let old_history = history()?;
    let files = Tree::scan(&source, "library.lock", stop)?;
    let digest = files.digest()?;
    let owner = serde_json::to_vec(&("Planeptune transfer 1", &key, &digest)).map_err(message)?;
    let receipt = session.join("owner.json");
    let existing = target.try_exists().map_err(message)?;
    if session.try_exists().map_err(message)? {
        transaction::plain(&receipt)?;
        if fs::read(&receipt).map_err(message)? != owner {
            return Err(MISMATCH.into());
        }
    } else {
        if existing {
            return Err("Choose a new folder / Укажите новую папку".into());
        }
        fs::create_dir(&session).map_err(message)?;
        let _guard = backup::pin_directories(&session)?;
        transaction::new_file(&receipt, &owner)?;
    }
    let _session = backup::pin_directories(&session)?;
    let mut reused = 0u64;
    let bytes = files.files.values().map(|v| v.0).sum::<u64>();
    if !existing {
        if !stage.try_exists().map_err(message)? {
            fs::create_dir(&stage).map_err(message)?;
        }
        {
            let _guard = backup::pin_directories(&stage)?;
            let mut budget = space::Budget::default();
            let drive = budget.at(&stage, "library")?;
            for (relative, (size, _)) in &files.files {
                let dest = transaction::plain(&stage.join(relative))?;
                let prefix = if dest.try_exists().map_err(message)? {
                    plan::metadata(&dest)?.len()
                } else {
                    0
                };
                drive.file(space::Kind::Library, size.saturating_sub(prefix));
            }
            drive.reserve(files.dirs.len() as u64 + 2);
            budget.finish().ensure()?;
            for sub in &files.dirs {
                let dest = transaction::plain(&stage.join(sub))?;
                if !dest.try_exists().map_err(message)? {
                    fs::create_dir(dest).map_err(message)?;
                }
            }
            for (relative, (size, _)) in &files.files {
                stop.ensure()?;
                reused += resume(&source.join(relative), &stage.join(relative), *size, stop)?;
            }
            if files != Tree::scan(&stage, "library.lock", stop)? {
                return Err(MISMATCH.into());
            }
            let lock = transaction::plain(&stage.join("library.lock"))?;
            if !lock.try_exists().map_err(message)? {
                transaction::new_file(&lock, b"Planeptune Studio mod library v1\n")?;
            }
            let (copy, check) = Store::open(&stage)?;
            if index.bytes()? != check.bytes()? {
                return Err(MISMATCH.into());
            }
            for (sha, rec) in &check.packages {
                stop.ensure()?;
                copy.verified(sha, rec)?;
            }
        }
        stop.ensure()?;
        transaction::move_new(&stage, &target)?;
    } else {
        reused = bytes;
        if stage.exists() {
            return Err(MISMATCH.into());
        }
        if files != Tree::scan(&target, "library.lock", stop)? {
            return Err(MISMATCH.into());
        }
    }
    let (copy, check) = Store::open(&target)?;
    if files != Tree::scan(&source, "library.lock", stop)?
        || files != Tree::scan(&target, "library.lock", stop)?
        || index.bytes()? != check.bytes()?
        || old_history != history()?
    {
        return Err(MISMATCH.into());
    }
    if existing {
        for (sha, rec) in &check.packages {
            stop.ensure()?;
            copy.verified(sha, rec)?;
        }
    }
    stop.ensure()?;
    let report = json!({"verified":true,"files":files.files.len(),"profiles":index.profiles.len(),
        "snapshots":index.snapshots.values().map(|s|s.len()).sum::<usize>(),
        "sha256":digest,"bytes":bytes,"reused":reused,"copied":bytes-reused,
        "history_files":old_history.files.len(),"history_sha256":old_history.digest()?,
        "stand_checked":stand_guard.is_some()});
    // WPF commits its settings while both libraries and the stand are locked.
    if hold {
        let mut out = io::stdout().lock();
        writeln!(out, "@{report}")
            .and_then(|_| out.flush())
            .map_err(message)?;
        drop(out);
        while stop.ensure().is_ok() {
            std::thread::sleep(std::time::Duration::from_millis(40));
        }
    }
    drop((copy, store, stand_guard));
    Ok(report)
}
