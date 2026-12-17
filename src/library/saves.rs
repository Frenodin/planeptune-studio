//! Slot generations. The slot, its companion files and exact mod revision are
//! immutable. Restore publishes a new directory in a single rename.
use super::*;
use snapshots::Saved;

const MANIFEST: &str = "profile.svssave.json";
const WORLD: &str = ".svsworldstate";
const QUESTS: &str = ".svsquests.json";
const ARCHIVE: &str = ".svssave";
type Files = BTreeMap<String, Vec<u8>>;

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Bundle {
    format: u32,
    profile: String,
    snapshot: Saved,
    slot: String,
    hashes: Profile,
}

fn sha(b: &[u8]) -> String {
    format!("{:x}", Sha256::digest(b))
}

fn home(store: &Store, profile: &str) -> Result<PathBuf> {
    transaction::plain(
        &store
            .root
            .join("profile-saves")
            .join(&sha(profile.as_bytes())[..32]),
    )
}

fn safe_leaf(s: &str) -> bool {
    let base = s
        .split('.')
        .next()
        .unwrap_or("")
        .trim_end()
        .to_ascii_uppercase();
    !base.is_empty()
        && s.trim() == s
        && !s.ends_with('.')
        && !s.contains(['/', '\\', ':', '*', '?', '<', '>', '|', '"'])
        && !s.chars().any(char::is_control)
        && !matches!(
            base.as_str(),
            "CON" | "PRN" | "AUX" | "NUL" | "CONIN$" | "CONOUT$"
        )
        && !((base.starts_with("COM") || base.starts_with("LPT"))
            && base.chars().count() == 4
            && base.ends_with(char::is_numeric))
}

fn slot_name(s: &str) -> Result<()> {
    if !safe_leaf(s) || !s.to_ascii_lowercase().ends_with(".sav") {
        return Err("Invalid save name / Недопустимое имя .sav".into());
    }
    Ok(())
}

fn read(path: &Path, limit: u64) -> Result<(File, Vec<u8>)> {
    let mut f = package::plain_file(&transaction::plain(path)?)?;
    let size = f.metadata().map_err(message)?.len();
    if size == 0 || size > limit {
        return Err(format!(
            "Invalid size / Недопустимый размер · {}",
            path.display()
        ));
    }
    let mut buf = vec![0; size as usize];
    f.read_exact(&mut buf).map_err(message)?;
    Ok((f, buf))
}
fn paths(folder: &Path, slot: &str) -> Result<BTreeMap<String, u64>> {
    slot_name(slot)?;
    let mut names = BTreeMap::from([(slot.to_owned(), 64 << 20)]);
    for (ext, limit) in [(WORLD, 16 << 20), (QUESTS, 8 << 20)] {
        let name = format!("{slot}{ext}");
        if transaction::plain(&folder.join(&name))?
            .try_exists()
            .map_err(message)?
        {
            names.insert(name, limit);
        }
    }
    let dir = transaction::plain(&folder.join("PlaneptuneLua").join(slot))?;
    if dir.try_exists().map_err(message)? {
        for entry in fs::read_dir(&dir).map_err(message)? {
            let file = entry
                .map_err(message)?
                .file_name()
                .into_string()
                .map_err(|_| "Lua filename")?;
            let id = file
                .strip_suffix(".json")
                .ok_or("Unexpected Lua file / Проверьте папку Lua")?;
            if !safe_leaf(&file)
                || id.len() > 80
                || !id
                    .bytes()
                    .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || b"._-".contains(&c))
            {
                return Err("Invalid Lua state name / Недопустимое имя состояния Lua".into());
            }
            if names.len() >= 1027 {
                return Err("Too many Lua states".into());
            }
            names.insert(format!("PlaneptuneLua/{slot}/{file}"), 32768);
        }
    }
    Ok(names)
}
fn hashes(files: &Files) -> Profile {
    files
        .iter()
        .map(|(name, data)| (name.clone(), sha(data)))
        .collect()
}

fn collect(dir: &Path, slot: &str) -> Result<Files> {
    let _guard = backup::pin_directories(dir)?;
    let names = paths(dir, slot)?;
    let mut held = Vec::new();
    let mut files = Files::new();
    for (name, limit) in &names {
        let (file, data) = read(&dir.join(name), *limit)?;
        held.push(file);
        files.insert(name.clone(), data);
    }
    if paths(dir, slot)? != names {
        return Err("Slot changed / Состав слота изменился".into());
    }
    let digest = sha(&files[slot]).to_ascii_uppercase();
    for (name, data) in &files {
        if name == slot {
            continue;
        }
        let doc: Value = serde_json::from_slice(data).map_err(|e| format!("{name} · {e}"))?;
        let valid = if name == &format!("{slot}{WORLD}") {
            doc["Version"] == 1
                && doc["Slot"] == digest
                && doc["Areas"]
                    .as_object()
                    .is_some_and(|areas| areas.len() <= 32)
        } else if name == &format!("{slot}{QUESTS}") {
            doc["format"] == 1
                && doc["sha256"] == digest
                && doc["mods"].as_object().is_some_and(|mods| {
                    mods.len() <= 128
                        && mods
                            .iter()
                            .all(|(k, v)| k.chars().count() <= 80 && v.is_object())
                })
        } else {
            doc.is_object()
        };
        if !valid {
            return Err(format!(
                "State does not match slot / Данные не соответствуют слоту · {name}"
            ));
        }
    }
    Ok(files)
}

