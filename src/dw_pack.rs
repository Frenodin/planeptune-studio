//! PC Re;Birth DW_PACK. All names are virtual. No archive paths are used for writes.
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::ffi::OsString;
use std::fs::File;
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::path::Path;

mod arc;

pub const USAGE: &str = "svs-mod-manager dw-pack list|index|index-arc|verify ARCHIVE.pac\nsvs-mod-manager dw-pack entry|read ARCHIVE.pac INDEX\nsvs-mod-manager dw-pack read-many|cl3-index ARCHIVE.pac TABLE_SHA256 INDEX,INDEX,...\nsvs-mod-manager dw-pack stream ARCHIVE.pac TABLE_SHA256 INDEX\nsvs-mod-manager dw-pack cpk INDEX.cpk";
const HEADER: usize = 20;
const ROW: usize = 288;
const CHUNK: u32 = 131072;

#[derive(Clone, Debug, Serialize)]
#[serde(rename_all = "camelCase")]
struct Entry {
    index: usize,
    name: String,
    offset: u64,
    stored: u32,
    declared: u32,
    flag: u32,
    #[serde(skip_serializing_if = "Option::is_none")]
    stored_sha256: Option<String>,
}
#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
struct Directory {
    part: u32,
    bytes: u64,
    table_bytes: u64,
    header_and_table_sha256: String,
    character_entries: usize,
    empty_entries: usize,
    verified: usize,
    entries: Vec<Entry>,
}

fn word(bytes: &[u8], start: usize) -> u32 {
    u32::from_le_bytes(bytes[start..start + 4].try_into().unwrap())
}
// Re;Birth2 uses Windows-31J even in the western PC release.
#[cfg(windows)]
fn decode_name(bytes: &[u8]) -> Result<String, String> {
    if bytes.is_ascii() {
        return Ok(String::from_utf8_lossy(bytes).into_owned());
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn MultiByteToWideChar(
            cp: u32,
            flags: u32,
            input: *const u8,
            len: i32,
            output: *mut u16,
            capacity: i32,
        ) -> i32;
    }
    let mut wide = [0u16; 260];
    // SAFETY: field is bounded by the 260-byte directory name. Both buffers
    // are valid for their respective lengths. MB_ERR_INVALID_CHARS rejects partial pairs.
    let len = unsafe {
        MultiByteToWideChar(
            932,
            8,
            bytes.as_ptr(),
            bytes.len() as i32,
            wide.as_mut_ptr(),
            260,
        )
    };
    if len == 0 {
        return Err("invalid CP932 filename".into());
    }
    String::from_utf16(&wide[..len as usize]).map_err(|_| "invalid filename".into())
}
#[cfg(not(windows))]
fn decode_name(bytes: &[u8]) -> Result<String, String> {
    String::from_utf8(bytes.to_vec()).map_err(|_| "CP932 names require the Windows build".into())
}

fn virtual_path(field: &[u8]) -> Result<String, String> {
    let n = field
        .iter()
        .position(|v| *v == 0)
        .ok_or("unterminated name")?;
    let raw = decode_name(&field[..n])?;
    let path = raw.replace('\\', "/");
    if path
        .chars()
        .any(|c| c.is_control() || ":*?\"<>|".contains(c))
        || path
            .split('/')
            .any(|p| p.is_empty() || p.ends_with(['.', ' ']) || p.trim_start().is_empty())
    {
        return Err("invalid virtual path".into());
    }
    Ok(path)
}

