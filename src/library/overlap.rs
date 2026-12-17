//! Opaque resources can only be selected whole. Archive verification and exports
//! always use the original manifests. Projection is limited to library planning.
use super::*;

#[derive(Serialize)]
pub(super) struct Offer {
    owner: String,
    version: String,
    pub sha: String,
    path: String,
    file_hash: String,
    size: u64,
}

#[derive(Serialize)]
pub(super) struct FileChoice {
    pub key: String,
    pub token: String,
    pub offers: Vec<Offer>,
    pub conflict: bool,
    pub selected: Option<String>,
}

pub(super) fn groups<'a>(
    packages: impl Iterator<Item = (&'a Manifest, &'a str)>,
    choices: Option<&Profile>,
) -> Result<Vec<FileChoice>> {
    let mut paths = BTreeMap::<String, Vec<(&Manifest, &str, &FileEntry)>>::new();
    let mut protected = BTreeSet::new();
    for (m, sha) in packages {
        let code: BTreeSet<_> = package::code_paths(m).into_iter().collect();
        for f in &m.files {
            let path = f.path.to_ascii_lowercase();
            if f.kind != "resource" || code.contains(f.path.as_str())
                || path.ends_with(".svsfield.json") || path.ends_with(".dll.disabled") {
                protected.insert(path);
                continue;
            }
            paths.entry(path).or_default().push((m,sha,f));
        }
    }
    let mut result = Vec::new();
    for (key, entries) in paths {
        // Leave mixed-kind collisions to the strict planner, including DLL aliases.
        if entries.len() < 2 || protected.contains(&key) { continue; }
        let mut offers: Vec<_> = entries.into_iter().map(|(m,sha,f)| Offer {
            owner: m.id.clone(), version: m.version.clone(), sha: sha.to_owned(),
            path: f.path.clone(), file_hash: f.sha256.clone(), size: f.size,
        }).collect();
        offers.sort_by(|a,b| a.owner.cmp(&b.owner));
        let token = format!("{:x}", Sha256::digest(
            serde_json::to_vec(&("resource-v1", &key, &offers)).map_err(message)?
        ));
        let first = &offers[0];
        let conflict = offers.iter().any(|o| o.file_hash != first.file_hash || o.size != first.size);
        let selected = if conflict {
            choices.and_then(|m| m.get(&token))
                .filter(|sha| offers.iter().any(|o| &o.sha == *sha)).cloned()
        } else {
            Some(first.sha.clone())
        };
        result.push(FileChoice { key, token, offers, conflict, selected });
    }
    Ok(result)
}

// Only for dependency and load-order validation against an empty inventory.
// One representative retains the destination, so parent collisions still fail.
pub(super) fn for_order(packages: &mut [Package]) -> Result<()> {
    let mut files = groups(packages.iter().map(|p| (&p.manifest, p.archive_sha256.as_str())), None)?;
    for file in &mut files {
        file.selected = Some(file.offers[0].sha.clone());
    }
    select(packages, &files)
}

pub(super) fn select(packages: &mut [Package], files: &[FileChoice]) -> Result<()> {
    let mut winners = BTreeMap::new();
    for file in files {
        let winner = file.selected.as_ref().ok_or_else(|| format!(
            "Unresolved resource {}. Open Mods → Conflicts / Моды → Конфликты", file.key
        ))?;
        winners.insert(file.key.as_str(), winner);
    }
    if !winners.is_empty() {
        for p in packages {
            p.manifest.files.retain(|f| winners.get(f.path.to_ascii_lowercase().as_str())
                .is_none_or(|winner| **winner == p.archive_sha256));
        }
    }
    Ok(())
}
