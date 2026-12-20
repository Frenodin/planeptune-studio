//! PS3 / ReVerse CPK. List TOC or return a bounded selection on stdout.
use std::{
    ffi::OsString,
    fs::File,
    io::{Read, Seek, SeekFrom, Write},
};
type R<T> = Result<T, String>;
pub const USAGE: &str = "svs-mod-manager ps3-cpk ARCHIVE [ROW[,ROW...]]";
// A 4096-square ReVerse portrait atlas needs 64 MiB plus its TID header.
// Apply the same ceiling to compressed input and total expanded output.
const SELECTION_LIMIT: u64 = 96 << 20;
const LARGE_ATLAS_LIMIT: u64 = 144 << 20;

fn selection_limit(count: usize, filename: &[u8]) -> u64 {
    if count == 1
        && filename.len() > 4
        && filename[filename.len() - 4..].eq_ignore_ascii_case(b".tid")
    {
        LARGE_ATLAS_LIMIT
    } else {
        SELECTION_LIMIT
    }
}

fn valid(v: bool, msg: &str) -> R<()> {
    if v { Ok(()) } else { Err(format!("CPK {msg}")) }
}
fn field(b: &[u8], p: usize, n: usize) -> R<u64> {
    let s = b.get(p..p + n).ok_or("CPK field")?;
    Ok(s.iter().fold(0, |v, x| v * 256 + u64::from(*x)))
}
fn read(f: &mut File, pos: u64, n: usize) -> R<Vec<u8>> {
    let mut b = vec![0; n];
    f.seek(SeekFrom::Start(pos))
        .and_then(|_| f.read_exact(&mut b))
        .map_err(|e| e.to_string())?;
    Ok(b)
}
struct Table {
    b: Vec<u8>,
    columns: Vec<(String, usize, usize, bool)>,
    rows: usize,
    stride: usize,
    strings: usize,
    end: usize,
}
impl Table {
    fn load(f: &mut File, offset: u64, kind: &[u8]) -> R<Self> {
        let header = read(f, offset, 16)?;
        let n = u64::from_le_bytes(header[8..].try_into().unwrap());
        valid(
            &header[..4] == kind && (32..=16 << 20).contains(&n),
            "header",
        )?;
        let mut b = read(f, offset + 16, n as usize)?;
        if !b.starts_with(b"@UTF") {
            let mut k = 0x5fu8;
            for x in &mut b {
                *x ^= k;
                k = k.wrapping_mul(0x15);
            }
        }
        Self::parse(b)
    }

    fn parse(b: Vec<u8>) -> R<Self> {
        let get = |p, n| field(&b, p, n).map(|x| x as usize);
        let start = get(8, 4)? + 8;
        let strings = get(12, 4)? + 8;
        let end = get(16, 4)? + 8;
        let count = get(24, 2)?;
        let stride = get(26, 2)?;
        let rows = get(28, 4)?;
        valid(
            b.starts_with(b"@UTF")
                && get(4, 4)? + 8 <= b.len()
                && count <= 128
                && rows <= 150000
                && 32 <= start
                && start + rows * stride <= strings
                && strings <= end
                && end <= b.len(),
            "UTF bounds",
        )?;
        let mut t = Self {
            b,
            columns: vec![],
            rows,
            stride,
            strings,
            end,
        };
        let (mut p, mut q) = (32, start);
        for _ in 0..count {
            let flags = field(&t.b, p, 1)? as usize;
            let key = t.string(field(&t.b, p + 1, 4)?)?;
            let key = std::str::from_utf8(key)
                .map_err(|e| e.to_string())?
                .to_owned();
            p += 5;
            let n = *[1, 1, 2, 2, 4, 4, 8, 8, 4, 8, 4, 8]
                .get(flags & 15)
                .ok_or("UTF type")?;
            let (at, width, row) = match flags >> 4 {
                1 => (0, 0, false),
                3 => {
                    p += n;
                    (p - n, n, false)
                }
                5 => {
                    q += n;
                    (q - n, n, true)
                }
                _ => return Err("UTF class".into()),
            };
            t.columns.push((key, at, width, row));
        }
        valid(p <= start && q == start + stride, "UTF layout")?;
        Ok(t)
    }
    fn string(&self, v: u64) -> R<&[u8]> {
        let index = usize::try_from(v)
            .ok()
            .and_then(|n| self.strings.checked_add(n))
            .ok_or("UTF string offset")?;
        let s = self.b.get(index..self.end).ok_or("UTF string")?;
        let n = s
            .iter()
            .take(1025)
            .position(|x| *x == 0)
            .ok_or("UTF terminator")?;
        Ok(&s[..n])
    }
    fn val(&self, i: usize, key: &str) -> R<u64> {
        valid(i < self.rows, "row")?;
        let (_, off, n, row) = self
            .columns
            .iter()
            .find(|x| x.0 == key)
            .ok_or("UTF column")?;
        field(&self.b, off + if *row { i * self.stride } else { 0 }, *n)
    }
}
pub(crate) struct PlainFile {
    pub name: Vec<u8>,
    pub offset: u64,
    pub stored: u32,
    pub size: u32,
}

