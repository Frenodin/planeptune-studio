use crate::package::validate_path;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;
use std::fs::{self, File, Metadata, OpenOptions};
use std::io::{Read, Write};
use std::path::{Component, Path};

pub(crate) mod shared;

const ROOT: &str = "BepInEx/plugins";

#[derive(Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Backup {
    pub format: u32,
    pub root: String,
    pub dirs: Vec<String>,
    pub files: Vec<FileRecord>,
    pub targets: Vec<TargetRecord>,
}

#[derive(Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct FileRecord {
    pub path: String,
    pub size: u64,
    pub sha256: String,
}

#[derive(Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TargetRecord {
    pub path: String,
    pub previous: String,
}

fn io_error(path: &Path) -> impl Fn(std::io::Error) -> String + '_ {
    move |err| format!("{}: {err}", path.display())
}

fn reparse(meta: &Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        meta.file_attributes() & 0x400 != 0
    }
    #[cfg(not(windows))]
    {
        meta.file_type().is_symlink()
    }
}

fn directory(path: &Path) -> Result<File, String> {
    let mut options = File::options();
    options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        // Read attributes only, pin this name against renames, and open the
        // reparse point itself. Child files may still be read or created.
        options
            .access_mode(0x80)
            .share_mode(3)
            .custom_flags(0x02200000);
    }
    let before = fs::symlink_metadata(path).map_err(io_error(path))?;
    if !before.is_dir() || reparse(&before) {
        return Err(format!("expected plain directory: {}", path.display()));
    }
    let handle = options.open(path).map_err(io_error(path))?;
    let meta = handle.metadata().map_err(io_error(path))?;
    if !meta.is_dir() || reparse(&meta) {
        return Err(format!("directory changed: {}", path.display()));
    }
    Ok(handle)
}

pub(crate) fn pin_directories(path: &Path) -> Result<Vec<File>, String> {
    let path = std::path::absolute(path).map_err(io_error(path))?;
    if path.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(format!("unexpected parent component: {}", path.display()));
    }
    let chain: Vec<_> = path.ancestors().collect();
    chain.into_iter().rev().map(directory).collect()
}

fn read_file(path: &Path) -> Result<File, String> {
    let before = fs::symlink_metadata(path).map_err(io_error(path))?;
    if !before.is_file() || reparse(&before) {
        return Err(format!("expected regular file: {}", path.display()));
    }
    let mut options = File::options();
    options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        options.share_mode(1).custom_flags(0x00200000);
    }
    let file = options.open(path).map_err(io_error(path))?;
    let meta = file.metadata().map_err(io_error(path))?;
    if !meta.is_file() || reparse(&meta) {
        return Err(format!("file changed: {}", path.display()));
    }
    Ok(file)
}

pub(crate) fn copy_and_hash(source: &Path, destination: Option<&Path>) -> Result<(u64, String), String> {
    let mut input = read_file(source)?;
    let mut output = destination
        .map(|p| File::create_new(p).map_err(io_error(p)))
        .transpose()?;
    let mut hash = Sha256::new();
    let mut size = 0;
    let mut buffer = [0; 65536];
    loop {
        let n = input.read(&mut buffer).map_err(io_error(source))?;
        if n == 0 {
            break;
        }
        hash.update(&buffer[..n]);
        size += n as u64;
        if let Some(writer) = &mut output {
            writer
                .write_all(&buffer[..n])
                .map_err(|e| format!("writing backup for {}: {e}", source.display()))?;
        }
    }
    if let Some(writer) = output {
        writer
            .sync_all()
            .map_err(|e| format!("syncing backup: {e}"))?;
    }
    Ok((size, format!("{:x}", hash.finalize())))
}

#[derive(Default)]
struct Tree {
    dirs: Vec<String>,
    files: Vec<FileRecord>,
}

impl Tree {
    fn scan(base: &Path, copy_to: Option<&Path>) -> Result<Self, String> {
        let _parents = pin_directories(&base.join("BepInEx"))?;
        let mut tree = Self::default();
        tree.visit(base, ROOT, copy_to)?;
        tree.dirs.sort();
        tree.files.sort_by(|a, b| a.path.cmp(&b.path));
        Ok(tree)
    }

