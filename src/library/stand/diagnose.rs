//! Dependency-preserving reduction. No diagnostic subset is stored as a profile.
use super::*;

const LIMIT: usize = 160;
#[derive(Clone, Copy, PartialEq, Eq)]
enum Verdict {
    Present,
    Absent,
    Stop,
    Limit,
}

fn without(index: &Index, name: &str, order: &[String], omit: &[String]) -> Vec<String> {
    // order is topological. Never deploy a consumer after omitting its provider.
    let mut kept = BTreeSet::<String>::new();
    let mut result = Vec::new();
    for id in order {
        if omit.contains(id) {
            continue;
        }
        let m = &index.packages[&index.profiles[name][id]].manifest;
        if m.dependencies.iter().all(|d| kept.contains(&d.id)) {
            kept.insert(id.clone());
            result.push(id.clone());
        }
    }
    result
}

fn reduce(
    mut current: Vec<String>,
    mut trial: impl FnMut(&[String], &str) -> Result<Verdict>,
    mut omit: impl FnMut(&[String], &[String]) -> Vec<String>,
) -> Result<(&'static str, Vec<String>)> {
    let mut tried = BTreeSet::new();
    macro_rules! test {
        ($ids:expr,$phase:expr) => {
            match trial($ids, $phase)? {
                Verdict::Stop => return Ok(("stopped", vec![])),
                Verdict::Limit => return Ok(("limit", current)),
                Verdict::Present => true,
                Verdict::Absent => false,
            }
        };
    }
    if test!(&[], "base") {
        return Ok(("baseline", vec![]));
    }
    if !test!(&current, "full") {
        return Ok(("clear", vec![]));
    }
    // Test complements of successively smaller chunks. Two interacting mods
    // can be in opposite halves. Keep reducing until no single removal works.
    let mut parts = 2usize;
    while current.len() > 1 {
        let mut smaller = None;
        for chunk in current.chunks(current.len().div_ceil(parts)) {
            let next = omit(&current, chunk);
            if next.is_empty() || !tried.insert(next.clone()) {
                continue;
            }
            if test!(&next, "subset") {
                smaller = Some(next);
                break;
            }
        }
        if let Some(next) = smaller {
            current = next;
            parts = 2;
        } else if parts >= current.len() {
            break;
        } else {
            parts = (parts * 2).min(current.len());
        }
    }
    // Never use a cached positive for the final reproduction.
    if test!(&current, "repeat") {
        Ok(("confirmed", current))
    } else {
        Ok(("unstable", current))
    }
}

struct Session<'a> {
    loc: &'a mut Location,
    root: &'a Path,
    store: &'a Store,
    index: &'a Index,
    name: &'a str,
    base: backup::Backup,
    guided: bool,
    stream: bool,
    target: Option<String>,
    trials: Vec<Value>,
    skipped: bool,
}
fn ask(event: &Value, guided: bool) -> Result<Verdict> {
    let mut out = io::stdout().lock();
    writeln!(out, "@{}", event)
        .and_then(|_| out.flush())
        .map_err(message)?;
    let mut answer = String::new();
    io::stdin().read_line(&mut answer).map_err(message)?;
    Ok(
        match (guided, answer.trim().trim_start_matches('\u{feff}')) {
            (true, "problem") => Verdict::Present,
            (true, "ok") | (false, "next") => Verdict::Absent,
            _ => Verdict::Stop,
        },
    )
}
impl Session<'_> {
    fn restored(&self) -> Result<()> {
        if !matches!(self.loc.library_journal()?.state, "idle" | "rolled_back") {
            return Err("Stand has an outstanding transaction / Не завершён откат стенда".into());
        }
        backup::verify_restored(&self.loc.stand, &self.base)
    }
    fn trial(&mut self, ids: &[String], phase: &str) -> Result<Verdict> {
        if self.trials.len() >= LIMIT {
            return Ok(Verdict::Limit);
        }
        self.restored()?;
        let mut subset = self.index.clone();
        let wanted = ids.iter().collect::<BTreeSet<_>>();
        subset
            .profiles
            .get_mut(self.name)
            .unwrap()
            .retain(|id, _| wanted.contains(id));
        subset.priorities.insert(self.name.into(), ids.to_vec());
        settings::prune(&mut subset, self.name);
        if subset.order(&self.store.root, self.name)? != ids {
            return Err("Invalid diagnostic order".into());
        }
        let report = fields::scan(self.store, &subset, self.name, &mut [])?;
        let conflicts = report.blockers();
        let present = self.target.as_ref().is_some_and(|t| conflicts.contains(t));
        if !conflicts.is_empty() && !present {
            self.skipped = true;
        }
        let mut event = json!({"phase":phase,"number":self.trials.len()+1,"ids":ids,"conflicts":conflicts,
            "transaction":Value::Null,"observed":false,"restored":false});
        let mut result = if present {
            Verdict::Present
        } else {
            Verdict::Absent
        };
        let deploy = !ids.is_empty() && conflicts.is_empty();
        if deploy {
            let journal = self.loc.library_journal()?;
            apply(
                self.loc, self.store, &subset, self.name, self.root, &journal, false, true,
            )?;
        }
        // After publication, even an EOF, closed UI or failed observation must
        // pass through the normal owner-checked rollback and tree verification.
        let observation = (|| -> Result<()> {
            if deploy {
                let live = self.loc.library_journal()?;
                if live.state != "applied"
                    || live.selection.as_ref().is_none_or(|s| {
                        s.diagnostic != Some(true) || s.packages != subset.profiles[self.name]
                    })
                {
                    return Err("Diagnostic receipt mismatch".into());
                }
                self.loc
                    .active_profile()?
                    .ok_or("Missing diagnostic transaction")?;
                event["transaction"] = json!(live.transaction);
            }
            let prompt = self.guided && conflicts.is_empty();
            event["observe"] = json!(prompt);
            if self.stream {
                let answer = ask(&event, prompt)?;
                if answer == Verdict::Stop || prompt {
                    result = answer;
                }
                event["observed"] = json!(prompt && answer != Verdict::Stop);
            }
            Ok(())
        })();
        if deploy {
            let live = self.loc.library_journal()?;
            check_owner(&live, self.root, Some(self.name), None)?;
            if !live
                .selection
                .as_ref()
                .is_some_and(|s| s.diagnostic == Some(true))
            {
                return Err("Unexpected stand owner".into());
            }
            transaction::review::run(self.loc, &live, false, None)?;
        }
        self.restored()?;
        observation?;
        event["restored"] = json!(true);
        event["problem"] = json!(result == Verdict::Present);
        self.trials.push(event);
        Ok(result)
    }
}

