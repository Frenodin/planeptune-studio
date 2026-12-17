//! Search .NET BinaryWriter catalogs without allocating a managed object for every asset.
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{ffi::OsString, fs::File, io::Read};

#[derive(Serialize)]
struct Page<'a> {
    scanned: i32,
    total: i32,
    hits: Vec<[&'a str; 3]>,
}

struct Cursor<'a>(&'a [u8]);
impl<'a> Cursor<'a> {
    fn take(&mut self, n: usize) -> Option<&'a [u8]> {
        let (part, tail) = self.0.split_at_checked(n)?;
        self.0 = tail;
        Some(part)
    }
    fn flag(&mut self) -> Option<bool> {
        match self.take(1)?[0] {
            0 => Some(false),
            1 => Some(true),
            _ => None,
        }
    }
    fn text(&mut self) -> Option<&'a str> {
        let mut size = 0usize;
        for shift in [0, 7, 14, 21] {
            let b = self.take(1)?[0];
            size |= usize::from(b & 127) << shift;
            if b < 128 && size <= 65536 {
                return std::str::from_utf8(self.take(size)?).ok();
            }
        }
        None
    }
}
fn fold(s: &str) -> String {
    s.chars()
        .map(|c| {
            let mut chars = c.to_uppercase();
            let first = chars.next().unwrap_or(c);
            if chars.next().is_some() { c } else { first }
        })
        .collect()
}
fn search<'a>(data: &'a [u8], stamp: &str, numeric: bool, query: &str) -> Option<Page<'a>> {
    let (digest, bytes) = data.split_at_checked(32)?;
    if &Sha256::digest(bytes)[..] != digest || query.is_empty() {
        return None;
    }
    let mut c = Cursor(bytes);
    if c.text()? != stamp {
        return None;
    }
    // Negative count denotes a classified shard with one extra role string per row.
    let count = i32::from_le_bytes(c.take(4)?.try_into().ok()?).checked_neg()?;
    if !(1..=2000000).contains(&count) {
        return None;
    }
    let mut page = Page {
        scanned: count,
        total: 0,
        hits: Vec::new(),
    };
    let ascii = query.is_ascii();
    let folded = fold(query);
    let matches = |s: &str| {
        if ascii && s.is_ascii() {
            s.as_bytes()
                .windows(query.len())
                .any(|part| part.eq_ignore_ascii_case(query.as_bytes()))
        } else {
            fold(s).contains(&folded)
        }
    };
    for _ in 0..count {
        let name = c.text()?;
        let archive = c.text()?;
        let index = c.text()?;
        c.text()?;
        c.text()?;
        let id = c.text()?;
        c.flag()?;
        if c.flag()? {
            c.text()?;
        }
        let hero = if c.flag()? { c.text()? } else { "" };
        let role = c.text()?;
        if if numeric {
            index == query
        } else {
            [name, id, archive, hero, role].into_iter().any(matches)
        } {
            page.total += 1;
            if page.hits.len() < 200 {
                page.hits.push([name, archive, id])
            }
        }
    }
    c.0.is_empty().then_some(page)
}

pub(crate) fn run(args: impl Iterator<Item = OsString>) -> Result<(), String> {
    let args = args.collect::<Vec<_>>();
    let [path, stamp, mode, query] = args.as_slice() else {
        return Err("resource-search FILE STAMP id|text QUERY".into());
    };
    let mut f = File::open(path).map_err(|e| e.to_string())?;
    if f.metadata().map_err(|e| e.to_string())?.len() > 512 << 20 {
        return Err("Oversize index".into());
    }
    let mut data = Vec::new();
    (&mut f)
        .take((512 << 20) + 1)
        .read_to_end(&mut data)
        .map_err(|e| e.to_string())?;
    let numeric = match mode.to_str() {
        Some("id") => true,
        Some("text") => false,
        _ => return Err("Query type".into()),
    };
    let result = search(
        &data,
        stamp.to_str().ok_or("Stamp")?,
        numeric,
        query.to_str().ok_or("Query")?,
    )
    .ok_or("Stale or corrupt index")?;
    println!(
        "{}",
        serde_json::to_string(&result).map_err(|e| e.to_string())?
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn seal(data: &[u8]) -> Vec<u8> {
        let mut v = Sha256::digest(data).to_vec();
        v.extend_from_slice(data);
        v
    }
    #[test]
    fn indexed_roles_and_limits() {
        let mut rows = b"\x01X".to_vec();
        rows.extend((-201i32).to_le_bytes());
        for _ in 0..201 {
            rows.extend(b"\x03ABC\x01Z\x0211\0\0\x01I\0\0\0");
            rows.push(14);
            rows.extend("Текстур".as_bytes());
        }
        let blob = seal(&rows);
        let hit = search(&blob, "X", false, "ТЕКСт").unwrap();
        assert_eq!((hit.total, hit.hits.len()), (201, 200));
        assert_eq!(search(&blob, "X", true, "1").unwrap().total, 0);
        assert_eq!(search(&blob, "X", true, "11").unwrap().total, 201);
        assert!(search(&blob, "Y", false, "abc").is_none());
        assert!(search(&seal(&rows[..rows.len() - 1]), "X", false, "abc").is_none());
        let mut bad = blob;
        bad[0] ^= 1;
        assert!(search(&bad, "X", false, "abc").is_none());
    }
}