fn directory(file: &mut impl Read, bytes: u64) -> Result<Directory, String> {
    let mut header = [0u8; HEADER];
    file.read_exact(&mut header)
        .map_err(|e| format!("DW_PACK header: {e}"))?;
    if &header[..8] != b"DW_PACK\0" || word(&header, 8) != 0 {
        return Err("unsupported DW_PACK header".into());
    }
    let count = word(&header, 12) as usize;
    let part = word(&header, 16);
    if !(1..=65536).contains(&count) || part > 65535 {
        return Err("invalid DW_PACK count or part".into());
    }
    let data_start = (HEADER + ROW * count) as u64;
    if data_start > bytes {
        return Err("truncated DW_PACK directory".into());
    }
    let mut table = vec![0; count * ROW];
    file.read_exact(&mut table)
        .map_err(|e| format!("DW_PACK directory: {e}"))?;
    let digest = Sha256::new()
        .chain_update(header)
        .chain_update(&table)
        .finalize();
    let mut entries = Vec::with_capacity(count);
    let mut names = HashSet::with_capacity(count);
    let mut cursor = data_start;
    let mut character_entries = 0;
    let mut empty_entries = 0;
    for (index, row) in table.chunks_exact(ROW).enumerate() {
        let id = word(row, 4);
        if id & 65535 != index as u32 || id >> 16 != part {
            return Err(format!("invalid part/index at #{index}"));
        }
        let name = virtual_path(&row[8..268]).map_err(|e| format!("#{index}: {e}"))?;
        let key = name.to_lowercase();
        if key.starts_with("model/chara/") && key.ends_with(".ism2") {
            character_entries += 1;
        }
        if !names.insert(key) {
            return Err(format!("duplicate path at #{index}: {name}"));
        }
        let stored = word(row, 272);
        let declared = word(row, 276);
        let flag = word(row, 280);
        if flag != 1 {
            return Err(format!("unsupported DW_PACK flag {flag} at #{index}"));
        }
        let offset = data_start + u64::from(word(row, 284));
        if offset != cursor || stored < 16 || offset + u64::from(stored) > bytes {
            return Err(format!("invalid range at #{index}: {name}"));
        }
        cursor += u64::from(stored);
        if declared == 0 {
            empty_entries += 1;
        }
        entries.push(Entry {
            index,
            name,
            offset,
            stored,
            declared,
            flag,
            stored_sha256: None,
        });
    }
    if cursor != bytes {
        return Err("archive length mismatch".into());
    }
    Ok(Directory {
        part,
        bytes,
        table_bytes: data_start,
        header_and_table_sha256: format!("{digest:x}"),
        character_entries,
        empty_entries,
        verified: 0,
        entries,
    })
}

// Read exactly one bounded payload. A zero-byte resource still has its 16-byte header.
fn verify_entry(input: &mut impl Read, entry: &Entry, buf: &mut [u8]) -> io::Result<String> {
    let mut reader = input.take(u64::from(entry.stored));
    let (_, mut hash) = chunk_table(&mut reader, entry)?;
    while reader.limit() > 0 {
        let size = reader.read(buf)?;
        if size == 0 {
            return Err(io::Error::from(io::ErrorKind::UnexpectedEof));
        }
        hash.update(&buf[..size]);
    }
    Ok(format!("{:x}", hash.finalize()))
}

fn chunk_table<R: Read>(
    reader: &mut std::io::Take<R>,
    entry: &Entry,
) -> io::Result<(Vec<u8>, Sha256)> {
    let mut head = [0; 16];
    reader.read_exact(&mut head)?;
    let blocks = word(&head, 4);
    let start = word(&head, 12);
    if word(&head, 0) != 0x1234
        || word(&head, 8) != CHUNK
        || blocks != entry.declared.div_ceil(CHUNK)
        || start != 16 + 12 * blocks
        || start > entry.stored
    {
        return Err(io::Error::other("invalid DW_PACK block header"));
    }
    let mut hash = Sha256::new().chain_update(head);
    let mut sizes = vec![0; blocks as usize * 12];
    reader.read_exact(&mut sizes)?;
    hash.update(&sizes);
    let mut cursor = 0u64;
    let mut remaining = entry.declared;
    for block in sizes.chunks_exact(12) {
        if word(block, 0) != remaining.min(CHUNK)
            || word(block, 4) == 0
            || u64::from(word(block, 8)) != cursor
        {
            return Err(io::Error::other("invalid DW_PACK chunk table"));
        }
        remaining -= word(block, 0);
        cursor += u64::from(word(block, 4));
    }
    if cursor != reader.limit() {
        return Err(io::Error::other("DW_PACK chunk length mismatch"));
    }
    Ok((sizes, hash))
}

