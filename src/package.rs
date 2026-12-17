use crate::version::version_matches;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fs::File;
use std::io::{self, BufReader, Read, Seek, SeekFrom};
use std::path::Path;
use zip::{CompressionMethod, ZipArchive};

const FORMAT: u32 = 1;
const MAX_MANIFEST_BYTES: u64 = 1024 * 1024;
const MAX_MEMBERS: usize = 8192;
const PLUGINS: &str = "BepInEx/plugins/";

#[derive(Debug, Clone, PartialEq, Eq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Manifest {
    pub format: u32,
    pub id: String,
    pub version: String,
    pub game_build: String,
    pub sdk_api: u32,
    pub dependencies: Vec<Requirement>,
    pub conflicts: Vec<Requirement>,
    pub files: Vec<FileEntry>,
}

#[derive(Debug, Clone, PartialEq, Eq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Requirement {
    pub id: String,
    pub version: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct FileEntry {
    pub path: String,
    pub size: u64,
    pub sha256: String,
    pub kind: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct Package {
    pub manifest: Manifest,
    pub archive_sha256: String,
}

pub(crate) fn plain_file(path: &Path) -> Result<File, String> {
    let mut options = File::options();
    options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        // Keep the hashed archive and parsed directory on the same immutable handle.
        options.share_mode(1);
    }
    let file = options
        .open(path)
        .map_err(|e| format!("{}: {e}", path.display()))?;
    if !file.metadata().map_err(|e| e.to_string())?.is_file() {
        return Err(format!("expected a regular file: {}", path.display()));
    }
    Ok(file)
}

pub(crate) fn hash_reader(reader: &mut impl Read) -> Result<(u64, String), String> {
    let mut hasher = Sha256::new();
    let mut buffer = [0_u8; 65536];
    let mut size = 0_u64;
    loop {
        let n = reader.read(&mut buffer).map_err(|e| e.to_string())?;
        if n == 0 {
            break;
        }
        hasher.update(&buffer[..n]);
        size += n as u64;
    }
    Ok((size, format!("{:x}", hasher.finalize())))
}

pub fn sha256_file(path: &Path) -> Result<String, String> {
    hash_reader(&mut plain_file(path)?).map(|(_, sha256)| sha256)
}

pub(crate) fn code_paths(m:&Manifest) -> Vec<&str> {
    m.files.iter().filter(|f|is_code(f)).map(|f|f.path.as_str()).collect()
}
pub(crate) fn is_code(f:&FileEntry)->bool{
    f.kind=="plugin" || matches!(
        f.path.rsplit('.').next().unwrap_or("").to_ascii_lowercase().as_str(),
        "dll"|"exe"|"com"|"scr"|"msi"|"sys"|"ocx"|"pyd"|"asi"|"jar"|"bat"|"cmd"|"ps1"|"psm1"|"vbs"|"vbe"|"js"|"jse"|"wsf"|"hta"|"lnk"|"py"|"pyc"|"lua"|"cs"|"csx"|"wasm"|"sh"
    )
}

pub fn validate_path(path: &str) -> Result<(), String> {
    let relative = path
        .strip_prefix(PLUGINS)
        .ok_or_else(|| format!("destination outside {PLUGINS}: {path}"))?;
    if !relative.contains('/') {
        return Err(format!("expected a package folder and a file: {path}"));
    }
    for part in relative.split('/') {
        if part.is_empty()
            || part.len() > 255
            || part.ends_with(['.', ' '])
            || part.starts_with(' ')
            || !part
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || b"._- ".contains(&c))
        {
            return Err(format!("invalid Windows path component in {path}"));
        }
        let stem = part
            .split('.')
            .next()
            .unwrap_or("")
            .trim_end_matches(' ')
            .to_ascii_uppercase();
        let numbered_device = stem
            .strip_prefix("COM")
            .or_else(|| stem.strip_prefix("LPT"))
            .is_some_and(|n| n.len() == 1 && matches!(n.as_bytes()[0], b'1'..=b'9'));
        if matches!(stem.as_str(), "CON" | "NUL" | "PRN" | "AUX") || numbered_device {
            return Err(format!("reserved Windows name in {path}"));
        }
    }
    Ok(())
}

pub(crate) fn validate_id(id: &str) -> Result<(), String> {
    let segment = |s: &str| {
        !s.is_empty()
            && s.bytes()
                .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, b'_' | b'-'))
    };
    if !id.contains('.') || !id.split('.').all(segment) {
        return Err(format!("invalid package id: {id}"));
    }
    Ok(())
}

