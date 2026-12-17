use super::*;

// Expose the stored ZIP as a seekable input to the normal v1 validator. The
// manifest read from the ZIP authenticates destination paths in the mutable index.
struct Slice {
    end: u64,
    file: PathBuf,
    offset: u64,
}

pub(super) struct Archive {
    slices: Vec<Slice>,
    position: u64,
    length: u64,
    open: Option<(usize, File)>,
    // Keep an update locked from validation through publication.
    _update: Option<File>,
}

impl Archive {
    pub(super) fn new(store: &Store, sha: &str, record: &Record) -> Result<Self> {
        let frame = store.entry(&format!("envelopes/{sha}"))?;
        if fs::metadata(&frame).map_err(message)?.len() != record.envelope_bytes() {
            return Err(format!("Invalid ZIP envelope for {}", record.manifest.id));
        }
        Self::layout(record, frame, 0, None, |f| {
            let file = store.entry(&format!("objects/{}", f.sha256))?;
            if fs::metadata(&file).map_err(message)?.len() != f.size {
                return Err(format!("Invalid library object size: {}", f.path));
            }
            Ok((file,0))
        })
    }

    pub(super) fn layout(
        record: &Record, frame: PathBuf, mut frame_pos: u64, update: Option<File>,
        object: impl Fn(&FileEntry) -> Result<(PathBuf,u64)>,
    ) -> Result<Self> {
        let mut slices = Vec::new();
        let mut end = 0;
        for (start, f) in record.segments()? {
            if start != end {
                slices.push(Slice {
                    end: start,
                    file: frame.clone(),
                    offset: frame_pos,
                });
                frame_pos += start - end;
            }
            end = start + f.size;
            let (file, offset) = object(f)?;
            if f.size != 0 {
                slices.push(Slice {
                    end,
                    file,
                    offset,
                });
            }
        }
        if end != record.archive_bytes {
            slices.push(Slice {
                end: record.archive_bytes,
                file: frame,
                offset: frame_pos,
            });
        }
        Ok(Self {
            slices,
            length: record.archive_bytes,
            position: 0,
            open: None,
            _update: update,
        })
    }
}

impl Read for Archive {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        if self.position >= self.length || buf.is_empty() {
            return Ok(0);
        }
        let i = self.slices.partition_point(|s| s.end <= self.position);
        let part = &self.slices[i];
        if self.open.as_ref().is_none_or(|(index, _)| *index != i) {
            let start = if i == 0 { 0 } else { self.slices[i - 1].end };
            let mut file = package::plain_file(&part.file).map_err(io::Error::other)?;
            file.seek(SeekFrom::Start(part.offset + self.position - start))?;
            self.open = Some((i, file));
        }
        let count = (part.end - self.position).min(buf.len() as u64) as usize;
        let size = self.open.as_mut().unwrap().1.read(&mut buf[..count])?;
        if size == 0 {
            return Err(io::ErrorKind::UnexpectedEof.into());
        }
        self.position += size as u64;
        Ok(size)
    }
}

impl Seek for Archive {
    fn seek(&mut self, pos: SeekFrom) -> io::Result<u64> {
        let next = match pos {
            SeekFrom::Start(n) => Some(n),
            SeekFrom::Current(n) => self.position.checked_add_signed(n),
            SeekFrom::End(n) => self.length.checked_add_signed(n),
        }
        .ok_or(io::ErrorKind::InvalidInput)?;
        if next != self.position {
            self.open = None;
            self.position = next;
        }
        Ok(next)
    }
}
