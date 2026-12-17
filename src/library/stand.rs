use super::*;
pub(super) mod diagnose;
use crate::transaction::{LibraryJournal, LibrarySelection, Location};

fn copy_step(store: &Store, step: &plan::Step, stage: &Path, generated:&settings::Generated) -> Result<()> {
    for file in step.files.iter().filter(|file| file.action == "create") {
        let dest = stage.join(&file.path);
        let parent = dest.parent().ok_or("Missing staging parent")?;
        fs::create_dir_all(parent).map_err(message)?;
        let _dirs = backup::pin_directories(parent)?;
        if generated.write(file,&dest)? {continue;}
        let object = store.entry(&format!("objects/{}", file.sha256))?;
        let (size, hash) = backup::copy_and_hash(&object, Some(&dest))?;
        if size != file.size || hash != file.sha256 {
            return Err(format!("Library object changed: {}", file.path));
        }
    }
    Ok(())
}

#[derive(Default)]
struct Usage {
    files: u64,
    bytes: u64,
}

fn history_usage(dir: &Path) -> Result<Usage> {
    let mut total = Usage::default();
    if !transaction::plain(dir)?.try_exists().map_err(message)? { return Ok(total); }
    for entry in fs::read_dir(dir).map_err(message)? {
        let path = entry.map_err(message)?.path();
        let meta = plan::metadata(&path)?;
        if meta.is_dir() {
            let child = history_usage(&path)?;
            total.files += child.files;
            total.bytes += child.bytes;
        } else {
            total.files += 1;
            total.bytes += meta.len();
        }
    }
    Ok(total)
}

fn response(
    action: &str,
    loc: &Location,
    journal: LibraryJournal,
    root: &Path,
    changed: bool,
) -> Result<Value> {
    let bytes = journal
        .directory
        .as_deref()
        .map(history_usage)
        .transpose()?
        .unwrap_or_default().bytes;
    let all = history_usage(&loc.profile)?;
    let shared = history_usage(&loc.profile.join(backup::shared::OBJECTS))?;
    let same_library = journal.selection.as_ref().is_some_and(|s| s.root == root);
    Ok(
        json!({ "action": action, "stand": loc.stand, "history": loc.profile, "history_bytes": bytes,
        "total_history_bytes": all.bytes, "shared_backup_bytes": shared.bytes, "shared_backup_objects": shared.files,
        "same_library": same_library, "changed": changed, "journal": journal }),
    )
}

fn apply(
    loc: &mut Location,
    store: &Store,
    index: &Index,
    name: &str,
    root: &Path,
    journal: &LibraryJournal,
    preview:bool,
    diagnostic:bool,
) -> Result<(bool,crate::space::Report)> {
    let members = index
        .profiles
        .get(name)
        .ok_or_else(|| format!("Unknown profile: {name}"))?;
    if members.is_empty() {
        return Err("The selected library profile is empty".into());
    }
    let fields=fields::scan(store,index,name,&mut [])?;
    fields.ready()?;
    let selection = LibrarySelection {
        diagnostic:diagnostic.then_some(true),
        settings_revision:settings::revision(index,name)?,
        choices:fields.choices(),
        root: root.to_owned(),
        profile: name.to_owned(),
        packages: members.clone(),
    };
    match journal.state {
        "idle" | "rolled_back" => {}
        "applied" if journal.selection.as_ref() == Some(&selection) => {
            for sha in members.values() {
                trust::ensure(index,name,sha,&store.signer(sha,&index.packages[sha])?)?;
            }
            loc.active_profile()?
                .ok_or("Missing active library transaction")?;
            let mut budget=crate::space::Budget::default();
            budget.at(root,"library")?;
            budget.at(&loc.stand,"stand")?;
            budget.at(&loc.profile,"history")?;
            return Ok((false,budget.finish()));
        }
        _ => {
            return Err(
                "Roll back the active or interrupted stand transaction before applying a profile"
                    .into(),
            );
        }
    }
    let mut packages = Vec::new();
    for (id, sha) in members {
        let (p,proof) = store.checked(sha, &index.packages[sha])?;
        trust::ensure(index,name,sha,&proof)?;
        warn_code(&p.manifest,&proof);
        if p.manifest.id != *id {
            return Err(format!("Library profile ID mismatch: {id}"));
        }
        packages.push(p);
    }
    let requested = index.priority(name);
    fields.generated.project(&mut packages);
    overlap::select(&mut packages,&fields.files)?;
    // Location holds the shared client lock and has already verified the game fingerprints.
    let mut plan = plan::priority_plan(
        &loc.stand,
        &plan::Inventory::scan(&loc.stand)?,
        &packages,
        &requested,
    )?;
    fields.filter(&mut plan)?;
    let input = serde_json::to_vec_pretty(&plan).map_err(message)?;
    let base=backup::current(&loc.stand)?;
    let report=crate::space::installation(loc,&input,&plan,Some(&selection),&base)?;
    if preview{return Ok((true,report));}
    report.ensure()?;
    // Only a successful preflight may create battle.lock or a new history.
    let parent=loc.stand.parent().ok_or("Missing stand parent")?;
    // A diagnostic session already holds these locks across all its trials.
    let _activity=if diagnostic{Vec::new()}else{activity_locks(parent)?};
    if parent.join("character-session").exists(){return Err("A character session is active".into());}
    backup::verify_restored(&loc.stand,&base)?;
    loc.lock_for_write()?;
    transaction::install_plan(loc, &input, &plan, Some(selection), |step, stage| {
        copy_step(store, step, stage, &fields.generated)
    })?;
    Ok((true,report))
}

