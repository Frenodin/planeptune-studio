//! Peak additional allocation. A staging file moved on the same volume is
//! counted exactly once. No credit for files freed later in the transaction.
use crate::{backup, plan, transaction};
use serde::Serialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    path::Path,
};

type Result<T> = std::result::Result<T, String>;

#[derive(Debug)]
struct Volume {
    id: String,
    name: String,
    available: u64,
    cluster: u64,
}

#[cfg(windows)]
fn volume(path: &Path) -> Result<Volume> {
    use std::{ffi::OsStr, io, os::windows::ffi::OsStrExt};
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetVolumePathNameW(path: *const u16, root: *mut u16, len: u32) -> i32;
        fn GetVolumeNameForVolumeMountPointW(root: *const u16, id: *mut u16, len: u32) -> i32;
        fn GetDiskFreeSpaceExW(
            path: *const u16,
            free: *mut u64,
            total: *mut u64,
            unallocated: *mut u64,
        ) -> i32;
        fn GetDiskFreeSpaceW(
            root: *const u16,
            sectors: *mut u32,
            bytes: *mut u32,
            free: *mut u32,
            total: *mut u32,
        ) -> i32;
    }
    let path = transaction::plain(path)?;
    let parent = path
        .ancestors()
        .find(|p| p.is_dir())
        .ok_or("Missing volume")?;
    let dir = fs::canonicalize(parent).map_err(|e| e.to_string())?;
    let wide = |p: &OsStr| p.encode_wide().chain(Some(0)).collect::<Vec<_>>();
    let decode = |s: &[u16]| {
        String::from_utf16_lossy(&s[..s.iter().position(|v| *v == 0).unwrap_or(s.len())])
    };
    let input = wide(dir.as_os_str());
    let mut root = vec![0u16; 32768];
    let mut guid = [0u16; 128];
    let (mut free, mut sectors, mut bytes, mut unused, mut total) = (0, 0, 0, 0, 0);
    unsafe {
        if GetVolumePathNameW(input.as_ptr(), root.as_mut_ptr(), root.len() as u32) == 0
            || GetDiskFreeSpaceExW(
                input.as_ptr(),
                &mut free,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
            ) == 0
            || GetDiskFreeSpaceW(
                root.as_ptr(),
                &mut sectors,
                &mut bytes,
                &mut unused,
                &mut total,
            ) == 0
        {
            return Err(format!(
                "Disk space / Свободное место · {} · {}",
                parent.display(),
                io::Error::last_os_error()
            ));
        }
    }
    let name = decode(&root).trim_start_matches(r"\\?\").to_string();
    let id = if unsafe {
        GetVolumeNameForVolumeMountPointW(root.as_ptr(), guid.as_mut_ptr(), guid.len() as u32)
    } != 0
    {
        decode(&guid)
    } else {
        name.to_lowercase()
    };
    // Only the isolated test executable can lower the observed quota.
    #[cfg(feature = "interruption-probe")]
    if let Some(cap) = std::env::var("SVS_SPACE_TEST_BYTES")
        .ok()
        .and_then(|v| v.parse::<u64>().ok())
    {
        free = free.min(cap);
    }
    Ok(Volume {
        id,
        name,
        available: free,
        cluster: u64::from(sectors) * u64::from(bytes),
    })
}

#[cfg(not(windows))]
fn volume(_: &Path) -> Result<Volume> {
    Err("Windows disk accounting required".into())
}

#[derive(Default, Serialize, Debug)]
pub(crate) struct Drive {
    volume: String,
    roles: BTreeSet<&'static str>,
    available: u64,
    cluster: u64,
    library: u64,
    installation: u64,
    rollback: u64,
    temporary: u64,
    metadata: u64,
    reused: u64,
    required: u64,
    missing: u64,
}

pub(crate) enum Kind {
    Library,
    Install,
    Rollback,
    Temporary,
    Metadata,
}

impl Drive {
    pub(crate) fn file(&mut self, kind: Kind, bytes: u64) {
        let field = match kind {
            Kind::Library => &mut self.library,
            Kind::Install => &mut self.installation,
            Kind::Rollback => &mut self.rollback,
            Kind::Temporary => &mut self.temporary,
            Kind::Metadata => &mut self.metadata,
        };
        *field = field.saturating_add(bytes);
        let allocated = bytes.div_ceil(self.cluster).saturating_mul(self.cluster);
        self.required = self.required.saturating_add(allocated);
    }
    pub(crate) fn reuse(&mut self, bytes: u64) {
        self.reused = self.reused.saturating_add(bytes);
    }
    // Directory entries, lock files and filesystem metadata are estimates.
    pub(crate) fn reserve(&mut self, entries: u64) {
        self.file(
            Kind::Metadata,
            self.cluster
                .saturating_mul(entries)
                .saturating_add(64 * 1024),
        );
    }
}

#[derive(Default)]
pub(crate) struct Budget(BTreeMap<String, Drive>);

#[derive(Serialize, Debug)]
pub(crate) struct Report {
    pub(crate) ok: bool,
    drives: Vec<Drive>,
}