/// Read a plain CRI directory from a bounded subrange. The DLC reader
/// requires both tables to begin with the literal @UTF signature.
pub(crate) fn plain_directory(
    limit: u64,
    mut range: impl FnMut(u64, usize) -> R<Vec<u8>>,
) -> R<Vec<PlainFile>> {
    let mut load = |offset: u64, tag: &[u8]| -> R<Table> {
        valid(offset <= limit && limit - offset >= 16, "table offset")?;
        let header = range(offset, 16)?;
        valid(header.len() == 16 && &header[..4] == tag, "table header")?;
        let n = u64::from_le_bytes(header[8..].try_into().unwrap());
        valid(
            (32..=4 << 20).contains(&n) && n <= limit - offset - 16,
            "table length",
        )?;
        let bytes = range(offset + 16, n as usize)?;
        valid(
            bytes.len() == n as usize && bytes.starts_with(b"@UTF"),
            "plain UTF table",
        )?;
        Table::parse(bytes)
    };
    let header = load(0, b"CPK ")?;
    let content = header.val(0, "ContentOffset")?;
    let n = header.val(0, "ContentSize")?;
    let toc_pos = header.val(0, "TocOffset")?;
    let base = content.min(toc_pos);
    valid(
        header.rows == 1
            && base == 2048
            && 16 + header.b.len() as u64 <= base
            && content <= limit
            && n <= limit - content
            && (toc_pos < content || content + n <= toc_pos),
        "DLC offsets",
    )?;
    let toc = load(toc_pos, b"TOC ")?;
    let toc_size = 16 + toc.b.len() as u64;
    valid(
        (1..=65536).contains(&toc.rows)
            && toc.rows as u64 == header.val(0, "Files")?
            && toc_size == header.val(0, "TocSize")?
            && (toc_pos > content || toc_size <= content - toc_pos),
        "DLC directory",
    )?;
    let mut files = Vec::with_capacity(toc.rows);
    let mut ranges = Vec::with_capacity(toc.rows);
    for i in 0..toc.rows {
        let offset = base
            .checked_add(toc.val(i, "FileOffset")?)
            .ok_or("CPK offset")?;
        let stored = toc.val(i, "FileSize")?;
        let size = toc.val(i, "ExtractSize")?;
        valid(
            offset >= content
                && offset <= content + n
                && stored <= content + n - offset
                && (1..=64 << 20).contains(&stored)
                && (1..=64 << 20).contains(&size),
            "DLC file bounds",
        )?;
        let mut name = toc.string(toc.val(i, "DirName")?)?.to_vec();
        if !name.is_empty() {
            name.push(b'/');
        }
        name.extend(toc.string(toc.val(i, "FileName")?)?);
        valid((1..=259).contains(&name.len()), "DLC file name")?;
        ranges.push((offset, offset + stored));
        files.push(PlainFile {
            name,
            offset,
            stored: stored as u32,
            size: size as u32,
        });
    }
    ranges.sort_unstable();
    valid(
        !ranges.windows(2).any(|p| p[0].1 > p[1].0),
        "overlapping DLC files",
    )?;
    Ok(files)
}

