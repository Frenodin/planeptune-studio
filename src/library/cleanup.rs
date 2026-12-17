//! Two-phase maintenance. Hold the same locks in the same order as apply.
//! No path comes from the preview. Recompute the complete plan on confirmation.
use super::*;
use transaction::{LibraryJournal, Location};

#[derive(Default, Serialize)]
struct Sweep {
    releases: Vec<String>,
    library: BTreeMap<String, u64>,
    caches: BTreeMap<String, (u64, String)>,
    backups: BTreeMap<String, u64>,
    transactions: BTreeMap<String, BTreeMap<String, (u64, String)>>,
}

fn entries(dir: &Path) -> Result<Vec<String>> {
    if !transaction::plain(dir)?.try_exists().map_err(message)? {
        return Ok(vec![]);
    }
    let mut names = Vec::new();
    for item in fs::read_dir(dir).map_err(message)? {
        names.push(
            item.map_err(message)?
                .file_name()
                .into_string()
                .map_err(|_| "Unexpected filename")?,
        );
    }
    names.sort();
    Ok(names)
}
fn fingerprint(p: &Path) -> Result<(u64, String)> {
    package::hash_reader(&mut package::plain_file(&transaction::plain(p)?)?)
}

fn plan_library(
    store: &Store,
    idx: &Index,
    journal: &LibraryJournal,
    scopes: &BTreeSet<&str>,
    sweep: &mut Sweep,
) -> Result<Index> {
    let mut next = idx.clone();
    if scopes.contains("unused") {
        let mut pinned = BTreeSet::new();
        for p in idx.profiles.values().chain(idx.disabled.values()) {
            pinned.extend(p.values().cloned());
        }
        for saved in idx.snapshots.values().flat_map(|group| group.values()) {
            pinned.extend(saved.pins()?);
        }
        saves::pin_archives(store,idx,&mut pinned)?;
        if let Some(selected) = &journal.selection {
            pinned.extend(selected.packages.values().cloned());
        }
        // Disabled packages may still require an unselected dependency at reactivation.
        let mut todo: Vec<_> = pinned.iter().cloned().collect();
        while let Some(sha) = todo.pop() {
            let Some(r) = idx.packages.get(&sha) else {
                continue;
            };
            for d in &r.manifest.dependencies {
                for (key, dep) in &idx.packages {
                    if dep.manifest.id == d.id
                        && version_matches(&dep.manifest.version, &d.version)?
                        && pinned.insert(key.clone())
                    {
                        todo.push(key.clone())
                    }
                }
            }
        }
        for (sha, r) in &idx.packages {
            if pinned.contains(sha) {
                continue;
            }
            store.verified(sha, r)?;
            next.packages.remove(sha);
            sweep.releases.push(format!(
                "{}  {}  [{}]",
                r.manifest.id,
                r.manifest.version,
                &sha[..12]
            ));
            sweep
                .library
                .insert(format!("envelopes/{sha}"), r.envelope_bytes());
        }
        let keep = next.objects()?;
        for (key, size) in idx.objects()? {
            if !keep.contains_key(&key) {
                sweep.library.insert(format!("objects/{key}"), size);
            }
        }
        next.validate()?;
    }
    if scopes.contains("orphans") {
        let known = idx.objects()?;
        // Never infer ownership from an arbitrary filename or an unindexed ZIP envelope.
        for key in entries(&store.root.join("objects"))? {
            if !digest_ok(&key) || known.contains_key(&key) {
                continue;
            }
            let name = format!("objects/{key}");
            let (size, digest) = fingerprint(&store.entry(&name)?)?;
            if digest == key {
                sweep.library.insert(name, size);
            }
        }
    }
    Ok(next)
}
fn commit_library(store: &Store, old: &Index, next: &Index, sweep: &Sweep) -> Result<()> {
    if sweep.library.is_empty() {
        return Ok(());
    }
    let pending = store.begin()?;
    // The existing journal only removes objects not referenced by the published
    // index. A failure before index replacement leaves every registered release intact.
    let journal = pending.join("journal.next");
    let keys = sweep.library.keys().collect::<Vec<_>>();
    transaction::new_file(&journal, &serde_json::to_vec(&keys).map_err(message)?)?;
    transaction::move_new(&journal, &pending.join("publish.json"))?;
    if old.packages.len() != next.packages.len() {
        store.save_index(&pending, next)?;
    }
    store.recover(next)
}

