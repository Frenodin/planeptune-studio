//! Read-only dependency repair. Requested releases stay pinned. Every offered
//! combination goes through normal ordering, overlap and profile settings checks.
use super::*;
use std::collections::VecDeque;

const LIMIT: usize = 4096;
const MAX_PLANS: usize = 12;
const MAX_ISSUES: usize = 32;

#[derive(Clone, Serialize)]
struct Issue {
    chain: String,
    dependency: String,
    current: Option<String>,
    conflict: bool,
    requirement: String,
    found: Option<String>,
    available: Vec<String>,
}

#[derive(Serialize)]
struct Change {
    id: String,
    from: Option<String>,
    disabled: bool,
    to: String,
    sha256: String,
    reset: bool,
}
#[derive(Serialize)]
struct Alternative {
    token: String,
    order: Vec<String>,
    changes: Vec<Change>,
    unresolved: usize,
    dropped: usize,
    #[serde(skip)]
    members: Profile,
}
#[derive(Serialize)]
pub(super) struct Review {
    profile: String,
    before: Vec<String>,
    requested: Vec<String>,
    compatible: bool,
    issues: Vec<Issue>,
    errors: Vec<String>,
    plans: Vec<Alternative>,
    limited: bool,
}
impl Review {
    pub(super) fn choose(self, token: &str) -> Result<Profile> {
        self.plans.into_iter().find(|p|p.token==token).map(|p|p.members)
            .ok_or_else(||"Selection changed. Review dependencies again / Выбор изменился. Проверьте зависимости заново".into())
    }
    fn error(&mut self, err: String) {
        if self.errors.len() < 8 && !self.errors.contains(&err) {
            self.errors.push(err);
        }
    }
}

pub(super) fn report(
    store: &Store,
    old: &Index,
    next: &mut Index,
    name: &str,
    sources: &mut [Source],
    carry: bool,
) -> Result<(fields::Report, Vec<String>)> {
    let members = &next.profiles[name];
    let mut report = fields::scan(store, next, name, sources)?;
    let mut carried = Vec::new();
    if carry
        && old.choices.contains_key(name)
        && old.profiles.get(name).is_some_and(|p| {
            p.iter()
                .any(|(id, sha)| members.get(id).is_some_and(|s| s != sha))
        })
    {
        let previous = fields::scan(store, old, name, &mut [])?;
        let keep = report.carry_from(&previous);
        if !keep.is_empty() {
            carried.extend(keep.keys().cloned());
            next.choices.entry(name.into()).or_default().extend(keep);
            report = fields::scan(store, next, name, sources)?;
        }
    }
    Ok((report, carried))
}

struct Search<'a> {
    store: &'a Store,
    index: &'a Index,
    name: &'a str,
    sources: &'a mut [Source],
    pinned: Profile,
    releases: BTreeMap<String, Vec<String>>,
    seen: BTreeSet<[u8; 32]>,
    verified: BTreeMap<String, Result<()>>,
    seed: String,
    review: Review,
}

