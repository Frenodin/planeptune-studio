//! Neptunia Virtual Stars PC. Inspect only the directory and entry headers.
use std::{
    ffi::OsString,
    fs::File,
    io::{self, Read, Seek, SeekFrom, Write},
    path::Path,
};
pub const USAGE: &str = "svs-mod-manager gdat ARCHIVE.dat";
fn read<R: Read, const N: usize>(r: &mut R) -> Result<[u8; N], String> {
    let mut b = [0; N];
    r.read_exact(&mut b).map_err(|e| format!("GDAT: {e}"))?;
    Ok(b)
}
fn directory(r: &mut impl Read, size: u64) -> Result<Vec<(u64, u32)>, String> {
    if read::<_, 4>(r)? != *b"GDAT" {
        return Err("GDAT signature".into());
    }
    let n = u32::from_le_bytes(read(r)?);
    let mut pos = 8 + 8 * u64::from(n);
    if !(1..=65536).contains(&n) || pos > size {
        return Err("GDAT count".into());
    }
    let mut rows = Vec::with_capacity(n as usize);
    for i in 0..n {
        let off = u64::from(u32::from_le_bytes(read(r)?));
        let len = u32::from_le_bytes(read(r)?);
        if off != pos || len == 0 || len > 64 * 1024 * 1024 || off + u64::from(len) > size {
            return Err(format!("GDAT bounds #{i}"));
        }
        rows.push((off, len));
        pos += u64::from(len);
    }
    if pos != size {
        return Err("GDAT trailing bytes".into());
    }
    Ok(rows)
}
pub fn run(mut args: impl Iterator<Item = OsString>) -> Result<(), String> {
    let path = args.next().ok_or(USAGE)?;
    if args.next().is_some() {
        return Err(USAGE.into());
    }
    let mut f = File::open(Path::new(&path)).map_err(|e| e.to_string())?;
    let size = f.metadata().map_err(|e| e.to_string())?.len();
    let rows = directory(&mut f, size)?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    for (i, (off, len)) in rows.into_iter().enumerate() {
        f.seek(SeekFrom::Start(off)).map_err(|e| e.to_string())?;
        let mut b = [0; 144];
        let n = (len as usize).min(b.len());
        f.read_exact(&mut b[..n]).map_err(|e| e.to_string())?;
        let (kind, bytes) = if &b[128..132] == b"BILZ" {
            let decoded = u32::from_be_bytes(b[132..136].try_into().unwrap());
            if len <= 144
                || u32::from_be_bytes(b[136..140].try_into().unwrap()) != len - 144
                || decoded > 128 * 1024 * 1024
            {
                return Err(format!("BILZ #{i}"));
            }
            let s: String = b[..4]
                .iter()
                .rev()
                .filter(|x| x.is_ascii_alphanumeric())
                .map(|x| char::from(*x))
                .collect();
            (if s.is_empty() { "bin".to_owned() } else { s }, decoded)
        } else if b.starts_with(b"<?xml") {
            ("xml".into(), len)
        } else if b[..4].iter().all(u8::is_ascii_digit) {
            ("txt".into(), len)
        } else {
            ("raw".into(), len)
        };
        writeln!(out, "{off}\t{len}\t{kind}\t{bytes}").map_err(|e| e.to_string())?;
    }
    out.flush().map_err(|e| e.to_string())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ranges() {
        let mut b = *b"GDAT\x01\0\0\0\x10\0\0\0\x03\0\0\0";
        assert_eq!(directory(&mut &b[..], 19).unwrap(), vec![(16, 3)]);
        for n in [18, 20] {
            assert!(directory(&mut &b[..], n).is_err());
        }
        b[8] = 15;
        assert!(directory(&mut &b[..], 19).is_err());
        b[4] = 255;
        assert!(directory(&mut &b[..], 19).is_err());
        assert!(directory(&mut &b[..6], 19).is_err());
    }
}
