//! Read-only summary for the local support bundle. Never serialize user strings,
// paths, the index itself, error text or content from an archive or save.
use super::*;

fn inventory(root: &Path) -> Result<Value> {
    let file = transaction::plain(&root.join("library.json"))?;
    let input = package::plain_file(&file)?;
    let mut bytes = Vec::new();
    const MAX: u64 = 64 << 20;
    input
        .take(MAX + 1)
        .read_to_end(&mut bytes)
        .map_err(message)?;
    if bytes.len() as u64 > MAX {
        return Err("size".into());
    }
    let index: Index = serde_json::from_slice(&bytes).map_err(message)?;
    index.validate()?;
    let name = &index.selected_profile;
    let selected = &index.profiles[name];
    let mut active = Vec::new();
    for id in index.order(root, name)? {
        let hash = &selected[&id];
        let m = &index.packages[hash].manifest;
        let version = crate::version::release(&m.version)?;
        // Numeric public release components only. Suppress unusually long identifiers.
        let version = version
            .iter()
            .all(|n| *n < 1_000_000)
            .then(|| format!("{}.{}.{}", version[0], version[1], version[2]));
        active.push(json!({"version":version,"archive_sha256":hash}));
    }
    Ok(json!({"status":"ok","active":active}))
}
pub(super) fn summary(root: &Path) -> Value {
    let data = inventory(root).unwrap_or_else(|_| json!({"status":"unavailable","active":[]}));
    json!({"manager":env!("CARGO_PKG_VERSION"),"target_build":plan::BUILD,"library":data})
}