impl Search<'_> {
    fn label(&self, sha: &str) -> String {
        let m = &self.index.packages[sha].manifest;
        format!("{} {}", m.id, m.version)
    }
    // A changed parent can drop a newly discovered dependency. Prune only
    // transient additions, never a package the user already had in the profile.
    fn trim(&self, members: &mut Profile) {
        let mut live = BTreeSet::new();
        let mut todo = self
            .pinned
            .keys()
            .chain(self.index.profiles[self.name].keys())
            .collect::<Vec<_>>();
        while let Some(id) = todo.pop() {
            if !live.insert(id.clone()) {
                continue;
            }
            if let Some(sha) = members.get(id) {
                todo.extend(
                    self.index.packages[sha]
                        .manifest
                        .dependencies
                        .iter()
                        .map(|r| &r.id),
                );
            }
        }
        members.retain(|id, _| live.contains(id));
    }
    fn chain(&self, members: &Profile, owner: &str) -> String {
        let mut queue = VecDeque::new();
        let mut prev = BTreeMap::new();
        let mut incoming = BTreeSet::new();
        for sha in members.values() {
            for dep in &self.index.packages[sha].manifest.dependencies {
                incoming.insert(&dep.id);
            }
        }
        // Prefer a path from the newly requested mod. Also trace requirements
        // from existing top-level consumers when a provider itself is replaced.
        for root in self
            .pinned
            .keys()
            .chain(members.keys().filter(|k| !incoming.contains(k)))
        {
            if prev.insert(root.clone(), None).is_none() {
                queue.push_back(root.clone());
            }
        }
        while let Some(id) = queue.pop_front() {
            if id == owner {
                break;
            }
            for dep in &self.index.packages[&members[&id]].manifest.dependencies {
                if members.contains_key(&dep.id) && !prev.contains_key(&dep.id) {
                    prev.insert(dep.id.clone(), Some((id.clone(), dep.version.clone())));
                    queue.push_back(dep.id.clone());
                }
            }
        }
        let mut path = vec![self.label(&members[owner])];
        let mut node = owner;
        while let Some(Some((parent, range))) = prev.get(node) {
            path.push(format!("{}  [{}]", self.label(&members[parent]), range));
            node = parent;
        }
        path.reverse();
        path.join(" → ")
    }
    fn offer(&mut self, members: Profile) -> Result<()> {
        if self.review.plans.iter().any(|p| p.members == members) {
            return Ok(());
        }
        let index = self.index;
        let name = self.name;
        resolve(&self.store.root, index, members.clone(), false)?;
        let mut next = index.clone();
        next.profiles.insert(name.into(), members.clone());
        next.sync_order(&self.store.root, name)?;
        settings::prune(&mut next, name);
        let (report, carried) = report(self.store, index, &mut next, name, self.sources, true)?;
        let choices = report.choices();
        let dropped = index.choices.get(name).map_or(0, |c| {
            c.len().saturating_sub(
                choices.keys().filter(|k| c.contains_key(*k)).count() + carried.len(),
            )
        });
        let order = next.order(&self.store.root, name)?;
        let mut changes = Vec::new();
        for id in &order {
            let sha = &members[id];
            if index.profiles[name].get(id) == Some(sha) {
                continue;
            }
            if !self.sources.iter().any(|s| s.sha == *sha) {
                self.verified
                    .entry(sha.clone())
                    .or_insert_with(|| self.store.verified(sha, &index.packages[sha]).map(|_| ()))
                    .clone()?;
            }
            let disabled = index.disabled.get(name).and_then(|d| d.get(id));
            let old = index.profiles[name].get(id).or(disabled);
            let reset = old.is_some_and(|v| {
                v != sha && index.options.get(name).is_some_and(|s| s.contains_key(v))
            });
            changes.push(Change {
                id: id.clone(),
                from: old.map(|h| index.packages[h].manifest.version.clone()),
                disabled: disabled.is_some(),
                to: index.packages[sha].manifest.version.clone(),
                sha256: sha.clone(),
                reset,
            });
        }
        let digest = serde_json::to_vec(&(
            &self.seed,
            &self.pinned,
            &members,
            &order,
            &choices,
            report.unresolved,
        ))
        .map_err(message)?;
        self.review.plans.push(Alternative {
            token: format!("{:x}", Sha256::digest(digest)),
            order,
            changes,
            unresolved: report.unresolved,
            dropped,
            members,
        });
        Ok(())
    }
    fn visit(&mut self, mut members: Profile, depth: usize) -> Result<()> {
        if self.seen.len() >= LIMIT || self.review.plans.len() >= MAX_PLANS || depth > 128 {
            self.review.limited = true;
            return Ok(());
        }
        let index = self.index;
        self.trim(&mut members);
        // Each hash is fixed-width and identifies a unique package ID.
        // Keep only a digest per visited state, even in a large profile.
        let mut digest = Sha256::new();
        for hash in members.values() {
            digest.update(hash.as_bytes());
        }
        if !self.seen.insert(digest.finalize().into()) {
            return Ok(());
        }
        let mut first = None;
        for (owner, hash) in &members {
            let m = &index.packages[hash].manifest;
            for (conflict, dep) in m
                .dependencies
                .iter()
                .map(|r| (false, r))
                .chain(m.conflicts.iter().map(|r| (true, r)))
            {
                let found = members
                    .get(&dep.id)
                    .map(|sha| &index.packages[sha].manifest.version);
                let matches = found
                    .map(|v| version_matches(v, &dep.version))
                    .transpose()?
                    .unwrap_or(false);
                if matches != conflict {
                    continue;
                }
                if first.is_none() {
                    first = Some((owner.clone(), dep, conflict));
                }
                if self.review.issues.len() >= MAX_ISSUES {
                    self.review.limited = true;
                } else {
                    let chain = format!("{} → {}", self.chain(&members, owner), dep.id);
                    if !self.review.issues.iter().any(|i| {
                        i.chain == chain && i.requirement == dep.version && i.conflict == conflict
                    }) {
                        self.review.issues.push(Issue {
                            chain,
                            dependency: dep.id.clone(),
                            current: index.profiles[self.name]
                                .get(&dep.id)
                                .map(|h| index.packages[h].manifest.version.clone()),
                            conflict,
                            requirement: dep.version.clone(),
                            found: found.cloned(),
                            available: self
                                .releases
                                .get(&dep.id)
                                .into_iter()
                                .flatten()
                                .map(|h| index.packages[h].manifest.version.clone())
                                .collect(),
                        });
                    }
                }
            }
        }
        let Some((owner, dep, conflict)) = first else {
            if let Err(e) = self.offer(members) {
                self.review.error(e);
            }
            return Ok(());
        };
        // Repair either endpoint. A replacement provider may itself have a
        // different dependency tree. Never silently remove a conflicting mod.
        for id in [&dep.id, &owner] {
            if self.pinned.contains_key(id) {
                continue;
            }
            for sha in self.releases.get(id).cloned().unwrap_or_default() {
                if members.get(id) == Some(&sha) {
                    continue;
                }
                if id == &dep.id
                    && version_matches(&index.packages[&sha].manifest.version, &dep.version)?
                        == conflict
                {
                    continue;
                }
                let mut candidate = members.clone();
                candidate.insert(id.clone(), sha);
                self.visit(candidate, depth + 1)?;
                if self.seen.len() >= LIMIT || self.review.plans.len() >= MAX_PLANS {
                    self.review.limited = true;
                    return Ok(());
                }
            }
        }
        Ok(())
    }
}