    fn visit(&mut self, base: &Path, relative: &str, copy_to: Option<&Path>) -> Result<(), String> {
        let path = base.join(relative);
        let _dir = directory(&path)?;
        let _output = if let Some(dest) = copy_to {
            let dst = dest.join(relative);
            fs::create_dir(&dst).map_err(io_error(&dst))?;
            Some(directory(&dst)?)
        } else {
            None
        };
        self.dirs.push(relative.to_owned());
        let mut names = BTreeSet::new();
        for entry in fs::read_dir(&path).map_err(io_error(&path))? {
            let entry = entry.map_err(io_error(&path))?;
            let name = entry
                .file_name()
                .into_string()
                .map_err(|_| "non-Unicode plugin name")?;
            if name.contains('\\') || !names.insert(name.to_lowercase()) {
                return Err(format!("ambiguous plugin name {relative}/{name}"));
            }
            let key = format!("{relative}/{name}");
            let source = entry.path();
            let meta = fs::symlink_metadata(&source).map_err(io_error(&source))?;
            if reparse(&meta) {
                return Err(format!("link in plugin tree: {key}"));
            } else if meta.is_dir() {
                self.visit(base, &key, copy_to)?;
            } else if meta.is_file() {
                let dest = copy_to.map(|p| p.join(&key));
                let (size, sha256) = copy_and_hash(&source, dest.as_deref())?;
                self.files.push(FileRecord {
                    path: key,
                    size,
                    sha256,
                });
            } else {
                return Err(format!("unsupported entry: {key}"));
            }
        }
        Ok(())
    }

    fn snapshot(self, targets: &[String]) -> Result<Backup, String> {
        let known_files: BTreeSet<_> = self.files.iter().map(|f| f.path.to_lowercase()).collect();
        let known_dirs: BTreeSet<_> = self.dirs.iter().map(|s| s.to_lowercase()).collect();
        let mut seen = BTreeSet::new();
        let mut records = Vec::new();
        for path in targets {
            validate_path(path)?;
            let key = path.to_ascii_lowercase();
            if known_dirs.contains(&key) || !seen.insert(key.clone()) {
                return Err(format!("conflicting backup target: {path}"));
            }
            records.push(TargetRecord {
                path: path.clone(),
                previous: if known_files.contains(&key) {
                    "file"
                } else {
                    "absent"
                }
                .into(),
            });
        }
        records.sort_by(|a, b| a.path.cmp(&b.path));
        Ok(Backup {
            format: 1,
            root: ROOT.into(),
            dirs: self.dirs,
            files: self.files,
            targets: records,
        })
    }
}

fn exact_children(parent: &Path, expected: &[&str]) -> Result<(), String> {
    let mut names = Vec::new();
    for entry in fs::read_dir(parent).map_err(io_error(parent))? {
        names.push(entry.map_err(io_error(parent))?.file_name());
    }
    names.sort();
    if names.len() != expected.len() || names.iter().zip(expected).any(|(a, b)| a != *b) {
        return Err(format!("unexpected backup entries in {}", parent.display()));
    }
    Ok(())
}

pub fn create(stand: &Path, backup_dir: &Path, targets: &[String]) -> Result<Backup, String> {
    let stand_path = std::path::absolute(stand).map_err(io_error(stand))?;
    let backup_path = std::path::absolute(backup_dir).map_err(io_error(backup_dir))?;
    let parent = backup_path.parent().ok_or("backup path has no parent")?;
    let _source_guard = pin_directories(&stand_path)?;
    let _destination_guard = pin_directories(parent)?;
    let physical_stand = fs::canonicalize(&stand_path).map_err(io_error(stand))?;
    let physical_parent = fs::canonicalize(parent).map_err(io_error(parent))?;
    if physical_parent.starts_with(&physical_stand) {
        return Err("backup must be outside the stand".into());
    }
    fs::create_dir(&backup_path).map_err(io_error(&backup_path))?;
    let files = backup_path.join("files");
    let _output_root = directory(&backup_path)?;
    fs::create_dir(&files).map_err(io_error(&files))?;
    let _output_files = directory(&files)?;
    let vendor = files.join("BepInEx");
    fs::create_dir(&vendor).map_err(io_error(&vendor))?;
    let _output_vendor = directory(&vendor)?;
    let backup = Tree::scan(stand, Some(&files))?.snapshot(targets)?;
    write_manifest(&backup_path, &backup)?;
    let expected = verify(&backup_path)?;
    if expected != backup {
        return Err("backup changed during capture".into());
    }
    verify_restored(stand, &backup)?;
    Ok(backup)
}

fn write_manifest(backup_dir: &Path, backup: &Backup) -> Result<(), String> {
    let manifest = backup_dir.join("manifest.json");
    let mut out = OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(&manifest)
        .map_err(io_error(&manifest))?;
    serde_json::to_writer_pretty(&mut out, backup)
        .map_err(|e| format!("writing backup manifest: {e}"))?;
    out.write_all(b"\n").map_err(io_error(&manifest))?;
    out.sync_all().map_err(io_error(&manifest))
}

fn load(backup_dir: &Path, digest: Option<&str>) -> Result<Backup, String> {
    let _guards = pin_directories(backup_dir)?;
    exact_children(backup_dir, &["files", "manifest.json"])?;
    let files = backup_dir.join("files");
    let _files = directory(&files)?;
    exact_children(&files, &["BepInEx"])?;
    let vendor = files.join("BepInEx");
    let _vendor = directory(&vendor)?;
    exact_children(&vendor, &["plugins"])?;
    let stored = read_manifest(backup_dir, digest)?;
    let paths = stored.targets.iter().map(|r| r.path.clone()).collect::<Vec<_>>();
    if Tree::scan(&files, None)?.snapshot(&paths)? != stored {
        return Err("backup tree or target states differ from manifest".into());
    }
    Ok(stored)
}

