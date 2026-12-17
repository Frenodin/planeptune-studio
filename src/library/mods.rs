//! Profile priority is independent of table sorting. Disabled releases keep
//! their slots but never enter the deployment, verification or export set.
use super::*;

impl Index {
    fn included(&self, name: &str, id: &str) -> bool {
        self.profiles[name].contains_key(id)
            || self.disabled.get(name).is_some_and(|d| d.contains_key(id))
    }

    pub(super) fn validate_priorities(&self) -> Result<()> {
        for (name, disabled) in &self.disabled {
            let active = self.profiles.get(name).ok_or("Unknown disabled profile")?;
            for (id, sha) in disabled {
                if active.contains_key(id) || self.packages.get(sha).is_none_or(|r| r.manifest.id != *id) {
                    return Err(format!("Invalid disabled package {id} in profile {name}"));
                }
            }
        }
        for (name, order) in &self.priorities {
            if !self.profiles.contains_key(name)
                || order.iter().collect::<BTreeSet<_>>().len() != order.len()
                || order.iter().any(|id| !self.included(name, id))
            {
                return Err("Invalid library priority list".into());
            }
        }
        Ok(())
    }

    pub(super) fn priority(&self, name: &str) -> Vec<String> {
        let active = &self.profiles[name];
        let mut order = Vec::new();
        let mut seen = BTreeSet::new();
        for id in self.priorities.get(name).into_iter().flatten().chain(active.keys()) {
            if active.contains_key(id) && seen.insert(id) { order.push(id.clone()); }
        }
        order
    }

    fn packages_for(&self, name: &str) -> Vec<Package> {
        self.profiles[name].values().map(|sha| Package {
            manifest: self.packages[sha].manifest.clone(), archive_sha256: sha.clone(),
        }).collect()
    }

    pub(super) fn order(&self, root: &Path, name: &str) -> Result<Vec<String>> {
        let requested = self.priority(name);
        if requested.is_empty() { return Ok(requested); }
        let mut packages = self.packages_for(name);
        overlap::for_order(&mut packages)?;
        let plan = plan::priority_plan(root, &plan::Inventory::default(), &packages, &requested)?;
        Ok(plan.steps.into_iter().map(|step| step.id).collect())
    }

    pub(super) fn remember_order(&mut self, root: &Path, name: &str) -> Result<()> {
        if !self.priorities.contains_key(name) {
            self.priorities.insert(name.to_owned(), self.order(root, name)?);
        }
        Ok(())
    }

    pub(super) fn sync_order(&mut self, root: &Path, name: &str) -> Result<()> {
        let active = &self.profiles[name];
        if let Some(disabled) = self.disabled.get_mut(name) {
            disabled.retain(|id, _| !active.contains_key(id));
            if disabled.is_empty() { self.disabled.remove(name); }
        }
        if let Some(mut order) = self.priorities.remove(name) {
            order.retain(|id| self.included(name, id));
            if !order.is_empty() {
                self.priorities.insert(name.to_owned(), order);
                // A new release may introduce a dependency ahead of an old slot.
                let mut sorted = self.order(root, name)?.into_iter();
                let slots = self.priorities.get_mut(name).unwrap();
                for id in slots.iter_mut().filter(|id| active.contains_key(*id)) {
                    *id = sorted.next().ok_or("Missing priority slot")?;
                }
                slots.extend(sorted);
            }
        }
        Ok(())
    }

    pub(super) fn move_package(&mut self, root: &Path, name: &str, items: &[OsString]) -> Result<()> {
        let [from, to] = items else { return Err("Expected source and target package hashes".into()); };
        self.remember_order(root, name)?;
        let mut order = self.order(root, name)?;
        let position = |arg: &OsString| {
            order.iter().position(|id| Some(self.profiles[name][id].as_str()) == arg.to_str())
                .ok_or("Select two enabled packages in the current profile")
        };
        let (a, b) = (position(from)?, position(to)?);
        let id = order.remove(a);
        order.insert(b, id);
        let mut seen = BTreeSet::new();
        for id in &order {
            for dep in &self.packages[&self.profiles[name][id]].manifest.dependencies {
                if !seen.contains(&dep.id) {
                    return Err(format!("Dependency order: {} -> {}", dep.id, id));
                }
            }
            seen.insert(id.clone());
        }
        let mut sorted = order.into_iter();
        for id in self.priorities.get_mut(name).unwrap() {
            if self.profiles[name].contains_key(id) {
                *id = sorted.next().ok_or("Missing order entry")?;
            }
        }
        Ok(())
    }
}