fn metadata(dir: &Path, profile: &str, id: &str) -> Result<Bundle> {
    if !digest_ok(id) {
        return Err("Invalid backup ID".into());
    }
    let (_, bytes) = read(&dir.join(MANIFEST), 8 << 20)?;
    if sha(&bytes) != id {
        return Err("Archive checksum / Контрольная сумма архива".into());
    }
    let doc: Bundle = serde_json::from_slice(&bytes).map_err(message)?;
    if doc.format != 1 || doc.profile != profile || !doc.hashes.contains_key(&doc.slot) {
        return Err("Wrong profile or version / Другой профиль или версия".into());
    }
    slot_name(&doc.slot)?;
    doc.snapshot.pins()?;
    Ok(doc)
}

fn archives(store: &Store, profile: &str) -> Result<Vec<(String, PathBuf)>> {
    let dir = home(store, profile)?;
    let mut list = Vec::new();
    if dir.try_exists().map_err(message)? {
        for item in fs::read_dir(&dir).map_err(message)? {
            let item = item.map_err(message)?;
            let name = item.file_name();
            if let Some(key) = name.to_str().and_then(|v| v.strip_suffix(ARCHIVE)) {
                list.push((key.to_owned(), item.path()));
            }
        }
    }
    Ok(list)
}

pub(super) fn pin_archives(
    store: &Store,
    index: &Index,
    pins: &mut BTreeSet<String>,
) -> Result<()> {
    for name in index.profiles.keys() {
        for (id, dir) in archives(store, name)? {
            pins.extend(metadata(&dir, name, &id)?.snapshot.pins()?);
        }
    }
    Ok(())
}

#[cfg(feature = "interruption-probe")]
fn checkpoint(phase: &str) {
    if std::env::var("SVS_SAVE_CHECKPOINT").as_deref() == Ok(phase) {
        println!("save-checkpoint {phase}");
        io::stdout().flush().unwrap();
        loop {
            std::thread::park();
        }
    }
}
#[cfg(not(feature = "interruption-probe"))]
fn checkpoint(_: &str) {}

// Check the entire tree. Never publish or remove third-party files in a
// staging directory left behind by a previous interrupted process.
fn check_tree(dir: &Path, files: &Files) -> Result<()> {
    validate_tree(dir, files, false)
}

fn validate_tree(dir: &Path, files: &Files, partial: bool) -> Result<()> {
    let mut todo = vec![dir.to_owned()];
    let mut seen = BTreeSet::new();
    while let Some(folder) = todo.pop() {
        for entry in fs::read_dir(&folder).map_err(message)? {
            let path = transaction::plain(&entry.map_err(message)?.path())?;
            let rel = path
                .strip_prefix(dir)
                .map_err(message)?
                .to_str()
                .ok_or("Invalid path")?
                .replace('\\', "/");
            if plan::metadata(&path)?.is_dir() {
                if !files.keys().any(|k| k.starts_with(&format!("{rel}/"))) {
                    return Err("Unexpected folder".into());
                }
                todo.push(path);
            } else {
                let data = files.get(&rel).ok_or("Unexpected file")?;
                if read(&path, data.len() as u64)?.1 != *data {
                    return Err(format!("SHA-256 · {rel}"));
                }
                seen.insert(rel);
            }
        }
    }
    if !partial && seen.len() != files.len() {
        return Err("Incomplete set / Неполный набор".into());
    }
    Ok(())
}