impl Budget {
    fn include(&mut self, vol: Volume, role: &'static str) -> Result<&mut Drive> {
        if vol.cluster == 0 {
            return Err("Unknown volume cluster size".into());
        }
        let d = self.0.entry(vol.id).or_insert_with(|| Drive {
            volume: vol.name,
            available: vol.available,
            cluster: vol.cluster,
            ..Default::default()
        });
        d.available = d.available.min(vol.available);
        d.roles.insert(role);
        Ok(d)
    }
    pub(crate) fn at(&mut self, path: &Path, role: &'static str) -> Result<&mut Drive> {
        self.include(volume(path)?, role)
    }
    pub(crate) fn finish(self) -> Report {
        let mut drives: Vec<_> = self.0.into_values().collect();
        for d in &mut drives {
            d.missing = d.required.saturating_sub(d.available);
        }
        Report {
            ok: drives.iter().all(|d| d.missing == 0),
            drives,
        }
    }
}
impl Report {
    pub(crate) fn ensure(&self) -> Result<()> {
        if self.ok {
            return Ok(());
        }
        Err(self.drives.iter().filter(|d|d.missing>0).map(|d|format!(
            "Недостаточно места / Not enough space · {} · нужно / required {} B · доступно / available {} B · не хватает / short {} B",
            d.volume,d.required,d.available,d.missing)).collect::<Vec<_>>().join("\n"))
    }
}

pub(crate) fn installation(
    loc: &transaction::Location,
    input: &[u8],
    plan: &plan::InstallPlan,
    library: Option<&transaction::LibrarySelection>,
    base: &backup::Backup,
) -> Result<Report> {
    use Kind::*;
    let mut budget = Budget::default();
    if let Some(selection) = library {
        budget.at(&selection.root, "library")?;
    }
    budget.at(&loc.stand, "stand")?;
    let d = budget.at(&loc.profile, "history")?;
    let mut dirs = BTreeSet::new();
    let mut paths = Vec::new();
    for file in plan.steps.iter().flat_map(|step| &step.files) {
        paths.push(&file.path);
        if file.action == "create" || library.is_none() {
            // The archive installer stages every entry. Library installs copy only new paths.
            d.file(
                if file.action == "create" {
                    Install
                } else {
                    Temporary
                },
                file.size,
            );
            for (end, _) in file.path.match_indices('/') {
                dirs.insert(&file.path[..end]);
            }
        } else {
            d.reuse(file.size);
        }
    }
    let mut seen = BTreeSet::new();
    let pool = loc.profile.join(backup::shared::OBJECTS);
    for f in &base.files {
        if library.is_some() {
            if !seen.insert(f.sha256.clone()) {
                d.reuse(f.size);
                continue;
            }
            let object = transaction::plain(&pool.join(&f.sha256))?;
            if object.try_exists().map_err(|e| e.to_string())? {
                if backup::copy_and_hash(&object, None)? != (f.size, f.sha256.clone()) {
                    return Err(format!(
                        "Damaged rollback object / Повреждена копия · {}",
                        f.path
                    ));
                }
                d.reuse(f.size);
                continue;
            }
        }
        d.file(Rollback, f.size);
    }
    // A legacy history can be migrated to the shared object pool on the next apply.
    if library.is_some() {
        transaction::migration_space(loc, d, &mut seen)?;
    }
    fn length<T: Serialize>(v: &T) -> Result<u64> {
        serde_json::to_vec_pretty(v)
            .map(|v| v.len() as u64)
            .map_err(|e| e.to_string())
    }
    let originals = length(base)?;
    let selection = length(&library)?;
    let path_bytes = length(&paths)?;
    let dir_bytes = length(&dirs)?;
    // Allow space for the receipt's eventual NTFS identities, plan, backup
    // manifest, original path list, transaction pointers and rollback markers.
    d.file(Metadata, input.len() as u64);
    d.file(Metadata, originals + path_bytes + 128 * paths.len() as u64);
    d.file(
        Metadata,
        selection
            + 2 * path_bytes
            + 3 * dir_bytes
            + 512 * paths.len() as u64
            + 160 * dirs.len() as u64
            + 4 * (loc.profile.as_os_str().len() + loc.stand.as_os_str().len()) as u64,
    );
    d.reserve(
        20 + 2 * dirs.len() as u64
            + if library.is_none() {
                base.dirs.len() as u64
            } else {
                0
            },
    );
    Ok(budget.finish())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn disk(id: &str, n: u64) -> Volume {
        Volume {
            id: id.into(),
            name: id.into(),
            available: n,
            cluster: 4096,
        }
    }
    #[test]
    fn peak_rounds_individual_files_and_combines_roles_only_on_one_volume() {
        let mut b = Budget::default();
        b.include(disk("A", 12000), "library")
            .unwrap()
            .file(Kind::Library, 1);
        b.include(disk("A", 8191), "stand")
            .unwrap()
            .file(Kind::Temporary, 1);
        b.include(disk("B", 9999999), "history")
            .unwrap()
            .file(Kind::Rollback, 5000);
        let s = b.finish();
        assert_eq!(s.drives.len(), 2);
        assert_eq!(s.drives[0].required, 8192);
        assert_eq!(s.drives[0].missing, 1);
        assert_eq!(s.drives[1].required, 8192);
        assert!(s.ensure().is_err());
    }
    #[test]
    fn exact_fit_and_noop_pass() {
        let mut b = Budget::default();
        b.include(disk("A", 0), "library").unwrap().reuse(9999);
        b.include(disk("B", 4096), "stand")
            .unwrap()
            .file(Kind::Install, 4096);
        b.finish().ensure().unwrap();
    }
}