pub(in crate::library) fn run(
    library: &Path,
    client: &Path,
    profile: Option<&str>,
    expect: Option<&str>,
    items: &[OsString],
) -> Result<Value> {
    let [mode] = items else {
        return Err(USAGE.into());
    };
    let (guided, stream) = match mode.to_str() {
        Some("auto") => (false, false),
        Some("steps") => (false, true),
        Some("guided") => (true, true),
        _ => return Err(USAGE.into()),
    };
    let (client, history, root) = storage_paths(library, client)?;
    let _activity = activity_locks(client.parent().ok_or(USAGE)?)?;
    let mut loc = Location::open_preview(&client, &history)?;
    if !matches!(loc.library_journal()?.state, "idle" | "rolled_back") {
        return Err(
            "Roll back the active profile first / Сначала откатите активный профиль".into(),
        );
    }
    let (store, index) = Store::open(&root)?;
    let name = profile.unwrap_or(&index.selected_profile);
    let members = index
        .profiles
        .get(name)
        .ok_or("Unknown profile / Нет профиля")?;
    if members.is_empty() {
        return Err("Empty profile / Профиль пуст".into());
    }
    if expect != Some(index.approval(name)?.as_str()) {
        return Err("Review the profile again / Проверьте профиль заново".into());
    }
    for sha in members.values(){
        trust::ensure(&index,name,sha,&store.signer(sha,&index.packages[sha])?)?;
    }
    let original = package::sha256_file(&root.join("library.json"))?;
    let base = backup::current(&loc.stand)?;
    let baseline = format!(
        "{:x}",
        Sha256::digest(serde_json::to_vec(&base).map_err(message)?)
    );
    let order = index.order(&store.root, name)?;
    let report = fields::scan(&store, &index, name, &mut [])?;
    if guided {
        report.ready()?;
    }
    let target = report.blockers().into_iter().next();
    let mut s = Session {
        loc: &mut loc,
        root: &root,
        store: &store,
        index: &index,
        name,
        base,
        guided,
        stream,
        target,
        trials: vec![],
        skipped: false,
    };
    let search = reduce(
        order,
        |ids, phase| s.trial(ids, phase),
        |ids, omit| without(&index, name, ids, omit),
    );
    let (mut status, ids) = search?;
    s.restored()?;
    if original != package::sha256_file(&root.join("library.json"))? {
        return Err("Library changed during diagnosis".into());
    }
    if status == "confirmed" && s.skipped {
        status = "partial";
    }
    let dependencies = ids
        .iter()
        .flat_map(|id| {
            index.packages[&members[id]]
                .manifest
                .dependencies
                .iter()
                .map(|d| &d.id)
        })
        .collect::<BTreeSet<_>>();
    let roots = ids
        .iter()
        .filter(|id| !dependencies.contains(id))
        .collect::<Vec<_>>();
    Ok(
        json!({"status":status,"profile":name,"guided":guided,"target":s.target,"subset":ids,
        "roots":roots,"dependencies":dependencies,"trials":s.trials,"restored":true,"baseline":baseline,
        "profile_sha256":original,"stand":client}),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    fn search(mut check: impl FnMut(&[String], &str) -> Verdict) -> (&'static str, Vec<String>) {
        reduce(
            (1..=8).map(|i| i.to_string()).collect(),
            |s, p| Ok(check(s, p)),
            |ids, omit| ids.iter().filter(|x| !omit.contains(x)).cloned().collect(),
        )
        .unwrap()
    }
    #[test]
    fn separated_pair_repeated() {
        let mut repeats = 0;
        let (status, set) = search(|ids, p| {
            if p == "repeat" {
                repeats += 1;
            }
            if ids.iter().any(|i| i == "2") && ids.iter().any(|i| i == "7") {
                Verdict::Present
            } else {
                Verdict::Absent
            }
        });
        assert_eq!(status, "confirmed");
        assert_eq!(set, ["2", "7"]);
        assert_eq!(repeats, 1);
    }
    #[test]
    fn no_false_confirmations() {
        assert_eq!(search(|_, _| Verdict::Absent).0, "clear");
        assert_eq!(search(|_, _| Verdict::Present).0, "baseline");
        assert_eq!(search(|_, _| Verdict::Stop).0, "stopped");
        assert_eq!(search(|_, _| Verdict::Limit).0, "limit");
        assert_eq!(
            search(|ids, p| if p != "repeat" && ids.iter().any(|i| i == "4") {
                Verdict::Present
            } else {
                Verdict::Absent
            })
            .0,
            "unstable"
        );
    }
}