pub(crate) fn validate_manifest(manifest: &Manifest) -> Result<(), String> {
    if manifest.format != FORMAT
        || manifest.sdk_api == 0
        || manifest.game_build.is_empty()
        || !manifest.game_build.bytes().all(|c| c.is_ascii_digit())
    {
        return Err("invalid format, Steam build or SDK API".into());
    }
    validate_id(&manifest.id)?;
    version_matches(&manifest.version, &manifest.version)?;
    for requirements in [&manifest.dependencies, &manifest.conflicts] {
        let mut ids = BTreeSet::new();
        for req in requirements {
            validate_id(&req.id)?;
            if req.id == manifest.id || !ids.insert(&req.id) {
                return Err(format!(
                    "duplicate or self reference to {} in {}",
                    req.id, manifest.id
                ));
            }
            version_matches(&manifest.version, &req.version)?;
        }
    }
    if manifest.files.is_empty() {
        return Err("empty file list".into());
    }
    let mut names = BTreeSet::new();
    let mut directories = BTreeSet::new();
    for file in &manifest.files {
        validate_path(&file.path)?;
        if file.sha256.len() != 64
            || !file
                .sha256
                .bytes()
                .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
        {
            return Err(format!("invalid SHA-256: {}", file.path));
        }
        if !matches!(file.kind.as_str(), "plugin" | "metadata" | "resource") {
            return Err(format!("unsupported content kind: {}", file.kind));
        }
        let key = file.path.to_ascii_lowercase();
        if directories.contains(&key) || !names.insert(key.clone()) {
            return Err(format!(
                "duplicate or conflicting Windows destination: {}",
                file.path
            ));
        }
        for (index, _) in key.match_indices('/') {
            let parent = &key[..index];
            if names.contains(parent) {
                return Err(format!("a parent is already a file: {}", file.path));
            }
            directories.insert(parent.to_owned());
        }
    }
    Ok(())
}

// zip's name lookup coalesces duplicate directory entries. Check the original ZIP32
// counts, coverage and local names before trusting that view of the archive.
fn check_directory(file: &mut (impl Read + Seek)) -> io::Result<(usize,Vec<u8>)> {
    let bad = |message| io::Error::new(io::ErrorKind::InvalidData, message);
    let u16_at = |buf: &[u8], p: usize| u16::from_le_bytes([buf[p], buf[p + 1]]) as usize;
    let u32_at =
        |buf: &[u8], p: usize| u32::from_le_bytes(buf[p..p + 4].try_into().unwrap()) as u64;
    let length = file.seek(SeekFrom::End(0))?;
    let window = length.min(65535 + 22);
    file.seek(SeekFrom::Start(length - window))?;
    let mut tail = vec![0; window as usize];
    file.read_exact(&mut tail)?;
    let end = tail
        .windows(22)
        .enumerate()
        .rev()
        .find(|(i, h)| h.starts_with(b"PK\x05\x06") && i + 22 + u16_at(h, 20) == tail.len())
        .ok_or_else(|| bad("missing ZIP32 end record"))?;
    let (end_offset, record) = end;
    let count = u16_at(record, 10);
    let central = u32_at(record, 16);
    let central_end = length - window + end_offset as u64;
    if count == 0
        || count > MAX_MEMBERS
        || u16_at(record, 4) != 0
        || u16_at(record, 6) != 0
        || u16_at(record, 8) != count
        || central + u32_at(record, 12) != central_end
    {
        return Err(bad("invalid or unsupported ZIP32 directory"));
    }
    let mut next = central;
    let mut names = BTreeSet::new();
    let mut local_records = Vec::with_capacity(count);
    for _ in 0..count {
        file.seek(SeekFrom::Start(next))?;
        let mut header = [0; 46];
        file.read_exact(&mut header)?;
        if !header.starts_with(b"PK\x01\x02") {
            return Err(bad("invalid central ZIP header"));
        }
        // The DOS attribute bits also appear on archives produced by Windows NTFS.
        if u32_at(&header, 38) & 0x400 != 0 {
            return Err(bad("Windows reparse points are not package files"));
        }
        let name_len = u16_at(&header, 28);
        let mut name = vec![0; name_len];
        file.read_exact(&mut name)?;
        if !names.insert(name.clone()) {
            return Err(bad("duplicate ZIP member"));
        }
        next += (46 + name_len + u16_at(&header, 30) + u16_at(&header, 32)) as u64;
        if next > central_end {
            return Err(bad("ZIP directory length mismatch"));
        }
        let local_offset = u32_at(&header, 42);
        file.seek(SeekFrom::Start(local_offset))?;
        let mut local = [0; 30];
        file.read_exact(&mut local)?;
        let data_end =
            local_offset + 30 + (name_len + u16_at(&local, 28)) as u64 + u32_at(&header, 20);
        if data_end > central
            || !local.starts_with(b"PK\x03\x04")
            || u16_at(&local, 26) != name_len
            || u16_at(&local, 6) != u16_at(&header, 8)
            || u16_at(&local, 8) != u16_at(&header, 10)
        {
            return Err(bad("local and central ZIP headers differ"));
        }
        // With no data descriptor the CRC and both sizes live in both headers.
        if u16_at(&local, 6) & 8 == 0 && local[14..26] != header[16..28] {
            return Err(bad("local and central ZIP sizes or CRC differ"));
        }
        let mut local_name = vec![0; name_len];
        file.read_exact(&mut local_name)?;
        if local_name != name {
            return Err(bad("local and central ZIP names differ"));
        }
        let descriptor = if u16_at(&local, 6) & 8 != 0 {
            Some(<[u8; 12]>::try_from(&header[16..28]).unwrap())
        } else {
            None
        };
        local_records.push((local_offset, data_end, descriptor));
    }
    if next != central_end {
        return Err(bad("unlisted ZIP directory entries"));
    }
    // Cover the complete local area. A sequential extractor must see the same files
    // as a central-directory reader. An optional ZIP32 data descriptor is the only
    // valid extra record between the end of one payload and the following header.
    local_records.sort_by_key(|r| r.0);
    if local_records[0].0 != 0 {
        return Err(bad("unlisted data before the first ZIP file"));
    }
    for (i, &(_, end, descriptor)) in local_records.iter().enumerate() {
        let following = local_records.get(i + 1).map_or(central, |r| r.0);
        match (following.checked_sub(end), descriptor) {
            (Some(0), None) => {}
            (Some(n @ (12 | 16)), Some(expected)) => {
                file.seek(SeekFrom::Start(end))?;
                let mut bytes = [0; 16];
                let data = &mut bytes[..n as usize];
                file.read_exact(data)?;
                if data[data.len() - 12..] != expected
                    || (n == 16 && !data.starts_with(b"PK\x07\x08"))
                {
                    return Err(bad("ZIP data descriptor differs from the directory"));
                }
            }
            _ => return Err(bad("unlisted or overlapping local ZIP records")),
        }
    }
    Ok((count,tail[end_offset+22..].to_vec()))
}