// MSB-first prefix tree, local to each 128 KiB block. Format cross-check:
// https://github.com/LittleBigBug/QuickBMS/blob/master/src/included/neptunia.c
fn decode_block(data: &[u8], output: &mut [u8]) -> io::Result<()> {
    let mut cursor = 0usize;
    let mut bit = || -> io::Result<usize> {
        let b = *data
            .get(cursor / 8)
            .ok_or_else(|| io::Error::other("short Huffman stream"))?;
        let v = (b >> (7 - (cursor % 8))) & 1;
        cursor += 1;
        Ok(v as usize)
    };
    // Each literal is one byte, so a full binary tree has at most 511 nodes.
    // Parse in pre-order without recursion, including single-symbol blocks.
    let mut nodes = [[0usize; 2]; 511];
    let mut work = vec![(0, 0)];
    let mut next = 1;
    while let Some((parent, side)) = work.pop() {
        let index = if bit()? == 0 {
            let mut symbol = 0;
            for _ in 0..8 {
                symbol = (symbol << 1) | bit()?;
            }
            256 + symbol
        } else {
            if next > 255 {
                return Err(io::Error::other("Huffman tree too large"));
            }
            let current = next;
            next += 1;
            work.push((current, 1));
            work.push((current, 0));
            current
        };
        nodes[parent][side] = index;
    }
    for value in output {
        let mut i = nodes[0][0];
        while i < 256 {
            i = nodes[i][bit()?];
        }
        *value = (i - 256) as u8;
    }
    Ok(())
}

fn decoded(input: &mut impl Read, entry: &Entry) -> io::Result<Vec<u8>> {
    if entry.declared > 256 * 1024 * 1024 {
        return Err(io::Error::other("resource exceeds 256 MiB"));
    }
    let mut result = Vec::with_capacity(entry.declared as usize);
    decode_into(input, entry, &mut result)?;
    validate_payload(entry, &result)?;
    Ok(result)
}

fn validate_payload(entry: &Entry, result: &[u8]) -> io::Result<()> {
    if !result.is_empty() {
        let signature: &[u8] = match entry.name.to_ascii_lowercase().rsplit('.').next() {
            Some("ism2") => b"ISM2",
            Some("tid") => b"TID",
            Some("cl3") => b"CL3",
            // Inside a DLC, dlNN.cpk can be a plain CRI archive or exactly
            // the five byte placeholder DUMMY. Companion DW_PACK indices
            // must still pass their own signature check.
            Some("cpk") if dlc_cpk(&entry.name) && result.eq_ignore_ascii_case(b"dummy") => {
                return Ok(());
            }
            Some("cpk") if dlc_cpk(&entry.name) && result.get(16..20) == Some(b"@UTF") => b"CPK ",
            Some("cpk") => b"DW_PACK\0",
            _ => b"",
        };
        if !result.starts_with(signature) {
            return Err(io::Error::other("unexpected decoded signature"));
        }
    }
    Ok(())
}

fn dlc_cpk(name: &str) -> bool {
    let s = name.as_bytes();
    s.len() == 8
        && s[..2].eq_ignore_ascii_case(b"dl")
        && s[2..4].iter().all(u8::is_ascii_digit)
        && s[4..].eq_ignore_ascii_case(b".cpk")
}

fn decode_into(input: &mut impl Read, entry: &Entry, dest: &mut impl Write) -> io::Result<()> {
    let mut reader = input.take(u64::from(entry.stored));
    let (sizes, _) = chunk_table(&mut reader, entry)?;
    let mut remaining = entry.declared as usize;
    let workers = if sizes.len() < 24 {
        1
    } else {
        std::thread::available_parallelism()
            .map_or(1, usize::from)
            .min(4)
    };
    let mut scratch = Vec::new();
    let mut output = Vec::new();
    // At most 4 MiB of decoded video and 8 MiB of source blocks per batch.
    for batch in sizes.chunks(32 * 12) {
        let count = batch.len() / 12;
        output.resize(remaining.min(count * CHUNK as usize), 0);
        let mut offsets = vec![0usize];
        for row in batch.chunks_exact(12) {
            let size = word(row, 4) as usize;
            if size > 2 * CHUNK as usize {
                return Err(io::Error::other("oversized compressed block"));
            }
            offsets.push(offsets.last().unwrap() + size);
        }
        scratch.resize(offsets[count], 0);
        reader.read_exact(&mut scratch)?;
        let decode = |start: usize, part: &mut [u8]| -> io::Result<()> {
            for (index, chunk) in part.chunks_mut(CHUNK as usize).enumerate() {
                let n = start + index;
                decode_block(&scratch[offsets[n]..offsets[n + 1]], chunk)?;
            }
            Ok(())
        };
        if workers == 1 || count == 1 {
            decode(0, &mut output)?;
        } else {
            let width = count.div_ceil(workers);
            std::thread::scope(|scope| -> io::Result<()> {
                let mut jobs = Vec::new();
                for (index, part) in output.chunks_mut(width * CHUNK as usize).enumerate() {
                    jobs.push(scope.spawn(move || decode(index * width, part)));
                }
                for job in jobs {
                    job.join()
                        .map_err(|_| io::Error::other("DW_PACK worker"))??;
                }
                Ok(())
            })?;
        }
        dest.write_all(&output)?;
        remaining -= output.len();
    }
    if remaining != 0 || reader.limit() != 0 {
        return Err(io::Error::other("decoded size mismatch"));
    }
    Ok(())
}