fn check_owner(
    journal: &LibraryJournal,
    root: &Path,
    name: Option<&str>,
    expect: Option<&str>,
) -> Result<()> {
    let selected = journal
        .selection
        .as_ref()
        .ok_or("No library transaction to roll back")?;
    if selected.root != root
        || name.is_some_and(|n| n != selected.profile)
        || expect.is_some_and(|id| Some(id) != journal.transaction.as_deref())
    {
        return Err(
            "The stand transaction belongs to a different library, profile or revision".into(),
        );
    }
    Ok(())
}

// Decide from the receipt, never from the currently selected profile. A completed
// ordinary installation stays active. Temporary diagnostic subsets must be rolled back.
fn needs_rollback(journal: &LibraryJournal, root: &Path) -> Result<bool> {
    match journal.state {
        "applied" if journal.selection.as_ref().is_some_and(|s|s.diagnostic==Some(true) && s.root==root)=>Ok(true),
        "idle" | "rolled_back" | "applied" | "foreign" => Ok(false),
        "interrupted" if journal.selection.as_ref().is_some_and(|s| s.root == root) => Ok(true),
        "interrupted" => Err("Interrupted transaction belongs to another library".into()),
        _ => Err("Unknown stand transaction state".into()),
    }
}

fn recover(loc: &mut Location, root: &Path, journal: LibraryJournal) -> Result<Value> {
    let rollback_needed = needs_rollback(&journal, root)?;
    let mut cleaned = 0;
    if journal.state != "foreign" && loc.profile.try_exists().map_err(message)? {
        loc.lock_for_write()?;
        if rollback_needed {
            transaction::rollback_locked(loc)?;
        }
        cleaned = transaction::recover_library_preparation(&loc.profile)?;
    }
    let result = if rollback_needed {
        let after = loc.library_journal()?;
        if after.state != "rolled_back" || after.transaction != journal.transaction {
            return Err("Could not confirm rollback of the interrupted transaction".into());
        }
        after
    } else {
        journal
    };
    // Startup should not enumerate historical backups or open the mod database.
    Ok(json!({"action":"recover", "changed":rollback_needed || cleaned != 0,
              "restored":rollback_needed, "cleaned":cleaned, "journal":result}))
}

// The route scripts and editor battle checks hold these existing locks while they
// prepare or run the same client. CharacterStand takes them in this order too.
pub(super) fn activity_locks(parent: &Path) -> Result<Vec<File>> {
    let mut guards = Vec::new();
    let route = parent
        .parent()
        .map(|p| p.join("Полёт на лесном склоне/route.lock"));
    let battle = parent.join("battle.lock");
    for path in route
        .iter()
        .filter(|p| p.is_file())
        .chain(std::iter::once(&battle))
    {
        let path = transaction::plain(path)?;
        let file = File::options()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(&path)
            .map_err(message)?;
        file.try_lock()
            .map_err(|e| format!("The shared stand is in use ({}): {e}", path.display()))?;
        guards.push(file);
    }
    Ok(guards)
}