pub fn read_package(path: &Path) -> Result<Package, String> {
    read_layout(&mut plain_file(path)?).map(|(package, _, _)| package)
}

/// Keep the verified file handle for a subsequent streaming import. Offsets point
/// to the raw stored bytes and are keyed by destination, independently of ZIP order.
pub(crate) fn read_layout(file: &mut (impl Read + Seek)) -> Result<(Package, BTreeMap<String, u64>, serde_json::Value), String> {
    let (_, archive_sha256) = hash_reader(file)?;
    let (count,tag) = check_directory(file).map_err(|e| e.to_string())?;
    let signature = crate::signature::verify(file,&tag)?;
    file.seek(SeekFrom::Start(0)).map_err(|e| e.to_string())?;
    let mut zip = ZipArchive::new(BufReader::new(file)).map_err(|e| format!("ZIP: {e}"))?;
    if zip.len() != count {
        return Err("duplicate ZIP members".into());
    }
    let mut manifest = None;
    let mut payload = BTreeMap::new();
    let mut offsets = BTreeMap::new();
    for i in 0..zip.len() {
        let mut member = zip
            .by_index(i)
            .map_err(|e| format!("ZIP member {i}: {e}"))?;
        let name = std::str::from_utf8(member.name_raw())
            .map_err(|_| "invalid ZIP member name")?
            .to_owned();
        let file_type = member.unix_mode().unwrap_or(0) & 0o170000;
        if !matches!(file_type, 0 | 0o100000)
            || member.is_dir()
            || member.encrypted()
            || member.compression() != CompressionMethod::Stored
            || member.compressed_size() != member.size()
        {
            return Err(format!("expected a regular stored ZIP file: {name}"));
        }
        if name == "manifest.json" {
            if manifest.is_some() || member.size() > MAX_MANIFEST_BYTES {
                return Err("duplicate or oversized manifest.json".into());
            }
            let mut json = Vec::new();
            member.read_to_end(&mut json).map_err(|e| e.to_string())?;
            if json.len() as u64 != member.size() {
                return Err("truncated manifest.json".into());
            }
            let model: Manifest =
                serde_json::from_slice(&json).map_err(|e| format!("manifest.json: {e}"))?;
            validate_manifest(&model)?;
            manifest = Some(model);
        } else {
            let dest = name
                .strip_prefix("payload/")
                .ok_or_else(|| format!("undeclared ZIP member: {name}"))?;
            validate_path(dest)?;
            offsets.insert(dest.to_owned(), member.data_start());
            let observed = hash_reader(&mut member).map_err(|e| format!("{name}: {e}"))?;
            if observed.0 != member.size() {
                return Err(format!("truncated ZIP member: {name}"));
            }
            if payload.insert(dest.to_owned(), observed).is_some() {
                return Err(format!("duplicate ZIP member: {name}"));
            }
        }
    }
    let manifest = manifest.ok_or("missing manifest.json")?;
    for entry in &manifest.files {
        let (size, sha256) = payload
            .remove(&entry.path)
            .ok_or_else(|| format!("missing payload: {}", entry.path))?;
        if size != entry.size || sha256 != entry.sha256 {
            return Err(format!("payload size or SHA-256 mismatch: {}", entry.path));
        }
    }
    if let Some(extra) = payload.keys().next() {
        return Err(format!("unlisted payload: {extra}"));
    }
    Ok((
        Package {
            manifest,
            archive_sha256,
        },
        offsets,
        signature,
    ))
}