fn cache_plan(dir: &Path, sweep: &mut Sweep) -> Result<()> {
    for name in entries(dir)? {
        if !name.strip_suffix(".svsgeom").is_some_and(digest_ok) {
            continue;
        }
        let p = transaction::plain(&dir.join(&name))?;
        let mut file = package::plain_file(&p)?;
        let mut header = [0u8; 36];
        if file.read_exact(&mut header).is_err() {
            continue;
        }
        let len = u32::from_le_bytes(header[32..].try_into().unwrap());
        if len == 0 || len > 32 * 1024 * 1024 {
            continue;
        }
        let (bytes, sha) = package::hash_reader(&mut file)?;
        let expected = header[..32]
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>();
        if bytes >= len as u64 && sha == expected {
            sweep.caches.insert(name, (bytes + 36, sha));
        }
    }
    Ok(())
}

type FileList = BTreeMap<String, (u64, String)>;
fn receipt_files(dir: &Path) -> Result<FileList> {
    let mut files = BTreeMap::new();
    for name in entries(dir)? {
        let p = transaction::plain(&dir.join(&name))?;
        match name.as_str() {
            "directories" | "stage" => {
                empty_tree(&p, false)?;
            }
            "backup" => {
                for sub in entries(&p)? {
                    if !matches!(sub.as_str(), "manifest.json" | "shared-v1") {
                        return Err("Unrecognized backup contents".into());
                    }
                    files.insert(format!("backup/{sub}"), fingerprint(&p.join(sub))?);
                }
            }
            "applied" | "rolled_back" | "rolling_back" | "plan.json" | "receipt.json" => {
                let value = fingerprint(&p)?;
                if !name.ends_with(".json") && fs::read(&p).map_err(message)? != b"1\n" {
                    return Err("Unexpected transaction marker".into());
                }
                files.insert(name, value);
            }
            _ => return Err(format!("Unknown history entry {}", p.display())),
        }
    }
    Ok(files)
}
// Remove only empty, non-linked staging directories from retired transactions.
fn empty_tree(p: &Path, remove: bool) -> Result<()> {
    let path = transaction::plain(p)?;
    if !plan::metadata(&path)?.is_dir() {
        return Err(format!("Unexpected staging file {}", path.display()));
    }
    for child in entries(&path)? {
        empty_tree(&path.join(child), remove)?;
    }
    if remove {
        fs::remove_dir(path).map_err(message)?;
    }
    Ok(())
}

fn history_plan(
    history: &Path,
    loc: &Location,
    root: &Path,
    journal: &LibraryJournal,
    sweep: &mut Sweep,
) -> Result<()> {
    let tx = history.join("transactions");
    let pool = history.join(backup::shared::OBJECTS);
    let mut protected = BTreeSet::new();
    let mut old = BTreeSet::new();
    for id in entries(&tx)? {
        let path = transaction::plain(&tx.join(&id))?;
        if let Some(key) = id.strip_prefix(".retired-") {
            let (digest, original) = key.split_once('-').ok_or("Unknown retired transaction")?;
            if !transaction::valid_id(original)
                || journal.transaction.as_deref() == Some(original)
                || !digest_ok(digest)
            {
                return Err("Invalid retired transaction".into());
            }
            let remaining = receipt_files(&path)?;
            if !remaining.is_empty() {
                let receipt = remaining
                    .get("receipt.json")
                    .ok_or("Missing retired receipt")?;
                if receipt.1 != digest {
                    return Err("Unrecognized retired receipt".into());
                }
                let value: Value =
                    serde_json::from_slice(&fs::read(path.join("receipt.json")).map_err(message)?)
                        .map_err(message)?;
                if value["transaction"] != original
                    || value["library"]["root"] != json!(root)
                    || value["stand"] != json!(loc.stand)
                    || value["profile"] != json!(loc.profile)
                {
                    return Err("Retired receipt belongs to a different location".into());
                }
            }
            sweep.transactions.insert(id, remaining);
            continue;
        }
        let (owner, snapshot) = transaction::cleanup_snapshot(loc, &id)?;
        let eligible = journal.transaction.is_some()
            && journal.transaction.as_ref() != Some(&id)
            && owner == root
            && path.join("backup/shared-v1").is_file()
            && !path.join("backup/files").exists();
        if eligible {
            sweep.transactions.insert(id, receipt_files(&path)?);
            old.extend(snapshot.files.into_iter().map(|f| f.sha256));
        } else {
            protected.extend(snapshot.files.into_iter().map(|f| f.sha256));
        }
    }
    for hash in old.difference(&protected) {
        if !digest_ok(hash) {
            return Err("Invalid backup digest".into());
        }
        let (bytes, actual) = fingerprint(&pool.join(hash))?;
        if actual != *hash {
            return Err("Damaged backup".into());
        }
        sweep.backups.insert(hash.clone(), bytes);
    }
    Ok(())
}
fn retire(history: &Path, sweep: &Sweep) -> Result<()> {
    let tx = history.join("transactions");
    for (id, files) in &sweep.transactions {
        let _parent = backup::pin_directories(&tx)?;
        let mut path = transaction::plain(&tx.join(id))?;
        if !id.starts_with(".retired-") {
            let digest = &files.get("receipt.json").ok_or("Missing receipt")?.1;
            let target = tx.join(format!(".retired-{digest}-{id}"));
            transaction::move_new(&path, &target)?;
            path = target;
        }
        {
            let _guard = backup::pin_directories(&path)?;
            if &receipt_files(&path)? != files {
                return Err("History changed during cleanup".into());
            }
            for file in files
                .keys()
                .filter(|s| s.as_str() != "receipt.json")
                .chain(files.keys().filter(|s| s.as_str() == "receipt.json"))
            {
                let p = transaction::plain(&path.join(file))?;
                let _guard = backup::pin_directories(p.parent().unwrap())?;
                fs::remove_file(p).map_err(message)?;
            }
        }
        empty_tree(&path, true)?;
    }
    for (hash, size) in &sweep.backups {
        let pool = history.join(backup::shared::OBJECTS);
        let _guards = backup::pin_directories(&pool)?;
        let p = transaction::plain(&pool.join(hash))?;
        if fingerprint(&p)? != (*size, hash.clone()) {
            return Err("Backup changed".into());
        }
        fs::remove_file(p).map_err(message)?;
    }
    Ok(())
}