fn stream_movie(input: &mut impl Read, entry: &Entry, dest: &mut impl Write) -> io::Result<()> {
    // The longest PC VII ending is 479,643,425 bytes.
    if !entry.name.to_ascii_lowercase().ends_with(".usm")
        || !(16..=512 << 20).contains(&entry.declared)
    {
        return Err(io::Error::other("expected a movie up to 512 MiB"));
    }
    decode_into(input, entry, dest)
}

// Fetch the directory of a CL3 collection without expanding its textures or
// audio. Its size follows from the first block and may cross block boundaries.
fn cl3_directory_size(header: &[u8], declared: u32) -> io::Result<usize> {
    if header.len() < 144
        || !matches!(&header[..4], b"CL3L" | b"CL3B")
        || !header[64..].starts_with(b"FILE_COLLECTION\0")
    {
        return Err(io::Error::other("expected CL3 directory"));
    }
    let field = |at: usize| {
        let value = word(header, at);
        if header[3] == b'B' {
            value.swap_bytes()
        } else {
            value
        }
    };
    let count = field(96);
    let start = field(104);
    if !(1..=16384).contains(&count)
        || !(144..=4096).contains(&start)
        || start > declared
        || field(100) > declared - start
        || count * 560 > field(100)
    {
        return Err(io::Error::other("CL3 directory extent"));
    }
    Ok((start + count * 560) as usize)
}

fn cl3_prefix(input: &mut impl Read, entry: &Entry) -> io::Result<Vec<u8>> {
    let mut reader = input.take(u64::from(entry.stored));
    let (sizes, _) = chunk_table(&mut reader, entry)?;
    let mut scratch = Vec::new();
    let mut prefix = Vec::new();
    let mut length = 0;
    for row in sizes.chunks_exact(12) {
        let n = word(row, 4) as usize;
        if n > 2 * CHUNK as usize {
            return Err(io::Error::other("oversized compressed block"));
        }
        scratch.resize(n, 0);
        reader.read_exact(&mut scratch)?;
        let start = prefix.len();
        prefix.resize(start + word(row, 0) as usize, 0);
        decode_block(&scratch, &mut prefix[start..])?;
        if start == 0 {
            length = cl3_directory_size(&prefix, entry.declared)?;
        }
        if prefix.len() >= length {
            prefix.truncate(length);
            return Ok(prefix);
        }
    }
    Err(io::Error::other("truncated CL3 directory"))
}

fn cpk(file: &mut File, bytes: u64) -> Result<Vec<u8>, String> {
    let mut h = [0; 16];
    file.read_exact(&mut h).map_err(|e| e.to_string())?;
    if word(&h, 0) != 0
        || word(&h, 12) != 1
        || u64::from(word(&h, 4)) + 16 != bytes
        || word(&h, 8) < 524304
    {
        return Err("unsupported CPK header".into());
    }
    let entry = Entry {
        index: 0,
        name: "directory.cpk".into(),
        offset: 16,
        stored: word(&h, 4),
        declared: word(&h, 8),
        flag: 1,
        stored_sha256: None,
    };
    let raw = decoded(file, &entry).map_err(|e| e.to_string())?;
    if (raw.len() - 524304) % 264 != 0 {
        return Err("invalid CPK directory size".into());
    }
    let mut cursor = 0usize;
    for bucket in raw[16..524304].chunks_exact(8) {
        let n = word(bucket, 4) as usize;
        if (n == 0 && word(bucket, 0) != u32::MAX) || (n > 0 && word(bucket, 0) as usize != cursor)
        {
            return Err("invalid CPK bucket".into());
        }
        cursor += n;
    }
    if cursor != (raw.len() - 524304) / 264 {
        return Err("invalid CPK count".into());
    }
    let mut output = String::new();
    for row in raw[524304..].chunks_exact(264) {
        let id = word(row, 260);
        output.push_str(&format!(
            "{}\t{}\t{}\n",
            id >> 16,
            id & 65535,
            virtual_path(&row[..260])?
        ));
    }
    Ok(output.into_bytes())
}

