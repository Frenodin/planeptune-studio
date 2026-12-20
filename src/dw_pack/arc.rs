//! VII DLC stores an ARC2 tree inside DW_PACK. Re;Birth1 and SHG use plain
//! CRI CPK archives. Read only intersecting PAC blocks for both variants.
use super::{
    CHUNK, Directory, Entry, chunk_table, cl3_directory_size, decode_block, dlc_cpk,
    validate_payload, virtual_path, word,
};
use std::collections::HashSet;
use std::io::{self, Read, Seek, SeekFrom};

pub(super) const BASE: usize = 1 << 16;
const CPK_BASE: usize = 2 * BASE;
const ROW: usize = 24;
const MAX_ARCHIVE: u32 = 384 << 20; // largest supplied ARC is 367,821,040 bytes

struct Blocks {
    table: Vec<u8>,
    start: u64,
    size: usize,
}

impl Blocks {
    fn range(&self, file: &mut (impl Read + Seek), begin: usize, n: usize) -> io::Result<Vec<u8>> {
        if begin > self.size || n > self.size - begin || n > 64 << 20 {
            return Err(io::Error::other("ARC range"));
        }
        let end = begin + n;
        let mut bytes = Vec::with_capacity(n);
        if n == 0 {
            return Ok(bytes);
        }
        let mut packed = Vec::new();
        let mut block = Vec::new();
        let chunk = CHUNK as usize;
        for i in begin / chunk..end.div_ceil(chunk) {
            let item = &self.table[i * 12..][..12];
            let stored = word(item, 4) as usize;
            if stored > 2 * chunk {
                return Err(io::Error::other("oversized ARC block"));
            }
            file.seek(SeekFrom::Start(self.start + u64::from(word(item, 8))))?;
            packed.resize(stored, 0);
            file.read_exact(&mut packed)?;
            block.resize(word(item, 0) as usize, 0);
            decode_block(&packed, &mut block)?;
            let pos = i * chunk;
            bytes.extend_from_slice(&block[begin.saturating_sub(pos)..block.len().min(end - pos)]);
        }
        Ok(bytes)
    }
}

fn big(bytes: &[u8], at: usize) -> usize {
    word(bytes, at).swap_bytes() as usize
}

fn header(data: &[u8], size: usize) -> Result<(usize, usize, usize), String> {
    if data.len() < 16 || &data[..4] != b"ARC\x02" {
        return Err("expected ARC2 header".into());
    }
    let count = big(data, 4);
    let table = big(data, 8);
    let names = big(data, 12);
    if !(2..=BASE).contains(&count)
        || table != ROW * count
        || !(1..=4 << 20).contains(&names)
        || 16 + table + names > size
    {
        return Err("ARC directory bounds".into());
    }
    Ok((count, 16 + table, 16 + table + names))
}

fn entries(data: &[u8], size: usize) -> Result<Vec<Entry>, String> {
    let (count, start, base) = header(data, size)?;
    let names = data.get(start..base).ok_or("short ARC directory")?;
    let mut parents = vec![None; count];
    parents[0] = Some(String::new());
    let mut unique = HashSet::new();
    let mut result = Vec::new();
    let mut spans = Vec::new();
    for (i, row) in data[16..start].chunks_exact(ROW).enumerate() {
        let kind = big(row, 0);
        let label = big(row, 8);
        let n = big(row, 12);
        let off = big(row, 20);
        let prefix = parents[i].take().ok_or("disconnected ARC tree")?;
        if big(row, 4) > count || big(row, 16) != 0 || label >= names.len() {
            return Err("ARC node metadata".into());
        }
        let path = if i == 0 {
            if kind != 0x03000000 || label != 0 || names[0] != 0 {
                return Err("ARC root".into());
            }
            String::new()
        } else {
            let field = &names[label..];
            let leaf = virtual_path(&field[..field.len().min(260)])?;
            if leaf.contains(['/', '#']) || prefix.len() + leaf.len() > 512 {
                return Err("ARC component".into());
            }
            format!("{prefix}{leaf}").to_lowercase()
        };
        match kind {
            0x03000000 | 0x02000000 if (kind == 0x03000000) == (i == 0) => {
                if off == 0 || off > count - i || n > count - i - off {
                    return Err("ARC children".into());
                }
                let first = i + off;
                let prefix = if i == 0 { path } else { format!("{path}/") };
                for slot in &mut parents[first..first + n] {
                    if slot.replace(prefix.clone()).is_some() {
                        return Err("multiple ARC parents".into());
                    }
                }
            }
            0x04000000 => {
                if off > size - base
                    || n > size - base - off
                    || n > 64 << 20
                    || (base + off) % 8 != 0
                {
                    return Err("ARC file extent".into());
                }
                let pos = base + off;
                // GAME/ is the archive's mount point. Keep SYSTEM/ and all
                // other top-level folders. Never search another PAC for it.
                let name = path.strip_prefix("game/").unwrap_or(&path).to_owned();
                if !unique.insert(name.clone()) {
                    return Err("duplicate ARC member".into());
                }
                spans.push((pos, pos + n));
                result.push(Entry {
                    index: BASE + i,
                    name,
                    offset: pos as u64,
                    stored: n as u32,
                    declared: n as u32,
                    flag: 4,
                    stored_sha256: None,
                });
            }
            _ => return Err("ARC node type".into()),
        }
    }
    spans.sort_unstable();
    if result.is_empty() || spans.windows(2).any(|p| p[0].1 > p[1].0) {
        return Err("empty or overlapping ARC data".into());
    }
    Ok(result)
}