pub(super) fn run(
    library: &Path,
    stand_path: &Path,
    items: &[OsString],
    expected: Option<&str>,
) -> Result<Value> {
    let scopes = items
        .iter()
        .map(|v| v.to_str().ok_or(USAGE))
        .collect::<std::result::Result<BTreeSet<_>, _>>()?;
    if scopes.is_empty()
        || scopes
            .iter()
            .any(|s| !matches!(*s, "unused" | "history" | "cache" | "orphans"))
    {
        return Err(USAGE.into());
    }
    let (client, history, root) = stand::storage_paths(library, stand_path)?;
    let parent = client.parent().unwrap();
    let _locks = stand::activity_locks(parent)?;
    let mut loc = Location::open_preview(&client, &history)?;
    if history.exists() {
        loc.lock_for_write()?;
    }
    let journal = loc.library_journal()?;
    if !matches!(journal.state, "rolled_back" | "idle") {
        return Err("Roll back or recover the stand before maintenance".into());
    }
    let cache = transaction::plain(&parent.join("GeometryCache"))?;
    if cache.starts_with(&root) || root.starts_with(&cache) {
        return Err("Overlapping cache and library".into());
    }
    plan::metadata(&root.join("library.json"))?;
    let (store, index) = Store::open(&root)?;
    let mut sweep = Sweep::default();
    let next = plan_library(&store, &index, &journal, &scopes, &mut sweep)?;
    if scopes.contains("history") {
        history_plan(&history, &loc, &root, &journal, &mut sweep)?;
    }
    if scopes.contains("cache") {
        cache_plan(&cache, &mut sweep)?;
    }
    let data = serde_json::to_vec(&(&root, &client, &scopes, &index, &journal, &sweep))
        .map_err(message)?;
    let token = format!("{:x}", Sha256::digest(data));
    if let Some(want) = expected {
        if want != token {
            return Err("Cleanup preview changed. Run a new preview.".into());
        }
        commit_library(&store, &index, &next, &sweep)?;
        retire(&history, &sweep)?;
        for (name, (_, expected_hash)) in &sweep.caches {
            let _guard = backup::pin_directories(&cache)?;
            let p = transaction::plain(&cache.join(name))?;
            let mut file = package::plain_file(&p)?;
            file.seek(SeekFrom::Start(36)).map_err(message)?;
            if package::hash_reader(&mut file)?.1 != *expected_hash {
                return Err("Cache changed".into());
            }
            drop(file);
            fs::remove_file(p).map_err(message)?;
        }
    }
    let library_bytes = sweep.library.values().sum::<u64>();
    let cache_bytes = sweep.caches.values().map(|v| v.0).sum::<u64>();
    let history_bytes = sweep
        .transactions
        .values()
        .flat_map(|m| m.values())
        .map(|v| v.0)
        .sum::<u64>()
        + sweep.backups.values().sum::<u64>();
    Ok(
        json!({"token":token,"releases":sweep.releases,"cache_count":sweep.caches.len(),
        "transactions":sweep.transactions.keys().collect::<Vec<_>>(),"backup_count":sweep.backups.len(),
        "library_count":sweep.library.len(),"library_bytes":library_bytes,"cache_bytes":cache_bytes,
        "history_bytes":history_bytes,"total_bytes":library_bytes+cache_bytes+history_bytes,
        "removed":expected.is_some()}),
    )
}
