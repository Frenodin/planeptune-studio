//! A portable update transports the target ZIP envelope and only unique objects
//! not present in the exact base. The normal .svsmod reader checks the virtual ZIP.
use super::*;

pub(super) const HELP: &str =
    "library delta --library DIRECTORY --output FILE.svsdelta BASE_SHA256 TARGET_SHA256";
const MAGIC: &[u8; 8] = b"SVSDLT01";
const HEADER_LIMIT: usize = 2 * 1024 * 1024;

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Header {
    base: String,
    #[serde(default)]
    base_version: Option<String>,
    target: String,
    layout: Record,
}

#[derive(Clone, Serialize)]
pub(super) struct Summary {
    pub base_sha256: String,
    target_sha256: String,
    id: String,
    from_version: String,
    to_version: String,
    archive_bytes: u64,
    patch_bytes: u64,
    changed_bytes: u64,
    changed_objects: usize,
    changed_paths: Vec<String>,
    removed_paths: Vec<String>,
}

pub(super) fn is_path(path: &Path) -> bool {
    path.extension().is_some_and(|s| s.eq_ignore_ascii_case("svsdelta"))
}

fn validate_pair(base: &Record, target: &Record) -> Result<()> {
    let a = &base.manifest;
    let b = &target.manifest;
    package::validate_manifest(b)?;
    target.segments()?;
    if a.id != b.id || a.game_build != b.game_build || a.sdk_api != b.sdk_api
        || crate::version::release(&a.version)? >= crate::version::release(&b.version)?
    {
        return Err("Select a newer release of the same mod, game build and SDK / Выберите более новую версию того же мода для той же сборки игры и SDK".into());
    }
    if target.archive_bytes > u32::MAX as u64 || b.files.len() > 8192 {
        return Err("Unsupported update layout".into());
    }
    Ok(())
}

fn missing(base: &Record, target: &Record) -> Result<BTreeMap<String, u64>> {
    let mut known = BTreeMap::new();
    for f in &base.manifest.files {
        known.insert(&f.sha256, f.size);
    }
    let mut objects = BTreeMap::new();
    for f in &target.manifest.files {
        if let Some(size) = known.get(&f.sha256) {
            if *size != f.size { return Err("Invalid shared object size".into()); }
        } else if objects.insert(f.sha256.clone(), f.size).is_some_and(|n| n!=f.size) {
            return Err("Inconsistent update object sizes".into());
        }
    }
    Ok(objects)
}

fn decode(store: &Store, index: &Index, active: &Profile, path: &Path) -> Result<(Source,Record)> {
    let path = transaction::plain(path)?;
    let mut file = package::plain_file(&path)?;
    let mut signature = [0;8];
    let mut length = [0;4];
    file.read_exact(&mut signature).map_err(message)?;
    file.read_exact(&mut length).map_err(message)?;
    let n = u32::from_le_bytes(length) as usize;
    if &signature != MAGIC || n==0 || n>HEADER_LIMIT {
        return Err("Invalid .svsdelta header".into());
    }
    let mut bytes = vec![0;n];
    file.read_exact(&mut bytes).map_err(message)?;
    let Header{base,base_version,target,layout} = serde_json::from_slice(&bytes).map_err(message)?;
    if !digest_ok(&base) || !digest_ok(&target) { return Err("Invalid update SHA-256".into()); }
    let m = &layout.manifest;
    package::validate_manifest(m)?;
    if let Some(version) = &base_version { crate::version::release(version)?; }
    let cached = index.packages.get(&base);
    if let (Some(prior), Some(version)) = (cached, &base_version) {
        if *version != prior.manifest.version { return Err("Invalid update base version".into()); }
    }
    if active.get(&m.id) != Some(&base) {
        let wanted = cached.map(|p| p.manifest.version.as_str()).or(base_version.as_deref()).unwrap_or("?");
        let actual = active.get(&m.id).and_then(|sha|index.packages.get(sha))
            .map(|p|p.manifest.version.as_str()).unwrap_or("—");
        return Err(format!("{} · Wrong active base / Неверная исходная версия. Required / Нужна {} · Active / Активна {} · SHA-256 {}", m.id, wanted, actual, base));
    }
    let prior = cached.ok_or("Missing base archive")?;
    validate_pair(prior, &layout)?;
    let objects = missing(prior, &layout)?;
    let start = file.stream_position().map_err(message)?;
    let mut end = start + layout.envelope_bytes();
    let mut offsets = BTreeMap::new();
    for (sha, size) in &objects {
        offsets.insert(sha, end);
        end += size;
    }
    if file.metadata().map_err(message)?.len() != end {
        return Err("Wrong .svsdelta length / Неверный размер обновления".into());
    }
    store.verified(&base, prior)?;
    let mut archive = archive::Archive::layout(&layout, path.clone(), start, Some(file), |f| {
        match offsets.get(&f.sha256) {
            Some(pos) => Ok((path.clone(), *pos)),
            None => Ok((store.entry(&format!("objects/{}", f.sha256))?,0)),
        }
    })?;
    let (package, locations, signature) = package::read_layout(&mut archive)?;
    if package.archive_sha256 != target || package.manifest != *m ||
        m.files.iter().zip(&layout.offsets).any(|(f,o)| locations.get(&f.path)!=Some(o)) {
        return Err("Update target SHA-256 or layout mismatch / Результат не совпадает с полной сборкой".into());
    }
    let old: BTreeMap<_,_> = prior.manifest.files.iter().map(|f| (&f.path,f)).collect();
    let paths: BTreeSet<_> = m.files.iter().map(|f| &f.path).collect();
    let summary = Summary {
        base_sha256:base, target_sha256:target.clone(), id:m.id.clone(),
        from_version:prior.manifest.version.clone(), to_version:m.version.clone(),
        archive_bytes:layout.archive_bytes, patch_bytes:end, changed_bytes:objects.values().sum(),
        changed_objects:objects.len(),
        changed_paths:m.files.iter().filter(|f|old.get(&f.path)!=Some(f)).map(|f|f.path.clone()).collect(),
        removed_paths:old.keys().filter(|p| !paths.contains(**p)).map(|p|(*p).clone()).collect(),
    };
    Ok((Source {signature,sha:target,file:Box::new(archive),delta:None,patch:Some(summary)},layout))
}

