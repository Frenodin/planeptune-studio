//! Library staging uses same-volume moves. Only the replacement index and
//! commit journal coexist with old metadata. Duplicate payloads are free.
use super::*;
use crate::space::{Budget, Kind, Report};

impl Store {
    // Defer creating a brand new library until the complete import fits.
    pub(super) fn for_import(path: &Path) -> Result<(Self, Index)> {
        let root = transaction::plain(path)?;
        if root.try_exists().map_err(message)?
            && fs::read_dir(&root).map_err(message)?.next().is_some()
        {
            return Self::open(path);
        }
        let parent = root
            .ancestors()
            .find(|p| p.is_dir())
            .ok_or("Missing library parent")?;
        let guards = backup::pin_directories(parent)?;
        Ok((
            Self {
                root,
                _lock: None,
                _guards: guards,
            },
            Index::empty(),
        ))
    }

    pub(super) fn import_space(
        &self,
        old: &Index,
        new: &Index,
        sources: &[Source],
    ) -> Result<Report> {
        let mut budget = Budget::default();
        let d = budget.at(&self.root, "library")?;
        let known = old.objects()?;
        let mut keys = BTreeSet::new();
        for src in sources {
            let record = &new.packages[&src.sha];
            if old.packages.contains_key(&src.sha) {
                d.reuse(record.archive_bytes);
                continue;
            }
            if keys.insert(format!("envelopes/{}", src.sha)) {
                d.file(Kind::Library, record.envelope_bytes());
            }
            for file in &record.manifest.files {
                if known.contains_key(&file.sha256)
                    || !keys.insert(format!("objects/{}", file.sha256))
                {
                    d.reuse(file.size);
                } else {
                    d.file(Kind::Library, file.size);
                }
            }
        }
        let bytes = new.bytes()?;
        let prior = old.bytes()?;
        if bytes != prior {
            d.file(Kind::Temporary, bytes.len() as u64);
            d.file(
                Kind::Temporary,
                serde_json::to_vec(&keys).map_err(message)?.len() as u64,
            );
            if self._lock.is_none() {
                d.file(Kind::Temporary, prior.len() as u64);
                d.file(Kind::Metadata, 64);
            }
            // The desktop app replaces its local release-number table after import.
            if !keys.is_empty() {
                let table = transaction::plain(&self.root.join("studio-numbers.tsv"))?;
                let prev = if table.try_exists().map_err(message)? {
                    plan::metadata(&table)?.len()
                } else {
                    0
                };
                let extra = new
                    .packages
                    .values()
                    .map(|r| (r.manifest.id.len() + r.manifest.version.len() + 3) as u64)
                    .sum::<u64>();
                d.file(Kind::Temporary, prev.saturating_add(extra));
            }
            d.reserve(6 + (keys.len() as u64).div_ceil(8));
        }
        Ok(budget.finish())
    }
}