pub(super) fn inspect(
    store: &Store,
    index: &Index,
    name: &str,
    initial: Profile,
    pinned: Profile,
    sources: &mut [Source],
) -> Result<Review> {
    let mut releases = BTreeMap::<String, Vec<String>>::new();
    for (sha, r) in &index.packages {
        releases
            .entry(r.manifest.id.clone())
            .or_default()
            .push(sha.clone());
    }
    for records in releases.values_mut() {
        records.sort_by_cached_key(|sha| {
            std::cmp::Reverse(crate::version::release(&index.packages[sha].manifest.version).ok())
        });
    }
    let before = index.order(&store.root, name)?;
    let mut search = Search {
        store,
        index,
        name,
        sources,
        pinned,
        releases,
        seen: BTreeSet::new(),
        verified: BTreeMap::new(),
        seed: index.approval(name)?,
        review: Review {
            profile: name.into(),
            before,
            requested: vec![],
            compatible: false,
            issues: vec![],
            plans: vec![],
            errors: vec![],
            limited: false,
        },
    };
    search.review.requested = search
        .pinned
        .values()
        .map(|sha| search.label(sha))
        .collect();
    if let Ok(automatic) = resolve(&store.root, index, initial.clone(), true) {
        match search.offer(automatic) {
            Ok(()) => {
                search.review.compatible = true;
                return Ok(search.review);
            }
            Err(e) => search.review.error(e),
        }
    }
    search.visit(initial, 0)?;
    search.review.plans.sort_by_key(|p| {
        (
            p.unresolved,
            p.changes
                .iter()
                .filter(|c| c.from.is_some() && !c.disabled)
                .count(),
            p.changes.len(),
        )
    });
    Ok(search.review)
}