pub(super) fn list(store: &Store, index: &Index, name: &str, target: Option<&Path>) -> Result<Value> {
    let fields=fields::scan(store,index,name,&mut [])?;
    let order = index.order(&store.root, name)?;
    let mut error = String::new();
    let inventory = target.and_then(|path| match plan::Inventory::scan(path) {
        Ok(inv) => Some(inv),
        Err(e) => { error = e; None }
    });
    let mut owners: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    let mut usage: BTreeMap<&str, BTreeSet<&str>> = BTreeMap::new();
    for (sha, record) in &index.packages {
        for f in &record.manifest.files {
            usage.entry(&f.sha256).or_default().insert(sha);
        }
    }
    let mut packages = Vec::new();
    for (sha, record) in &index.packages {
        let m = &record.manifest;
        let mut unique = 0;
        let mut counted = BTreeSet::new();
        let mut matches = 0;
        let mut disabled_files = 0;
        for f in &m.files {
            if usage[f.sha256.as_str()].len() == 1 && counted.insert(&f.sha256) { unique += f.size; }
            if let Some(inv) = &inventory {
                let dll = f.path.to_lowercase().ends_with(".dll");
                let expected=if index.profiles[name].get(&m.id)==Some(sha){fields.generated.expected(f)}else{f};
                if inv.matches_file(&f.path, expected)? {
                    matches += 1;
                    if dll { owners.entry(f.path.to_lowercase()).or_default().insert(m.id.clone()); }
                }
                if dll {
                    let path = format!("{}.disabled", f.path);
                    if inv.matches_file(&path, f)? {
                        disabled_files += 1;
                        owners.entry(path.to_lowercase()).or_default().insert(m.id.clone());
                    }
                }
            }
        }
        let state = if inventory.is_none() { "unknown" }
            else if matches == m.files.len() && disabled_files == 0 { "installed" }
            else if disabled_files > 0 && matches + disabled_files == m.files.len() { "disabled" }
            else if matches + disabled_files > 0 { "partial" } else { "absent" };
        let proof=store.signer(sha,record)?;
        packages.push(json!({
            "policy":trust::summary(index,name,sha,&proof),
            "id": m.id, "version": m.version, "sha256": sha, "signature":proof, "code_paths":package::code_paths(m),
            "active": index.profiles[name].get(&m.id) == Some(sha),
            "disabled": index.disabled.get(name).and_then(|d| d.get(&m.id)) == Some(sha),
            "preview_sha": record.preview_sha(), "bytes": record.archive_bytes, "unique_bytes": unique, "state": state,
            "dependencies": m.dependencies, "conflicts": m.conflicts,
            "paths": m.files.iter().map(|f| &f.path).collect::<Vec<_>>(),
        }));
    }
    let mut modules = Vec::new();
    let mut preview = None;
    let mut conflict = String::new();
    if let (Some(inv), Some(path)) = (&inventory, target) {
        for file in inv.modules(path) {
            let owner = owners.get(&file.to_lowercase()).filter(|s| s.len() == 1).and_then(|s| s.first());
            modules.push(json!({"path":file, "owner":owner}));
        }
        if !order.is_empty() {
            let mut candidates=index.packages_for(name);
            fields.generated.project(&mut candidates);
            match overlap::select(&mut candidates,&fields.files)
                .and_then(|_| plan::priority_plan(path, inv, &candidates, &order)) {
                Ok(mut plan) => match fields.filter(&mut plan) {
                    Ok(()) => preview = Some(plan),
                    Err(e) => conflict=e,
                },
                Err(e) => conflict = e,
            }
        }
    }
    Ok(json!({
        "profile":name, "profiles":index.profiles.keys().collect::<Vec<_>>(),
        "packages":packages, "order":order, "modules":modules,
        "error":error, "preview":preview, "conflict":conflict, "fields":fields.groups, "unresolved":fields.unresolved,
        "merged_records":fields.records, "file_conflicts":fields.files, "looks":fields.looks
    }))
}