struct Bits<'a> {
    bytes: &'a [u8],
    p: usize,
}
impl Bits<'_> {
    fn next(&mut self, n: usize) -> R<usize> {
        let mut v = 0;
        for _ in 0..n {
            self.p = self.p.checked_sub(1).ok_or("CRILAYLA bits")?;
            v = v * 2 + ((self.bytes[self.p / 8] >> (self.p % 8)) & 1) as usize;
        }
        Ok(v)
    }
}
pub(crate) fn expand(data: &[u8], size: usize) -> R<Vec<u8>> {
    if data.len() == size {
        return Ok(data.to_vec());
    }
    valid(
        data.len() >= 272 && &data[..8] == b"CRILAYLA" && size <= LARGE_ATLAS_LIMIT as usize,
        "compression",
    )?;
    let le = |i| u32::from_le_bytes(data[i..i + 4].try_into().unwrap()) as usize;
    let h = le(12);
    valid(
        le(8) + 256 == size && 16 + h + 256 == data.len(),
        "compressed length",
    )?;
    let mut bits = Bits {
        bytes: &data[16..16 + h],
        p: h * 8,
    };
    let mut out = vec![0; size];
    out[..256].copy_from_slice(&data[16 + h..]);
    let mut j = size;
    while j > 256 {
        if bits.next(1)? == 0 {
            j -= 1;
            out[j] = bits.next(8)? as u8;
            continue;
        }
        let d = bits.next(13)? + 3;
        let mut len = 3;
        for n in [2, 3, 5].into_iter().chain(std::iter::repeat(8)) {
            let v = bits.next(n)?;
            len += v;
            if v != (1 << n) - 1 {
                break;
            }
        }
        valid(j + d <= size && len <= j - 256, "back reference")?;
        for _ in 0..len {
            j -= 1;
            out[j] = out[j + d]
        }
    }
    Ok(out)
}
fn selected_rows(selection: &str) -> R<Vec<usize>> {
    let mut rows = Vec::new();
    for token in selection.split(',') {
        valid(rows.len() < 2048, "too many entries")?;
        rows.push(token.parse::<usize>().map_err(|_| USAGE)?);
    }
    Ok(rows)
}

pub fn run(mut args: impl Iterator<Item = OsString>) -> R<()> {
    let path = args.next().ok_or(USAGE)?;
    let selection = args
        .next()
        .map(|x| selected_rows(&x.to_string_lossy()))
        .transpose()?;
    valid(args.next().is_none(), USAGE)?;
    let mut f = File::open(path).map_err(|e| e.to_string())?;
    let limit = f.metadata().map_err(|e| e.to_string())?.len();
    let head = Table::load(&mut f, 0, b"CPK ")?;
    let base = head.val(0, "TocOffset")?;
    let content = head.val(0, "ContentOffset")?;
    // PS3 stores the TOC first. ReVerse places it after the payload (>4 GiB).
    let start = base.min(content);
    valid(
        start == 2048 && base != content && base <= limit.saturating_sub(16) && content <= limit,
        "offsets",
    )?;
    let end = if content < base { base } else { limit };
    let toc = Table::load(&mut f, base, b"TOC ")?;
    valid(
        toc.rows as u64 == head.val(0, "Files")?
            && 16 + toc.b.len() as u64 <= (if base < content { content } else { limit }) - base,
        "TOC",
    )?;
    let mut stdout = std::io::BufWriter::new(std::io::stdout().lock());
    let mut emitted = 0u64;
    for n in 0..selection.as_ref().map_or(toc.rows, Vec::len) {
        let i = selection.as_ref().map_or(n, |rows| rows[n]);
        valid(i < toc.rows, "index")?;
        let v = |k| toc.val(i, k);
        let pos = start.checked_add(v("FileOffset")?).ok_or("CPK offset")?;
        let stored = v("FileSize")?;
        let size = v("ExtractSize")?;
        valid(
            pos >= content
                && pos <= end
                && stored <= end - pos
                && ((stored > 0 && size > 0) || (base > content && stored == 0 && size == 0)),
            "range",
        )?;
        if let Some(rows) = selection.as_ref() {
            let max = selection_limit(rows.len(), toc.string(v("FileName")?)?);
            valid(
                size > 0 && size <= max - emitted && stored <= max,
                "selection limit",
            )?;
            emitted += size;
            let b = read(&mut f, pos, stored as usize)?;
            stdout
                .write_all(&expand(&b, size as usize)?)
                .map_err(|e| e.to_string())?;
        } else {
            let dir = toc.string(v("DirName")?)?;
            let file = toc.string(v("FileName")?)?;
            valid(
                !file.is_empty() && !dir.iter().chain(file).any(|x| x.is_ascii_control()),
                "name",
            )?;
            write!(stdout, "{i}\t{}\t{pos}\t{stored}\t{size}\t", v("ID")?)
                .map_err(|e| e.to_string())?;
            if !dir.is_empty() {
                stdout
                    .write_all(dir)
                    .and_then(|_| stdout.write_all(b"/"))
                    .map_err(|e| e.to_string())?;
            }
            stdout
                .write_all(file)
                .and_then(|_| stdout.write_all(b"\n"))
                .map_err(|e| e.to_string())?;
        }
    }
    stdout.flush().map_err(|e| e.to_string())
}
#[cfg(test)]
mod tests {
    use super::*;