pub(super) fn storage_paths(library:&Path,client:&Path)->Result<(PathBuf,PathBuf,PathBuf)> {
    let client = fs::canonicalize(transaction::plain(client)?).map_err(message)?;
    let marker = transaction::plain(&client.join(".svs-editor-client"))?;
    if fs::read_to_string(marker).map_err(message)?.trim() != "11797782" {
        return Err("Expected shared editor client for build 11797782".into());
    }
    let parent = client.parent().ok_or("Missing stand parent")?;
    let mut history_name = client
        .file_name()
        .ok_or("Missing client directory name")?
        .to_owned();
    history_name.push(".library-history");
    let history = parent.join(history_name);
    let root = fs::canonicalize(transaction::plain(library)?).map_err(message)?;
    if root.starts_with(&client)
        || root.starts_with(&history)
        || history.starts_with(&root)
        || client.starts_with(&root)
    {
        return Err("The library and the shared stand must have separate directories".into());
    }
    Ok((client,history,root))
}

pub(super) fn run(
    action: &str,
    library: &Path,
    client: &Path,
    name: Option<&str>,
    expect: Option<&str>,
    decision: Option<&str>,
) -> Result<Value> {
    let (client, history, root) = storage_paths(library,client)?;
    let parent=client.parent().ok_or("Missing stand parent")?;
    let _activity = if matches!(action,"stand-status"|"apply"|"apply-preview") {
        Vec::new()
    } else {
        activity_locks(parent)?
    };
    let mut loc = Location::open_preview(&client, &history)?;
    let journal = loc.library_journal()?;
    if action == "recover" {
        if name.is_some() {
            return Err("Recovery uses the journal, omit --profile".into());
        }
        return recover(&mut loc, &root, journal);
    }
    if action == "stand-status" {
        return response(action, &loc, journal, &root, false);
    }
    let changed = if matches!(action, "rollback-preview" | "rollback") {
        check_owner(&journal, &root, name, expect)?;
        let preview = action == "rollback-preview";
        if journal.state == "rolled_back" && !preview && decision.is_none() {
            false
        } else {
            loc.lock_for_write()?;
            if let Some(report) = transaction::review::run(&loc, &journal, preview, decision)? {
                return Ok(report);
            }
            true
        }
    } else {
        plan::metadata(&root.join("library.json"))?;
        let (store, index) = Store::open(&root)?;
        if let Some(expected)=expect {
            if index.approval(name.unwrap_or(&index.selected_profile))?!=expected {
                return Err("The approved profile changed. Review it again.".into())
            }
        }
        let preview=action=="apply-preview";
        let (changed,space)=apply(
            &mut loc,
            &store,
            &index,
            name.unwrap_or(&index.selected_profile),
            &root,
            &journal,
            preview,
            false,
        )?;
        if preview {
            return Ok(json!({"action":action,"would_change":changed,"changed":false,"space":space}));
        }
        let mut result=response(action,&loc,loc.library_journal()?,&root,changed)?;
        result["space"]=json!(space);
        result["would_change"]=json!(changed);
        return Ok(result);
    };
    response(action, &loc, loc.library_journal()?, &root, changed)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn startup_recovers_only_interrupted_own_library_installations() {
        let root = Path::new("library");
        let mut j = LibraryJournal::default();
        j.state = "interrupted";
        assert!(needs_rollback(&j, root).is_err());
        j.selection = Some(LibrarySelection {
            root: root.into(), profile: "Руж и Шинку".into(),
            packages: Default::default(), choices: Default::default(), settings_revision:None, diagnostic:None,
        });
        assert!(needs_rollback(&j, root).unwrap());
        assert!(needs_rollback(&j, Path::new("other")).is_err());
        for state in ["idle", "applied", "rolled_back", "foreign"] {
            j.state = state;
            assert!(!needs_rollback(&j, root).unwrap());
        }
    }
}
