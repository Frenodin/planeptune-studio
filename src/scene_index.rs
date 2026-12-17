//! Compact object directory for authenticated Unity 2021 player scenes.
//! Only reads stdin. The editor keeps the serialized bytes and resolves the offsets.
use std::io::{self, Read, Write};

const LIMIT: usize = 256 << 20;
type Result<T> = std::result::Result<T, &'static str>;

struct Cursor<'a> {
    bytes: &'a [u8],
    at: usize,
}

impl<'a> Cursor<'a> {
    fn take(&mut self, length: usize) -> Result<&'a [u8]> {
        let start = self.at;
        self.at = start.checked_add(length).ok_or("offset overflow")?;
        self.bytes.get(start..self.at).ok_or("truncated section")
    }

    fn u32(&mut self) -> Result<u32> {
        Ok(u32::from_le_bytes(self.take(4)?.try_into().unwrap()))
    }

    fn u64(&mut self) -> Result<u64> {
        Ok(u64::from_le_bytes(self.take(8)?.try_into().unwrap()))
    }

    fn array(&mut self, count: u32, stride: usize) -> Result<()> {
        self.take(
            (count as usize)
                .checked_mul(stride)
                .ok_or("size overflow")?,
        )?;
        Ok(())
    }
}

fn directory(bytes: &[u8]) -> Result<Vec<[u32; 6]>> {
    let header = bytes.get(..48).ok_or("header")?;
    if &header[8..12] != 22u32.to_be_bytes()
        || header[16] != 0
        || u64::from_be_bytes(header[24..32].try_into().unwrap()) != bytes.len() as u64
    {
        return Err("unsupported serialized scene");
    }
    let base = u64::from_be_bytes(header[32..40].try_into().unwrap());
    let meta = u32::from_be_bytes(header[20..24].try_into().unwrap()) as usize;
    if base > bytes.len() as u64 || base < 48 + meta as u64 {
        return Err("metadata size");
    }
    let mut r = Cursor {
        bytes: &bytes[..48 + meta],
        at: 48,
    };
    if r.take(11)? != b"2021.2.5f1\0" || r.u32()? != 19 || r.take(1)? != [1] {
        return Err("unsupported version, platform or type tree");
    }
    let count = r.u32()?;
    if count > 4096 {
        return Err("type count");
    }
    let mut types = Vec::new();
    for _ in 0..count {
        let id = r.u32()?;
        types.push(id);
        r.take(3 + 16 + if id == 114 { 16 } else { 0 })?;
        let nodes = r.u32()?;
        let strings = r.u32()?;
        r.array(nodes, 32)?;
        r.take(strings as usize)?;
        let deps = r.u32()?;
        r.array(deps, 4)?;
    }
    let count = r.u32()?;
    r.take((4 - r.at % 4) % 4)?;
    if count > 2_000_000 || count as usize > (r.bytes.len() - r.at) / 24 {
        return Err("object count");
    }
    let mut rows = Vec::with_capacity(count as usize);
    for _ in 0..count {
        let pid = u32::try_from(r.u64()?).map_err(|_| "scene path id")?;
        let offset = base.checked_add(r.u64()?).ok_or("bad object offset")?;
        let size = r.u32()?;
        let class = *types.get(r.u32()? as usize).ok_or("class index")?;
        if offset > bytes.len() as u64 || size as u64 > bytes.len() as u64 - offset {
            return Err("object bounds");
        }
        if !matches!(class, 1 | 4 | 23 | 33 | 64 | 114 | 137 | 205) {
            continue;
        }
        let mut row = [class, pid, offset as u32, size, 0, 0];
        if class == 1 {
            let start = offset as usize;
            let mut obj = Cursor {
                bytes: &bytes[start..start + size as usize],
                at: 0,
            };
            let components = obj.u32()?;
            obj.array(components, 12)?;
            obj.take(4)?;
            let length = obj.u32()?;
            row[4] = (start + obj.at) as u32;
            row[5] = length;
            obj.take(length as usize)?;
        }
        rows.push(row);
    }
    rows.sort_unstable_by_key(|r| r[1]);
    if rows.windows(2).any(|p| p[0][1] == p[1][1]) {
        return Err("duplicate path id");
    }
    Ok(rows)
}

pub fn run() -> std::result::Result<(), String> {
    let mut bytes = Vec::new();
    io::stdin()
        .lock()
        .take((LIMIT + 1) as u64)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    if bytes.len() > LIMIT {
        return Err("scene exceeds 256 MiB".into());
    }
    let rows = directory(&bytes)?;
    let mut output = io::BufWriter::with_capacity(1 << 18, io::stdout().lock());
    output.write_all(b"SVSI0001").map_err(|e| e.to_string())?;
    for row in rows {
        for value in row {
            output
                .write_all(&value.to_le_bytes())
                .map_err(|e| e.to_string())?;
        }
    }
    output.flush().map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn scene() -> Vec<u8> {
        let mut b = vec![0; 144 + 16];
        b[8..12].copy_from_slice(&22u32.to_be_bytes());
        b[20..24].copy_from_slice(&84u32.to_be_bytes());
        b[24..32].copy_from_slice(&160u64.to_be_bytes());
        b[32..40].copy_from_slice(&144u64.to_be_bytes());
        b[48..59].copy_from_slice(b"2021.2.5f1\0");
        b[59] = 19;
        b[63] = 1;
        b[64] = 1;
        b[68] = 1;
        b[103] = 1;
        b[108] = 42;
        b[124] = 16;
        b[152] = 3;
        b[156..159].copy_from_slice(b"npc");
        b
    }
    #[test]
    fn validates_object_and_name_ranges() {
        assert_eq!(directory(&scene()).unwrap(), [[1, 42, 144, 16, 156, 3]]);
        for i in [68, 91, 103, 116, 124, 128, 144, 152] {
            let mut b = scene();
            b[i..i + 4].fill(255);
            assert!(directory(&b).is_err() || directory(&b).unwrap().is_empty());
        }
    }
    #[test]
    fn rejects_truncated_header() {
        for n in 0..48 {
            assert!(directory(&vec![0; n]).is_err());
        }
    }
    #[test]
    fn rejects_oversized_metadata() {
        let mut b = scene();
        b[20..24].fill(255);
        assert!(directory(&b).is_err());
    }
}