    fn chunk(tag: &[u8], columns: &[(&str, u32)]) -> Vec<u8> {
        let mut names = b"dir\0file.tid\0".to_vec();
        let mut bytes = vec![0; 32];
        bytes[..4].copy_from_slice(b"@UTF");
        bytes[24..26].copy_from_slice(&(columns.len() as u16).to_be_bytes());
        bytes[26..28].copy_from_slice(&(4 * columns.len() as u16).to_be_bytes());
        bytes[28..32].copy_from_slice(&1u32.to_be_bytes());
        for (k, _) in columns {
            bytes.push(if k.ends_with("Name") { 0x5a } else { 0x54 });
            bytes.extend_from_slice(&(names.len() as u32).to_be_bytes());
            names.extend_from_slice(k.as_bytes());
            names.push(0);
        }
        let start = bytes.len() as u32 - 8;
        bytes[8..12].copy_from_slice(&start.to_be_bytes());
        for (_, v) in columns {
            bytes.extend_from_slice(&v.to_be_bytes());
        }
        let strings = bytes.len() as u32 - 8;
        bytes[12..16].copy_from_slice(&strings.to_be_bytes());
        bytes.extend(names);
        let end = bytes.len() as u32 - 8;
        bytes[16..20].copy_from_slice(&end.to_be_bytes());
        bytes[4..8].copy_from_slice(&end.to_be_bytes());
        let mut out = tag.to_vec();
        out.extend_from_slice(&[0; 4]);
        out.extend_from_slice(&(bytes.len() as u64).to_le_bytes());
        out.extend(bytes);
        out
    }

    fn dlc(toc_first: bool) -> Vec<u8> {
        let (toc_pos, content) = if toc_first {
            (2048u32, 4096u32)
        } else {
            (4096, 2048)
        };
        let toc = chunk(
            b"TOC ",
            &[
                ("DirName", 0),
                ("FileName", 4),
                ("FileOffset", content - 2048),
                ("FileSize", 8),
                ("ExtractSize", 8),
            ],
        );
        let mut out = chunk(
            b"CPK ",
            &[
                ("ContentOffset", content),
                ("ContentSize", 8),
                ("TocOffset", toc_pos),
                ("TocSize", toc.len() as u32),
                ("Files", 1),
            ],
        );
        out.resize(6144, 0);
        out[toc_pos as usize..toc_pos as usize + toc.len()].copy_from_slice(&toc);
        out
    }

    fn directory_in(b: &[u8]) -> R<Vec<PlainFile>> {
        plain_directory(b.len() as u64, |p, n| {
            Ok(b[p as usize..p as usize + n].to_vec())
        })
    }

    #[test]
    fn nested_dlc_requires_two_plain_tables_and_valid_ranges() {
        for toc_first in [true, false] {
            let data = dlc(toc_first);
            let rows = directory_in(&data).unwrap();
            assert_eq!(rows.len(), 1);
            assert_eq!(rows[0].name, b"dir/file.tid");
            assert_eq!(rows[0].offset, if toc_first { 4096 } else { 2048 });
            for n in [0, 4, 8, 15, 20, 105, 2048, 4096] {
                assert!(directory_in(&data[..n]).is_err());
            }
            let toc = if toc_first { 2048 } else { 4096 };
            for at in [0, 16, toc, toc + 16, toc + 16 + 32 + 25 + 8] {
                let mut invalid = data.clone();
                invalid[at] ^= 0x80;
                assert!(directory_in(&invalid).is_err());
            }
        }
    }
    #[test]
    fn large_atlases_are_isolated_from_batches() {
        assert!(selection_limit(1, b"tex_01.TID") >= 134_279_936);
        assert!(selection_limit(2, b"tex_all.tid") < 2 * 67_108_992);
        assert!(selection_limit(1, b"tex_01.tid.bak") < 134_279_936);
        assert!(selection_limit(1, b"") < 134_279_936);
    }
    #[test]
    fn selections_are_ordered_and_bounded() {
        assert_eq!(selected_rows("13,8,2,13").unwrap(), vec![13, 8, 2, 13]);
        assert_eq!(selected_rows("1").unwrap(), vec![1]);
        for bad in ["", "-1", "3,", ",2", "1,,2", &("0,".repeat(2048) + "0")] {
            assert!(selected_rows(bad).is_err());
        }
    }
    #[test]
    fn bounds() {
        assert!(field(&[0], 0, 4).is_err());
        assert_eq!(field(&[1, 2], 0, 2).unwrap(), 258);
        assert!(expand(&[0; 8], 1024).is_err());
    }
    #[test]
    fn literals() {
        let mut b = b"CRILAYLA\x01\0\0\0\x02\0\0\0\x80\x20".to_vec();
        b.extend_from_slice(&[0; 256]);
        assert_eq!(expand(&b, 257).unwrap()[256], 65);
        b[17] = 255;
        assert!(expand(&b, 257).is_err());
        assert!(expand(&b, 258).is_err());
    }
}
