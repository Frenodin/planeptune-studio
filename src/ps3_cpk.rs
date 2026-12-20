//! PS3 / ReVerse CPK. List TOC or return a bounded selection on stdout.
use std::{
    ffi::OsString,
    fs::File,
    io::{Read, Seek, SeekFrom, Write},
};
type R<T> = Result<T, String>;
pub const USAGE: &str = "svs-mod-manager ps3-cpk ARCHIVE [ROW[,ROW...]]";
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
fn expand(data: &[u8], size: usize) -> R<Vec<u8>> {
    if data.len() == size {
        return Ok(data.to_vec());
    }
    valid(
        data.len() >= 272 && &data[..8] == b"CRILAYLA" && size <= 64 << 20,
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
    let mut remaining = 64u64 << 20;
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
        if selection.is_some() {
            valid(
                size > 0 && size <= remaining && stored <= 64 << 20,
                "selection limit",
            )?;
            remaining -= size;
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