fn send(data: &[u8]) -> Result<(), String> {
    use std::io::Write;
    if std::io::IsTerminal::is_terminal(&io::stdout()) {
        return Err("binary DW_PACK output requires a pipe".into());
    }
    io::stdout()
        .lock()
        .write_all(data)
        .map_err(|e| e.to_string())
}

fn check(file: &mut File, entry: &mut Entry, buf: &mut [u8]) -> Result<(), String> {
    let hash = verify_entry(file, entry, buf)
        .map_err(|e| format!("#{} {}: {e}", entry.index, entry.name))?;
    entry.stored_sha256 = Some(hash);
    Ok(())
}

// A clip library can contain thousands of very small records. Read a bounded
// selection from the same file handle as the checked directory. The caller
// already has each decoded length, including legitimate zero-length records.
fn batch(
    file: &mut (impl Read + Seek),
    dir: &Directory,
    digest: &str,
    selection: &str,
    directories: bool,
    mut emit: impl FnMut(&[u8]) -> Result<(), String>,
) -> Result<(), String> {
    if dir.header_and_table_sha256 != digest {
        return Err("DW_PACK directory changed".into());
    }
    let mut indices = Vec::new();
    for token in selection.split(',') {
        let id = token.parse::<usize>().map_err(|_| "invalid batch index")?;
        if indices.len() >= 2048 {
            return Err("DW_PACK batch exceeds limit".into());
        }
        indices.push(id);
    }
    let arc = if indices.iter().any(|&i| i >= arc::BASE) {
        Some(arc::Contents::open(file, dir)?)
    } else {
        None
    };
    let mut rows = Vec::new();
    let mut bytes = 0u64;
    for i in indices {
        let entry = dir
            .entries
            .get(i)
            .or_else(|| arc.as_ref()?.get(i))
            .ok_or("invalid batch index")?;
        if directories && !entry.name.to_ascii_lowercase().ends_with(".cl3") {
            return Err("expected CL3 batch".into());
        }
        if !directories {
            bytes += u64::from(entry.declared);
        }
        if bytes > 64 << 20 {
            return Err("DW_PACK batch exceeds limit".into());
        }
        rows.push(entry);
    }
    for entry in rows {
        let data = if entry.index >= arc::BASE {
            arc.as_ref()
                .ok_or("missing ARC directory")?
                .read(file, entry, directories)
        } else {
            file.seek(SeekFrom::Start(entry.offset))
                .map_err(|e| e.to_string())?;
            if directories {
                cl3_prefix(file, entry)
            } else {
                decoded(file, entry)
            }
        }
        .map_err(|e| format!("#{} {}: {e}", entry.index, entry.name))?;
        if directories {
            bytes += (4 + data.len()) as u64;
            if bytes > 64 << 20 {
                return Err("DW_PACK directory batch exceeds limit".into());
            }
            emit(&(data.len() as u32).to_le_bytes())?;
        }
        emit(&data)?;
    }
    Ok(())
}