pub(super) struct Contents {
    blocks: Blocks,
    pub(super) entries: Vec<Entry>,
}

pub(super) fn container(entry: &Entry) -> bool {
    entry.name.eq_ignore_ascii_case("contents.arc") || (dlc_cpk(&entry.name) && entry.declared > 5)
}

fn cpk_entries(
    file: &mut (impl Read + Seek),
    blocks: &Blocks,
    outer: &Entry,
) -> Result<Vec<Entry>, String> {
    let rows = crate::ps3_cpk::plain_directory(blocks.size as u64, |pos, n| {
        blocks
            .range(file, pos as usize, n)
            .map_err(|e| e.to_string())
    })?;
    let mut names = HashSet::new();
    let mut entries = Vec::with_capacity(rows.len());
    for (i, mut row) in rows.into_iter().enumerate() {
        row.name.push(0);
        let name = format!("{}/{}", outer.name, virtual_path(&row.name)?).to_lowercase();
        if name.contains('#') || !names.insert(name.clone()) {
            return Err("ambiguous CPK member".into());
        }
        entries.push(Entry {
            index: CPK_BASE + i,
            name,
            offset: row.offset,
            stored: row.stored,
            declared: row.size,
            flag: 5,
            stored_sha256: None,
        });
    }
    Ok(entries)
}

impl Contents {
    pub(super) fn open(file: &mut (impl Read + Seek), dir: &Directory) -> Result<Self, String> {
        let mut containers = dir.entries.iter().filter(|e| container(e));
        let outer = containers.next().ok_or("missing DLC container")?;
        if containers.next().is_some() {
            return Err("ambiguous DLC containers".into());
        }
        if !(16..=MAX_ARCHIVE).contains(&outer.declared) {
            return Err("ARC size".into());
        }
        file.seek(SeekFrom::Start(outer.offset))
            .map_err(|e| e.to_string())?;
        let (table, _) = chunk_table(&mut file.take(u64::from(outer.stored)), outer)
            .map_err(|e| e.to_string())?;
        let blocks = Blocks {
            start: outer.offset + 16 + table.len() as u64,
            size: outer.declared as usize,
            table,
        };
        let entries = if dlc_cpk(&outer.name) {
            cpk_entries(file, &blocks, outer)?
        } else {
            let mut bytes = blocks
                .range(file, 0, blocks.size.min(CHUNK as usize))
                .map_err(|e| e.to_string())?;
            let (_, _, end) = header(&bytes, blocks.size)?;
            if end > bytes.len() {
                bytes.extend(
                    blocks
                        .range(file, bytes.len(), end - bytes.len())
                        .map_err(|e| e.to_string())?,
                );
            }
            entries(&bytes, blocks.size)?
        };
        let names: HashSet<_> = dir.entries.iter().map(|r| r.name.to_lowercase()).collect();
        if entries.iter().any(|e| names.contains(&e.name)) {
            return Err("ambiguous PAC and ARC path".into());
        }
        Ok(Self { blocks, entries })
    }

    pub(super) fn get(&self, id: usize) -> Option<&Entry> {
        let i = self.entries.binary_search_by_key(&id, |r| r.index).ok()?;
        self.entries.get(i)
    }