pub(super) fn prepare(store:&Store, index:&mut Index, members:&Profile, path:&Path) -> Result<Source> {
    let (source, record) = decode(store,index,members,path)?;
    if let Some(existing) = index.packages.get(&source.sha) {
        store.verified(&source.sha,existing)?;
    } else {
        let m = &record.manifest;
        if index.packages.values().any(|r| r.manifest.id==m.id && r.manifest.version==m.version) {
            return Err(format!("Different archive already registered for {} {}",m.id,m.version));
        }
        index.packages.insert(source.sha.clone(),record);
    }
    Ok(source)
}

pub(super) fn publish(store:&Store, index:&Index, args:&[OsString], output:&Path) -> Result<Value> {
    let [a,b] = args else {return Err(HELP.into())};
    let (base,target) = (a.to_str().ok_or(HELP)?,b.to_str().ok_or(HELP)?);
    let prior=index.packages.get(base).ok_or("Missing base release")?;
    let record=index.packages.get(target).ok_or("Missing target release")?;
    validate_pair(prior,record)?;
    let dest=transaction::plain(output)?;
    if !is_path(&dest) || dest.try_exists().map_err(message)? || dest.starts_with(&store.root) {
        return Err("Choose a new .svsdelta file outside the library / Выберите новый файл .svsdelta вне библиотеки".into());
    }
    store.verified(target,record)?;
    let header=serde_json::to_vec(&Header{base:base.into(),base_version:Some(prior.manifest.version.clone()),target:target.into(),layout:record.clone()}).map_err(message)?;
    if header.len()>HEADER_LIMIT {return Err("Update header too large".into());}
    let parent=dest.parent().ok_or(HELP)?;
    fs::create_dir_all(parent).map_err(message)?;
    let _guard=backup::pin_directories(parent)?;
    let temp=parent.join(format!(".svs-delta-{}",transaction::id()));
    let file=File::create_new(&temp).map_err(message)?;
    let result=(|| {
        let mut out=file;
        out.write_all(MAGIC).map_err(message)?;
        out.write_all(&(header.len() as u32).to_le_bytes()).map_err(message)?;
        out.write_all(&header).map_err(message)?;
        let frame=store.entry(&format!("envelopes/{target}"))?;
        copy_exact(&mut package::plain_file(&frame)?,&mut out,record.envelope_bytes())?;
        for (sha,size) in missing(prior,record)? {
            let path=store.entry(&format!("objects/{sha}"))?;
            copy_exact(&mut package::plain_file(&path)?,&mut out,size)?;
        }
        out.sync_all().map_err(message)?;
        drop(out);
        let selected=Profile::from([(prior.manifest.id.clone(),base.to_owned())]);
        let (source,_) = decode(store,index,&selected,&temp)?;
        let summary=source.patch.clone();
        drop(source);
        transaction::move_new(&temp,&dest)?;
        Ok(json!({"update":summary,"exports":[dest]}))
    })();
    if result.is_err() {let _=fs::remove_file(&temp);}
    result
}