pub fn run(mut args: impl Iterator<Item = OsString>) -> Result<(), String> {
    let action = args.next().ok_or(USAGE)?;
    let path = args.next().ok_or(USAGE)?;
    let index = if action == "entry" || action == "read" {
        Some(
            args.next()
                .and_then(|v| v.to_str()?.parse::<usize>().ok())
                .ok_or(USAGE)?,
        )
    } else {
        None
    };
    let many = if action == "read-many" || action == "cl3-index" || action == "stream" {
        Some((args.next().ok_or(USAGE)?, args.next().ok_or(USAGE)?))
    } else {
        None
    };
    if args.next().is_some()
        || !matches!(
            action.to_str(),
            Some(
                "read"
                    | "read-many"
                    | "cl3-index"
                    | "stream"
                    | "cpk"
                    | "index"
                    | "index-arc"
                    | "list"
                    | "verify"
                    | "entry"
            )
        )
    {
        return Err(USAGE.into());
    }
    let mut file = File::open(Path::new(&path)).map_err(|e| e.to_string())?;
    let meta = file.metadata().map_err(|e| e.to_string())?;
    if !meta.is_file() {
        return Err("expected DW_PACK file".into());
    }
    if action == "cpk" {
        return send(&cpk(&mut file, meta.len())?);
    }
    let mut dir = directory(&mut file, meta.len())?;
    if let Some((digest, selection)) = many {
        if action == "stream" {
            if dir.header_and_table_sha256 != digest.to_str().ok_or(USAGE)? {
                return Err("DW_PACK directory changed".into());
            }
            let entry = selection
                .to_str()
                .and_then(|v| v.parse::<usize>().ok())
                .and_then(|i| dir.entries.get(i))
                .ok_or("invalid movie index")?;
            if io::IsTerminal::is_terminal(&io::stdout()) {
                return Err("binary DW_PACK output requires a pipe".into());
            }
            file.seek(SeekFrom::Start(entry.offset))
                .map_err(|e| e.to_string())?;
            return stream_movie(&mut file, entry, &mut io::stdout().lock())
                .map_err(|e| format!("#{} {}: {e}", entry.index, entry.name));
        }
        return batch(
            &mut file,
            &dir,
            digest.to_str().ok_or(USAGE)?,
            selection.to_str().ok_or(USAGE)?,
            action == "cl3-index",
            send,
        );
    }
    if action == "index" || action == "index-arc" {
        use std::io::Write;
        if action == "index-arc" && dir.entries.iter().any(arc::container) {
            let contents = arc::Contents::open(&mut file, &dir)?;
            dir.entries.extend(contents.entries);
        }
        let mut writer = io::BufWriter::new(io::stdout().lock());
        for e in &dir.entries {
            writeln!(
                writer,
                "{}\t{}\t{}\t{}\t{}",
                e.index, e.name, e.stored, e.declared, e.offset
            )
            .map_err(|e| e.to_string())?;
        }
        return writer.flush().map_err(|e| e.to_string());
    }
    let mut buf = vec![0; 256 * 1024];
    if let Some(i) = index {
        if i >= arc::BASE {
            let contents = arc::Contents::open(&mut file, &dir)?;
            let entry = contents.get(i).ok_or("index outside ARC directory")?;
            let data = contents
                .read(&mut file, entry, false)
                .map_err(|e| e.to_string())?;
            if action == "read" {
                return send(&data);
            }
            let mut entry = entry.clone();
            entry.stored_sha256 = Some(format!("{:x}", Sha256::digest(data)));
            return crate::emit(&entry);
        }
        let entry = dir.entries.get_mut(i).ok_or("index outside directory")?;
        file.seek(SeekFrom::Start(entry.offset))
            .map_err(|e| e.to_string())?;
        if action == "read" {
            return send(
                &decoded(&mut file, entry)
                    .map_err(|e| format!("#{} {}: {e}", entry.index, entry.name))?,
            );
        }
        check(&mut file, entry, &mut buf)?;
        return crate::emit(entry);
    }
    if action == "verify" {
        for entry in &mut dir.entries {
            check(&mut file, entry, &mut buf)?;
            dir.verified += 1;
        }
    }
    crate::emit(&dir)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;
    fn put(buf: &mut [u8], p: usize, v: u32) {
        buf[p..p + 4].copy_from_slice(&v.to_le_bytes());
    }
    const DATA: usize = HEADER + ROW * 2;
    #[test]
    fn movie_stream_checks_chunks_and_partial_last_batch() {
        let mut dir = parse(&sample()).unwrap();
        let entry = &mut dir.entries[0];
        let mut bytes = vec![0u8; 16 + 33 * 12];
        for (i, n) in [0x1234, 33, CHUNK, 16 + 33 * 12].into_iter().enumerate() {
            put(&mut bytes, 4 * i, n);
        }
        for i in 0..33 {
            let pos = 16 + i * 12;
            put(&mut bytes, pos, if i < 32 { CHUNK } else { 23 });
            put(&mut bytes, pos + 4, 2);
            put(&mut bytes, pos + 8, i as u32 * 2);
            bytes.extend_from_slice(&[0x20, 0x80]);
        }
        entry.stored = bytes.len() as u32;
        entry.declared = 32 * CHUNK + 23;
        let mut target = Vec::new();
        assert!(stream_movie(&mut &bytes[..], entry, &mut target).is_err());
        entry.name = "movie.usm".into();
        stream_movie(&mut &bytes[..], entry, &mut target).unwrap();
        assert_eq!(target.len(), entry.declared as usize);
        assert!(target.iter().all(|v| *v == b'A'));
        assert_eq!(target, decoded(&mut &bytes[..], entry).unwrap());
        assert!(stream_movie(&mut &bytes[..bytes.len() - 1], entry, &mut io::sink()).is_err());
        entry.declared = (512 << 20) + 1;
        assert!(stream_movie(&mut &bytes[..], entry, &mut io::sink()).is_err());
        assert!(decoded(&mut &bytes[..], entry).is_err());
    }

    #[test]
    fn collection_prefix_can_cross_a_block() {
        let mut head = vec![0; 224];
        head[..4].copy_from_slice(b"CL3L");
        head[64..79].copy_from_slice(b"FILE_COLLECTION");
        put(&mut head, 96, 260);
        put(&mut head, 100, 150000);
        put(&mut head, 104, 224);
        assert_eq!(cl3_directory_size(&head, 150224).unwrap(), 224 + 260 * 560);
        assert!(cl3_directory_size(&head, 150223).is_err());
        assert!(cl3_directory_size(&head[..64], 150224).is_err());
        put(&mut head, 96, u32::MAX);
        assert!(cl3_directory_size(&head, 150224).is_err());
        put(&mut head, 96, 260);
        put(&mut head, 104, u32::MAX);
        assert!(cl3_directory_size(&head, 150224).is_err());
    }
    #[test]
    fn bounded_huffman() {
        let mut out = [0; 5];
        decode_block(&[0x20, 0x80], &mut out).unwrap();
        assert_eq!(&out, b"AAAAA");
        // tree (A B) and sequence ABBAB
        decode_block(&[0x90, 0x48, 0x4d], &mut out).unwrap();
        assert_eq!(&out, b"ABBAB");
        assert!(decode_block(&[0x90, 0x48], &mut out).is_err());
        assert!(decode_block(&[0xff; 64], &mut out).is_err());
    }
    fn sample() -> Vec<u8> {
        let mut b = vec![0; DATA + 46];
        b[..8].copy_from_slice(b"DW_PACK\0");
        put(&mut b, 12, 2);
        put(&mut b, 16, 7);
        for (i, name) in ["a/b", "c/d"].iter().enumerate() {
            let row = &mut b[HEADER + i * ROW..][..ROW];
            put(row, 4, (7 << 16) + i as u32);
            row[8..11].copy_from_slice(name.as_bytes());
            put(row, 272, [30, 16][i]);
            put(row, 276, [2, 0][i]);
            put(row, 280, 1);
            put(row, 284, [0, 30][i]);
        }
        for (i, v) in [0x1234, 1, CHUNK, 28, 2, 2, 0].into_iter().enumerate() {
            put(&mut b, DATA + 4 * i, v);
        }
        for (i, v) in [0x1234, 0, CHUNK, 16].into_iter().enumerate() {
            put(&mut b, DATA + 30 + 4 * i, v);
        }
        b
    }
    fn parse(b: &[u8]) -> Result<Directory, String> {
        directory(&mut &b[..], b.len() as u64)
    }
    #[test]
    fn batch_checks_selection_before_reading_and_keeps_order() {
        let b = sample();
        let dir = parse(&b).unwrap();
        let expected = decoded(&mut &b[DATA..], &dir.entries[0]).unwrap();
        let mut file = io::Cursor::new(&b);
        let digest = &dir.header_and_table_sha256;
        let mut parts = Vec::new();
        batch(&mut file, &dir, digest, "1,0,1", false, |part| {
            parts.push(part.to_vec());
            Ok(())
        })
        .unwrap();
        assert_eq!(parts, vec![vec![], expected, vec![]]);
        for bad in ["", "0,", "0,2", "-1", &"1,".repeat(2049)] {
            assert!(batch(&mut file, &dir, digest, bad, false, |_| panic!()).is_err());
        }
        assert!(batch(&mut file, &dir, "stale", "0", false, |_| panic!()).is_err());
        assert!(batch(&mut file, &dir, digest, "0", true, |_| panic!()).is_err());
    }
    #[test]
    fn nested_dlc_cpk_signature_does_not_change_companion_index() {
        let mut r = parse(&sample()).unwrap().entries.remove(0);
        r.name = "dl01.cpk".into();
        let mut data = b"CPK \xFF\0\0\0\x40\0\0\0\0\0\0\0@UTF".to_vec();
        assert!(validate_payload(&r, &data).is_ok());
        assert!(validate_payload(&r, b"DUMMY").is_ok());
        assert!(validate_payload(&r, b"dummy").is_ok());
        assert!(validate_payload(&r, b"dummy\0").is_err());
        assert!(validate_payload(&r, &data[..19]).is_err());
        data[0] = b'A';
        assert!(validate_payload(&r, &data).is_err());
        data[0] = b'C';
        r.name = "directory.cpk".into();
        assert!(validate_payload(&r, &data).is_err());
        assert!(validate_payload(&r, b"DUMMY").is_err());
        assert!(validate_payload(&r, b"DW_PACK\0").is_ok());
    }
    #[test]
    fn list_reads_only_table() {
        let b = sample();
        let mut c = Cursor::new(&b[..DATA]);
        let d = directory(&mut c, b.len() as u64).unwrap();
        assert_eq!(c.position(), DATA as u64);
        assert_eq!((d.part, d.entries.len(), d.empty_entries), (7, 2, 1));
        assert_eq!(d.entries[1].offset, DATA as u64 + 30);
    }
    #[test]
    fn rejects_all_truncations_and_trailing_data() {
        let mut b = sample();
        for n in 0..b.len() {
            assert!(parse(&b[..n]).is_err());
        }
        b.push(0);
        assert!(parse(&b).is_err());
    }
    #[test]
    fn rejects_corruption_ranges_and_flags() {
        for (pos, value) in [
            (0, 0),
            (8, 1),
            (12, 0),
            (12, u32::MAX),
            (16, 65536),
            (HEADER + 4, 1),
            (HEADER + ROW + 4, 7 << 16),
            (HEADER + 280, 0),
            (HEADER + 280, 2),
            (HEADER + 284, 1),
            (HEADER + 272, u32::MAX),
            (HEADER + ROW + 284, u32::MAX),
            (HEADER + ROW + 284, 29),
            (HEADER + ROW + 284, 31),
        ] {
            let mut b = sample();
            put(&mut b, pos, value);
            assert!(parse(&b).is_err(), "{pos}");
        }
    }
    #[test]
    fn rejects_unsafe_or_duplicate_paths() {
        for path in [
            "a/b", "A\\B", "../x", "a/../x", "./b", "/x", "\\x", "c:/x", "a//b", "a:b", "a/.. /y",
            "",
        ] {
            let mut b = sample();
            let field = &mut b[HEADER + ROW + 8..][..260];
            field.fill(0);
            field[..path.len()].copy_from_slice(path.as_bytes());
            assert!(parse(&b).is_err(), "{path}");
        }
        assert!(virtual_path(&[1; 260]).is_err());
        assert!(virtual_path(&[0x82, 0]).is_err());
    }
    #[test]
    fn bounded_reads_survive_broken_neighbor() {
        let original = sample();
        let d = parse(&original).unwrap();
        let mut scratch = [0; 1];
        for pos in [0, 4, 8, 12, 16, 20, 24] {
            let mut b = original.clone();
            put(&mut b, DATA + pos, u32::MAX);
            let mut c = Cursor::new(&b[DATA..]);
            assert!(verify_entry(&mut c, &d.entries[0], &mut scratch).is_err());
            assert!(c.position() <= 30);
            c.set_position(30);
            assert!(verify_entry(&mut c, &d.entries[1], &mut scratch).is_ok());
        }
        let mut c = Cursor::new(&original[DATA..]);
        assert!(verify_entry(&mut c, &d.entries[0], &mut scratch).is_ok());
        assert_eq!(c.position(), 30);
        assert!(
            verify_entry(&mut &original[DATA..DATA + 29], &d.entries[0], &mut scratch).is_err()
        );
    }
}
