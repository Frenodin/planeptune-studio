//! UE4 PAK v3 for Cyberdimension Neptunia. No extraction to disk.
use std::{
    ffi::OsString,
    fs::File,
    io::{self, Read, Seek, SeekFrom, Write},
};
pub const USAGE: &str = "svs-mod-manager pak4 ARCHIVE.pak";
const LIMIT: u64 = 64 << 20;

fn take<'a>(input: &mut &'a [u8], size: usize) -> Result<&'a [u8], String> {
    let (a, b) = input.split_at_checked(size).ok_or("PAK truncated")?;
    *input = b;
    Ok(a)
}
fn u32le(b: &[u8]) -> u32 {
    u32::from_le_bytes(b[..4].try_into().unwrap())
}
fn u64le(b: &[u8]) -> u64 {
    u64::from_le_bytes(b[..8].try_into().unwrap())
}
fn string(input: &mut &[u8]) -> Result<String, String> {
    let n = u32le(take(input, 4)?) as i32;
    if n == 0 || n.unsigned_abs() > 4096 {
        return Err("PAK string length".into());
    }
    let mut s = if n > 0 {
        String::from_utf8(take(input, n as usize)?.to_vec()).map_err(|e| e.to_string())?
    } else {
        let units = take(input, 2 * (-n) as usize)?
            .chunks_exact(2)
            .map(|p| u16::from_le_bytes([p[0], p[1]]))
            .collect::<Vec<_>>();
        String::from_utf16(&units).map_err(|e| e.to_string())?
    };
    if s.pop() != Some('\0') || s.chars().any(char::is_control) {
        return Err("PAK invalid string".into());
    }
    Ok(s)
}
fn index(mut data: &[u8], limit: u64, out: &mut impl Write) -> Result<(), String> {
    if string(&mut data)? != "../../../" {
        return Err("PAK mount".into());
    }
    let count = u32le(take(&mut data, 4)?);
    if count == 0 || count > 250000 {
        return Err("PAK count".into());
    }
    let mut end = 0;
    for i in 0..count {
        let path = string(&mut data)?;
        let entry = take(&mut data, 53)?;
        let pos = u64le(entry);
        let size = u64le(&entry[8..]);
        if path.contains(['\\', ':'])
            || path.split('/').any(|p| matches!(p, "" | "." | ".."))
            || size != u64le(&entry[16..])
            || u32le(&entry[24..]) != 0
            || entry[48] != 0
        {
            return Err(format!("Unsupported PAK entry #{i}"));
        }
        if pos < end || pos > limit || limit - pos < 53 || size > limit - pos - 53 {
            return Err(format!("PAK bounds #{i}"));
        }
        end = pos + 53 + size;
        let sha = entry[28..48]
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>();
        writeln!(out, "{i}\t{path}\t{pos}\t{size}\t{sha}").map_err(|e| e.to_string())?;
    }
    if !data.is_empty() {
        return Err("PAK trailing data".into());
    }
    Ok(())
}
pub fn run(mut args: impl Iterator<Item = OsString>) -> Result<(), String> {
    let path = args.next().ok_or(USAGE)?;
    if args.next().is_some() {
        return Err(USAGE.into());
    }
    let mut f = File::open(path).map_err(|e| e.to_string())?;
    let footer = f.seek(SeekFrom::End(-44)).map_err(|e| e.to_string())?;
    let mut b = [0; 44];
    f.read_exact(&mut b).map_err(|e| e.to_string())?;
    let offset = u64le(&b[8..]);
    let size = u64le(&b[16..]);
    if u32le(&b) != 0x5a6f12e1
        || u32le(&b[4..]) != 3
        || offset > footer
        || size != footer - offset
        || size > LIMIT
    {
        return Err("PAK version or length".into());
    }
    let mut bytes = vec![0; size as usize];
    f.seek(SeekFrom::Start(offset))
        .and_then(|_| f.read_exact(&mut bytes))
        .map_err(|e| e.to_string())?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    index(&bytes, offset, &mut out)?;
    out.flush().map_err(|e| e.to_string())
}
#[cfg(test)]
mod tests {
    use super::*;
    fn sample(name: &str) -> Vec<u8> {
        let mut b = b"\x0a\0\0\0../../../\0\x01\0\0\0".to_vec();
        b.extend_from_slice(&((name.len() + 1) as u32).to_le_bytes());
        b.extend_from_slice(name.as_bytes());
        b.extend_from_slice(&[0; 54]);
        b
    }
    #[test]
    fn ranges() {
        let mut b = sample("pl/hero.uasset");
        assert!(index(&b, 53, &mut vec![]).is_ok());
        assert!(index(&b, 52, &mut vec![]).is_err());
        let i = b.len() - 53;
        b[i..i + 8].fill(255);
        assert!(index(&b, u64::MAX, &mut vec![]).is_err());
        assert!(index(&b[..i], 54, &mut vec![]).is_err());
    }
    #[test]
    fn paths() {
        for name in ["../actor", "/bad", "a\tb", "C:/other", "a\\b"] {
            assert!(index(&sample(name), 53, &mut vec![]).is_err())
        }
        assert_eq!(
            string(&mut &b"\xfe\xff\xff\xff\x42\x30\0\0"[..]).unwrap(),
            "あ"
        );
    }
}