/// Stage exactly the payload selected by read_package. Hash and read from the same
/// archive handle so replacing a candidate between planning and apply is detected.
pub(crate) fn stage_package(
    archive: &Path,
    expected: &Package,
    staged_root: &Path,
) -> Result<(), String> {
    if !crate::plan::metadata(staged_root)?.is_dir() {
        return Err(format!("invalid staging root: {}", staged_root.display()));
    }
    let mut file = plain_file(archive)?;
    if hash_reader(&mut file)?.1 != expected.archive_sha256 {
        return Err(format!(
            "archive changed since verification: {}",
            archive.display()
        ));
    }
    file.seek(SeekFrom::Start(0)).map_err(|e| e.to_string())?;
    let mut zip = ZipArchive::new(BufReader::new(file)).map_err(|e| e.to_string())?;
    for entry in &expected.manifest.files {
        validate_path(&entry.path)?;
        let mut dir = staged_root.to_owned();
        let (parent, name) = entry
            .path
            .rsplit_once('/')
            .ok_or("missing package directory")?;
        for component in parent.split('/') {
            dir.push(component);
            match std::fs::create_dir(&dir) {
                Ok(()) => (),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => (),
                Err(e) => return Err(format!("{}: {e}", dir.display())),
            }
            if !crate::plan::metadata(&dir)?.is_dir() {
                return Err(format!("invalid staging directory: {}", dir.display()));
            }
        }
        let path = dir.join(name);
        let mut input = zip
            .by_name(&format!("payload/{}", entry.path))
            .map_err(|e| e.to_string())?;
        let mut output = File::create_new(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let copied =
            io::copy(&mut input, &mut output).map_err(|e| format!("{}: {e}", path.display()))?;
        output
            .sync_all()
            .map_err(|e| format!("{}: {e}", path.display()))?;
        drop(output);
        if copied != entry.size || sha256_file(&path)? != entry.sha256 {
            return Err(format!(
                "staged payload does not match manifest: {}",
                entry.path
            ));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn manifest_with_files(paths: &[&str]) -> Manifest {
        Manifest {
            format: 1,
            id: "local.svs.test".into(),
            version: "1.0.0".into(),
            game_build: "11797782".into(),
            sdk_api: 1,
            dependencies: vec![],
            conflicts: vec![],
            files: paths
                .iter()
                .map(|p| FileEntry {
                    path: format!("{PLUGINS}Example/{p}"),
                    size: 0,
                    sha256: "0".repeat(64),
                    kind: "resource".into(),
                })
                .collect(),
        }
    }

    #[test]
    fn files_cannot_alias_files_or_parent_directories() {
        assert!(validate_manifest(&manifest_with_files(&["a/b", "A/c"])).is_ok());
        for paths in [["a/b", "A/B"], ["a", "A/b"], ["a/b", "A"]] {
            assert!(validate_manifest(&manifest_with_files(&paths)).is_err());
        }
    }

    #[test]
    fn windows_destinations() {
        assert!(validate_path("BepInEx/plugins/Forest/Resources/dialogue.json").is_ok());
        for sub in [
            "../bad.dll",
            "Forest/../bad.dll",
            "Forest\\bad.dll",
            "Forest/log:stream",
            "Forest/NUL.txt",
            "Forest/COM2",
            "Forest/prn .dll",
            "Forest/part.",
            "Forest//x",
            "Forest/asset~1",
            "Forest/../",
            "CON/x",
            "Forest/1<.dll",
        ] {
            assert!(validate_path(&format!("{PLUGINS}{sub}")).is_err(), "{sub}");
        }
    }
}
