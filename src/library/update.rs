//! Author a new v1 release from a single replacement file. The ZIP stream is
//! hashed in full, but only its envelope and the new object need storage.
use super::*;
use std::cell::Cell;
use zip::{CompressionMethod, ZipWriter, write::SimpleFileOptions};

pub(super) struct Delta {
    pub frame: Vec<u8>,
    pub object: String,
}

struct Sink<'a> {
    payload: &'a Cell<bool>,
    position: &'a Cell<u64>,
    digest: Sha256,
    frame: Vec<u8>,
}

impl Write for Sink<'_> {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        let end = self.position.get() + data.len() as u64;
        if end >= u32::MAX as u64 {
            return Err(io::Error::other("Single-file update exceeds ZIP32 capacity"));
        }
        self.position.set(end);
        self.digest.update(data);
        if !self.payload.get() {
            self.frame.extend_from_slice(data);
        }
        Ok(data.len())
    }
    fn flush(&mut self) -> io::Result<()> { Ok(()) }
}

pub(super) fn prepare(
    store: &Store, index: &mut Index, members: &mut Profile, args: &[OsString],
) -> Result<Source> {
    let [base, version, path, input] = args else {
        return Err("Expected ACTIVE_SHA256 NEW_VERSION PACKAGE_PATH REPLACEMENT_FILE".into());
    };
    let base = base.to_str().ok_or("Invalid base hash")?;
    let version = version.to_str().ok_or("Invalid version")?;
    let path = path.to_str().ok_or("Invalid package path")?;
    let record = index.packages.get(base).ok_or("Unknown base release")?;
    let id = record.manifest.id.clone();
    if members.get(&id).map(String::as_str) != Some(base) {
        return Err("Select the active release in this profile".into());
    }
    if crate::version::release(version)? <= crate::version::release(&record.manifest.version)? {
        return Err("Choose a newer version".into());
    }
    if index.packages.values().any(|r| r.manifest.id == id && r.manifest.version == version) {
        return Err(format!("Release {id} {version} already exists. Choose another version."));
    }
    let mut m = store.verified(base, record)?.manifest;
    let entry = m.files.iter_mut().find(|f| f.path == path).ok_or("Unknown package path")?;
    let mut file = package::plain_file(Path::new(input))?;
    let (size, object) = package::hash_reader(&mut file)?;
    if object == entry.sha256 {
        return Err("The replacement is identical to the original file".into());
    }
    file.rewind().map_err(message)?;
    entry.sha256 = object.clone();
    entry.size = size;
    m.version = version.into();
    package::validate_manifest(&m)?;

    let position = Cell::new(0);
    let payload = Cell::new(false);
    let mut zip = ZipWriter::new_stream(Sink {
        payload: &payload, position: &position, digest: Sha256::new(), frame: Vec::new(),
    });
    let options = SimpleFileOptions::default().compression_method(CompressionMethod::Stored);
    zip.start_file("manifest.json", options).map_err(message)?;
    zip.write_all(&serde_json::to_vec(&m).map_err(message)?).map_err(message)?;
    let mut offsets = Vec::new();
    for f in &m.files {
        zip.start_file(format!("payload/{}", f.path), options).map_err(message)?;
        offsets.push(position.get());
        payload.set(true);
        let copied = if f.path == path {
            io::copy(&mut file, &mut zip)
        } else {
            let existing = store.entry(&format!("objects/{}", f.sha256))?;
            io::copy(&mut package::plain_file(&existing)?, &mut zip)
        }.map_err(message)?;
        payload.set(false);
        if copied != f.size || position.get() != offsets.last().unwrap() + f.size {
            return Err(format!("File changed while reading {}", f.path));
        }
    }
    let sink = zip.finish().map_err(message)?.into_inner();
    let sha = format!("{:x}", sink.digest.finalize());
    let record = Record {manifest:m, offsets, archive_bytes:position.get()};
    if record.envelope_bytes() != sink.frame.len() as u64 {
        return Err("Unexpected ZIP envelope size".into());
    }
    index.packages.insert(sha.clone(), record);
    members.insert(id,sha.clone());
    Ok(Source {sha, file:Box::new(file), patch:None, signature:serde_json::Value::Null, delta:Some(Delta {frame:sink.frame, object})})
}