    pub(super) fn read(
        &self,
        file: &mut (impl Read + Seek),
        entry: &Entry,
        directory: bool,
    ) -> io::Result<Vec<u8>> {
        let at = entry.offset as usize;
        let length = entry.declared as usize;
        if entry.index >= CPK_BASE {
            let raw = self.blocks.range(file, at, entry.stored as usize)?;
            let mut bytes = if entry.stored == entry.declared {
                raw
            } else {
                crate::ps3_cpk::expand(&raw, length).map_err(io::Error::other)?
            };
            validate_payload(entry, &bytes)?;
            if directory {
                bytes.truncate(cl3_directory_size(&bytes, entry.declared)?);
            }
            return Ok(bytes);
        }
        if directory {
            let mut data = self.blocks.range(file, at, length.min(CHUNK as usize))?;
            let n = cl3_directory_size(&data, entry.declared)?;
            if n > data.len() {
                data.extend(self.blocks.range(file, at + data.len(), n - data.len())?);
            }
            data.truncate(n);
            return Ok(data);
        }
        let data = self.blocks.range(file, at, length)?;
        validate_payload(entry, &data)?;
        Ok(data)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    fn set(data: &mut [u8], at: usize, n: u32) {
        data[at..at + 4].copy_from_slice(&n.to_be_bytes());
    }

    fn sample() -> Vec<u8> {
        let mut bytes = vec![0; 160 + 24];
        bytes[..4].copy_from_slice(b"ARC\x02");
        set(&mut bytes, 4, 5);
        set(&mut bytes, 8, 120);
        set(&mut bytes, 12, 24);
        for (i, (kind, ordinal, label, size, offset)) in [
            (3, 0, 0, 1, 1),
            (2, 0, 1, 1, 1),
            (2, 0, 6, 2, 1),
            (4, 1, 10, 7, 16),
            (4, 2, 16, 6, 0),
        ]
        .into_iter()
        .enumerate()
        {
            let at = 16 + 24 * i;
            bytes[at] = kind;
            set(&mut bytes, at + 4, ordinal);
            set(&mut bytes, at + 8, label);
            set(&mut bytes, at + 12, size);
            set(&mut bytes, at + 20, offset);
        }
        let names = b"\0GAME\0Map\0A.tid\0B.ism2\0";
        bytes[136..136 + names.len()].copy_from_slice(names);
        bytes[160..166].copy_from_slice(b"ISM2xx");
        bytes[176..183].copy_from_slice(b"TIDxyzz");
        bytes
    }

    #[test]
    fn tree_supports_reordered_files_and_original_node_ids() {
        let data = sample();
        let items = entries(&data[..160], data.len()).unwrap();
        assert_eq!(items.len(), 2);
        assert_eq!(items[0].name, "map/a.tid");
        assert_eq!(items[1].name, "map/b.ism2");
        assert_eq!(
            (items[0].index, items[0].offset, items[0].declared),
            (BASE + 3, 176, 7)
        );
        assert_eq!(
            (items[1].index, items[1].offset, items[1].declared),
            (BASE + 4, 160, 6)
        );
    }

    #[test]
    fn rejects_bad_paths_trees_and_extents() {
        let data = sample();
        for n in 0..160 {
            assert!(entries(&data[..n], data.len()).is_err());
        }
        for (at, value) in [
            (0, 0),
            (4, 65537),
            (8, 1),
            (12, u32::MAX),
            (16, 0),
            (24, 1),
            (28, 2),
            (36, 0),
            (40, 0x03000000),
            (48, 24),
            (52, 0),
            (60, u32::MAX),
            (76, 1),
            (100, 33),
            (108, 0),
            (108, u32::MAX),
            (120, 10),
            (128, 1),
        ] {
            let mut bad = data.clone();
            set(&mut bad, at, value);
            assert!(entries(&bad, bad.len()).is_err(), "{at}: {value}");
        }
        for bad_name in [b"../x!\0", b"foo:b\0", b"bad#1\0", b"a\\bxy\0"] {
            let mut bad = data.clone();
            bad[146..152].copy_from_slice(bad_name);
            assert!(entries(&bad, bad.len()).is_err());
        }
    }

    #[test]
    fn bounded_subrange_skips_unrelated_compressed_chunks() {
        let mut table = vec![];
        for (i, n) in [CHUNK, CHUNK, 9].into_iter().enumerate() {
            for v in [n, 2, (2 * i) as u32] {
                table.extend(v.to_le_bytes());
            }
        }
        // A corrupt first chunk is never expanded while fetching the tail.
        let mut file = Cursor::new([0xff, 0xff, 0x20, 0x80, 0x21, 0]);
        let blocks = Blocks {
            table,
            start: 0,
            size: 2 * CHUNK as usize + 9,
        };
        assert_eq!(
            blocks.range(&mut file, blocks.size - 12, 7).unwrap(),
            b"AAABBBB"
        );
        assert!(blocks.range(&mut file, blocks.size - 8, 9).is_err());
        assert!(blocks.range(&mut file, usize::MAX, 0).is_err());
        assert!(blocks.range(&mut file, 0, 1).is_err());
    }
}