fn read_manifest(backup_dir: &Path, digest: Option<&str>) -> Result<Backup, String> {
    let manifest = backup_dir.join("manifest.json");
    let mut bytes = Vec::new();
    read_file(&manifest)?
        .read_to_end(&mut bytes)
        .map_err(io_error(&manifest))?;
    if let Some(expected) = digest {
        let actual = format!("{:x}", Sha256::digest(&bytes));
        if actual != expected {
            return Err("backup manifest SHA-256 mismatch".into());
        }
    }
    serde_json::from_slice(&bytes).map_err(|e| format!("parsing backup manifest: {e}"))
}

pub fn verify(backup_dir: &Path) -> Result<Backup, String> {
    load(backup_dir, None)
}

pub fn verify_pinned(backup_dir: &Path, digest: &str) -> Result<Backup, String> {
    load(backup_dir, Some(digest))
}

pub fn verify_restored(stand: &Path, snapshot: &Backup) -> Result<(), String> {
    let tree = Tree::scan(stand, None)?;
    if tree.dirs != snapshot.dirs || tree.files != snapshot.files {
        return Err("live plugin tree differs from the original backup".into());
    }
    Ok(())
}

pub(crate) fn current(stand: &Path) -> Result<Backup, String> {
    Tree::scan(stand, None)?.snapshot(&[])
}

pub fn verify_base(
    stand: &Path,
    snapshot: &Backup,
    allow_files: &[String],
    allow_dirs: &[String],
) -> Result<(), String> {
    let mut tree = Tree::scan(stand, None)?;
    let overlay_files: BTreeSet<_> = allow_files.iter().map(|p| p.to_ascii_lowercase()).collect();
    let overlay_dirs: BTreeSet<_> = allow_dirs.iter().map(|p| p.to_ascii_lowercase()).collect();
    if snapshot.files.iter().map(|f| &f.path).chain(&snapshot.dirs).any(|p| {
        let key = p.to_ascii_lowercase();
        overlay_files.contains(&key) || overlay_dirs.contains(&key)
    })
    {
        return Err("overlay conflicts with an original plugin path".into());
    }
    tree.files.retain(|f| !overlay_files.contains(&f.path.to_ascii_lowercase()));
    tree.dirs.retain(|p| !overlay_dirs.contains(&p.to_ascii_lowercase()));
    if tree.dirs != snapshot.dirs || tree.files != snapshot.files {
        return Err("live plugin base changed since backup".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn existing_files_empty_dirs_and_absent_targets_are_verified() {
        use std::time::{SystemTime, UNIX_EPOCH};
        let name = format!(
            "svs-backup76-{}-{}",
            std::process::id(),
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        );
        let temp = std::env::temp_dir().join(name);
        fs::create_dir(&temp).unwrap();
        let stand = temp.join("stand");
        let root = stand.join(ROOT);
        fs::create_dir_all(root.join("Old/empty")).unwrap();
        fs::write(root.join("Old/old.dll"), b"base").unwrap();
        let backup = temp.join("copy");
        let targets = vec![format!("{ROOT}/Old/old.dll"), format!("{ROOT}/New/new.dll")];
        let original = create(&stand, &backup, &targets).unwrap();
        let hash = crate::package::sha256_file(&backup.join("manifest.json")).unwrap();
        assert_eq!(verify_pinned(&backup, &hash).unwrap(), original);
        assert_eq!(original.targets[0].previous, "absent");
        assert_eq!(original.targets[1].previous, "file");
        assert!(original.dirs.contains(&format!("{ROOT}/Old/empty")));
        assert!(verify_pinned(&backup, &"f".repeat(64)).is_err());
        fs::write(backup.join("files").join(ROOT).join("Old/old.dll"), b"swap").unwrap();
        assert!(verify_pinned(&backup, &hash).is_err());
        verify_restored(&stand, &original).unwrap();
        fs::create_dir(root.join("New")).unwrap();
        fs::write(root.join("New/new.dll"), b"new").unwrap();
        let allowed_files = vec![format!("{ROOT}/NEW/new.dll")];
        let allowed_dirs = vec![format!("{ROOT}/New")];
        verify_base(&stand, &original, &allowed_files, &allowed_dirs).unwrap();
        fs::write(root.join("New/other"), b"user").unwrap();
        assert!(verify_base(&stand, &original, &allowed_files, &allowed_dirs).is_err());
        assert_eq!(
            fs::canonicalize(&temp).unwrap().parent().unwrap(),
            fs::canonicalize(std::env::temp_dir()).unwrap()
        );
        fs::remove_dir_all(&temp).unwrap();
    }
}