fn publish(dest: &Path, id: &str, files: &Files) -> Result<()> {
    let dest = transaction::plain(dest)?;
    let parent = dest.parent().ok_or("Missing destination folder")?;
    let _guard = backup::pin_directories(parent)?;
    let leaf = dest
        .file_name()
        .and_then(|n| n.to_str())
        .filter(|n| safe_leaf(n))
        .ok_or("Invalid destination")?;
    if dest.try_exists().map_err(message)? {
        return Err("Choose a new folder / Укажите новую папку".into());
    }
    let key = sha(format!("{id}/{leaf}").as_bytes());
    let mut stage = transaction::plain(&parent.join(format!(".svs-{}.pending", &key[..32])))?;
    if stage.try_exists().map_err(message)? {
        let _hold = backup::pin_directories(&stage)?;
        if let Err(e) = validate_tree(&stage, files, true) {
            if !files.contains_key(MANIFEST) {
                return Err(format!(
                    "{e} · Choose another folder / Выберите другую папку"
                ));
            }
            // Backup destinations are content-addressed. A torn write must not
            // permanently prevent a fresh backup of the same slot and profile.
            stage =
                transaction::plain(&parent.join(format!(".svs-{}.pending", transaction::id())))?;
        }
    }
    if !stage.try_exists().map_err(message)? {
        fs::create_dir(&stage).map_err(message)?;
    }
    {
        let _hold = backup::pin_directories(&stage)?;
        // Write the .sav last. An interrupted attempt can be resumed with the
        // same archive and destination, without ever overwriting another file.
        let mut order = files.iter().collect::<Vec<_>>();
        order.sort_by_key(|(name, _)| name.to_ascii_lowercase().ends_with(".sav"));
        for (n, (name, data)) in order.into_iter().enumerate() {
            let path = transaction::plain(&stage.join(name))?;
            let folder = path.parent().unwrap();
            fs::create_dir_all(folder).map_err(message)?;
            let _guard = backup::pin_directories(folder)?;
            if !path.try_exists().map_err(message)? {
                transaction::new_file(&path, data)?;
            }
            if n == 0 {
                checkpoint("partial");
            }
        }
        check_tree(&stage, files)?;
    }
    checkpoint("ready");
    transaction::move_new(&stage, &dest)?;
    checkpoint("published");
    Ok(())
}

// The index points to a verified, immutable save generation. Selecting another
// profile thus changes the slot in the same commit, even after a crash.
fn test_files(store: &Store, name: &str, key: &str) -> Result<(Bundle, Files)> {
    let dir = home(store, name)?.join(format!("{key}{ARCHIVE}"));
    let doc = metadata(&dir, name, key)?;
    let mut data = collect(&dir, &doc.slot)?;
    if hashes(&data) != doc.hashes {
        return Err("Test slot checksum / Контрольная сумма тестового слота не совпала".into());
    }
    let bytes = read(&dir.join(MANIFEST), 8 << 20)?.1;
    if sha(&bytes) != key {
        return Err("Slot manifest changed".into());
    }
    data.insert(MANIFEST.into(), bytes);
    check_tree(&dir, &data)?;
    data.remove(MANIFEST);
    let slot = &doc.slot;
    let mut files = Files::new();
    for (path, bytes) in data {
        // Only the manual slot is remapped. SYSTEMSAVE and autosaves retain
        // their independently verified stand fixture.
        let rel = if let Some(suffix) = path.strip_prefix(&format!("PlaneptuneLua/{slot}/")) {
            format!("PlaneptuneLua/SAVE001.sav/{suffix}")
        } else {
            format!(
                "SAVE001.sav{}",
                path.strip_prefix(slot).ok_or("Unexpected sidecar")?
            )
        };
        files.insert(rel, bytes);
    }
    Ok((doc, files))
}

fn test_seed(store: &Store, index: &Index, name: &str, dest: &Path) -> Result<Value> {
    if index.selected_profile != name {
        return Err("Choose the active profile / Выберите текущий профиль".into());
    }
    let Some(key) = index.test_slots.get(name) else {
        return Ok(json!({"profile":name,"isolated":false}));
    };
    let dest = transaction::plain(dest)?;
    if fs::canonicalize(dest.parent().ok_or(USAGE)?)
        .map_err(message)?
        .starts_with(fs::canonicalize(&store.root).map_err(message)?)
    {
        return Err("Prepare outside the library".into());
    }
    let (doc, files) = test_files(store, name, key)?;
    let revision = Saved::capture(store, index, name)?.revision().to_owned();
    publish(&dest, key, &files)?;
    Ok(
        json!({"format":1,"isolated":true,"profile":name,"key":key,"slot":doc.slot,
        "revision":revision,"saved_revision":doc.snapshot.revision(),"hashes":hashes(&files)}),
    )
}

pub(super) fn run(
    store: &Store,
    index: &Index,
    name: &str,
    args: &[OsString],
    slot: Option<&Path>,
    out: Option<&Path>,
    expect: Option<&str>,
) -> Result<Value> {
    if !index.profiles.contains_key(name) {
        return Err("Unknown profile".into());
    }
    let items = args
        .iter()
        .map(|a| a.to_str().ok_or(USAGE))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let home = home(store, name)?;
    match items.as_slice() {
        ["list"] if slot.is_none() && out.is_none() && expect.is_none() => {
            let current = Saved::capture(store, index, name)?;
            let mut rows = Vec::new();
            for (id, dir) in archives(store, name)? {
                match metadata(&dir, name, &id) {
                    Ok(doc) => {
                        let modified = fs::metadata(dir)
                            .map_err(message)?
                            .modified()
                            .map_err(message)?
                            .duration_since(std::time::UNIX_EPOCH)
                            .map_err(message)?
                            .as_millis() as u64;
                        rows.push(
                            json!({"key":id,"slot":doc.slot,"revision":doc.snapshot.revision(),
                            "modified":modified,"files":doc.hashes.keys().collect::<Vec<_>>(),
                            "matches":current.revision()==doc.snapshot.revision()}),
                        );
                    }
                    Err(e) => rows.push(json!({"key":id,"error":e})),
                }
            }
            Ok(
                json!({"entries":rows,"revision":current.revision(),"test_key":index.test_slots.get(name),"approval":index.approval(name)?}),
            )
        }
        ["bind", _] | ["unbind"] if slot.is_none() && out.is_none() => {
            if expect != Some(index.approval(name)?.as_str()) || name != index.selected_profile {
                return Err("Profile changed / Изменился выбранный профиль".into());
            }
            let mut next = index.clone();
            if items[0] == "bind" {
                let key = items[1];
                if !digest_ok(key) {
                    return Err("Invalid archive ID".into());
                }
                test_files(store, name, key)?;
                next.test_slots.insert(name.into(), key.into());
            } else {
                next.test_slots.remove(name);
            }
            store.commit(index, &next, &mut [])?;
            Ok(json!({"profile":name,"test_key":next.test_slots.get(name)}))
        }
        ["test-seed"] if slot.is_none() && expect.is_none() => {
            test_seed(store, index, name, out.ok_or(USAGE)?)
        }
        ["backup"] | ["backup", _] if out.is_none() => {
            if items.len() == 2 && index.approval(name)? != items[1] {
                return Err("Profile changed / Профиль изменился".into());
            }
            let input = transaction::plain(slot.ok_or(USAGE)?)?;
            let file = input
                .file_name()
                .and_then(|v| v.to_str())
                .ok_or("Slot filename")?;
            let mut data = collect(input.parent().ok_or("Slot directory")?, file)?;
            let hashes = hashes(&data);
            if expect.is_some_and(|v| v != hashes[file]) {
                return Err("Slot changed / Слот изменился".into());
            }
            let snapshot = Saved::capture(store, index, name)?;
            let doc = Bundle {
                format: 1,
                profile: name.to_owned(),
                snapshot,
                slot: file.to_owned(),
                hashes,
            };
            let bytes = serde_json::to_vec_pretty(&doc).map_err(message)?;
            if bytes.len() > 8 << 20 {
                return Err("Manifest too large".into());
            }
            let id = sha(&bytes);
            data.insert(MANIFEST.into(), bytes);
            fs::create_dir_all(&home).map_err(message)?;
            let dest = home.join(format!("{id}{ARCHIVE}"));
            let reused = dest.try_exists().map_err(message)?;
            if reused {
                check_tree(&transaction::plain(&dest)?, &data)?;
            } else {
                publish(&dest, &id, &data)?;
            }
            Ok(
                json!({"key":id,"revision":doc.snapshot.revision(),"reused":reused,"files":doc.hashes.len()}),
            )
        }
        ["restore", id] | ["pin", id, _] if slot.is_none() && expect.is_none() && digest_ok(id) => {
            let dir = home.join(format!("{id}{ARCHIVE}"));
            let doc = metadata(&dir, name, id)?;
            let mut data = collect(&dir, &doc.slot)?;
            if hashes(&data) != doc.hashes {
                return Err("Backup SHA-256 / Повреждён архив".into());
            }
            if items[0] == "pin" {
                if out.is_some() {
                    return Err(USAGE.into());
                }
                doc.snapshot.save_as(store, index, name, items[2])?;
                return Ok(json!({"revision":doc.snapshot.revision()}));
            }
            let dest = transaction::plain(out.ok_or(USAGE)?)?;
            let parent = dest.parent().ok_or("Missing destination folder")?;
            if fs::canonicalize(parent)
                .map_err(message)?
                .starts_with(&fs::canonicalize(&store.root).map_err(message)?)
            {
                return Err(
                    "Restore outside the library / Восстановите за пределами библиотеки".into(),
                );
            }
            data.insert(MANIFEST.into(), read(&dir.join(MANIFEST), 8 << 20)?.1);
            if sha(&data[MANIFEST]) != *id {
                return Err("Manifest changed".into());
            }
            check_tree(&dir, &data)?;
            data.remove(MANIFEST);
            publish(&dest, id, &data)?;
            Ok(json!({"slot":doc.slot,"revision":doc.snapshot.revision(),"files":data.len()}))
        }
        _ => Err(USAGE.into()),
    }
}
