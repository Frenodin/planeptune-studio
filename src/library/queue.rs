//! A queue belongs to one local library/profile. Keep source paths out of
//! snapshots and exports. All transitions happen under the library lock.
use super::*;
use std::sync::{
    Arc,
    atomic::{AtomicBool, Ordering},
};

const MAX_BYTES: u64 = 8 * 1024 * 1024;
const MAX_JOBS: usize = 2048;
const INVALID: &str = "Invalid import queue / Некорректная очередь импорта";
const STALE: &str = "Archive changed. Add it again / Архив изменился. Добавьте его заново";
const STOP: &str = "Paused / Приостановлено";

#[derive(Clone, Default)]
pub(super) struct Stop(Option<Arc<AtomicBool>>);
impl Stop {
    pub(super) fn listen(enabled: bool) -> Self {
        if !enabled {
            return Self(None);
        }
        let value = Arc::new(AtomicBool::new(false));
        let flag = value.clone();
        // One command per process. Closing the manager also closes the pipe.
        std::thread::spawn(move || {
            let _ = io::stdin().read(&mut [0u8; 1]);
            flag.store(true, Ordering::Release);
        });
        Self(Some(value))
    }
    fn stopped(&self) -> bool {
        self.0.as_ref().is_some_and(|s| s.load(Ordering::Acquire))
    }
    pub(super) fn ensure(&self) -> Result<()> {
        if self.stopped() {
            Err(STOP.into())
        } else {
            Ok(())
        }
    }
    pub(super) fn open(&self, path: &Path) -> Result<impl Read + Seek + use<>> {
        Ok(Input(package::plain_file(path)?, self.clone()))
    }
}
struct Input(File, Stop);
impl Read for Input {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        if self.1.stopped() {
            return Err(io::Error::other(STOP));
        }
        self.0.read(buf)
    }
}
impl Seek for Input {
    fn seek(&mut self, pos: SeekFrom) -> io::Result<u64> {
        self.0.seek(pos)
    }
}

#[derive(Deserialize, Serialize, PartialEq, Eq, Clone, Copy)]
#[serde(rename_all = "lowercase")]
enum State {
    Pending,
    Checking,
    Ready,
    Committing,
    Done,
    Paused,
    Duplicate,
    Damaged,
    Failed,
    Missing,
    Changed,
}
use State::*;
#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Job {
    key: String,
    path: PathBuf,
    stamp: Option<(u64, u64)>,
    state: State,
    id: String,
    version: String,
    sha256: String,
    deps: Vec<package::Requirement>,
    detail: String,
}
#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Queue {
    format: u32,
    profile: String,
    jobs: Vec<Job>,
}

fn stamp(path: &Path) -> Result<(u64, u64)> {
    let meta = package::plain_file(path)?.metadata().map_err(message)?;
    let changed = meta
        .modified()
        .map_err(message)?
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(message)?;
    Ok((meta.len(), changed.as_nanos() as u64))
}
fn valid_path(path: &Path) -> bool {
    path.is_absolute()
        && path
            .extension()
            .is_some_and(|x| x.eq_ignore_ascii_case("svsmod"))
}
fn location(store: &Store, profile: &str) -> Result<PathBuf> {
    let key = Sha256::digest(profile.as_bytes());
    transaction::plain(&store.root.join(format!("import-{key:x}.queue.json")))
}
impl Queue {
    pub(super) fn load(store: &Store, index: &Index, profile: &str) -> Result<Self> {
        if !index.profiles.contains_key(profile) {
            return Err("Unknown profile / Нет профиля".into());
        }
        let path = location(store, profile)?;
        if !path.try_exists().map_err(message)? {
            return Ok(Self {
                format: 1,
                profile: profile.into(),
                jobs: Vec::new(),
            });
        }
        let mut bytes = Vec::new();
        package::plain_file(&path)?
            .take(MAX_BYTES + 1)
            .read_to_end(&mut bytes)
            .map_err(message)?;
        if bytes.len() as u64 > MAX_BYTES {
            return Err(INVALID.into());
        }
        let mut q: Self = serde_json::from_slice(&bytes).map_err(|_| INVALID)?;
        let mut keys = BTreeSet::new();
        if q.format != 1
            || q.profile != profile
            || q.jobs.len() > MAX_JOBS
            || q.jobs.iter().any(|j| {
                !valid_path(&j.path)
                    || !transaction::valid_id(&j.key)
                    || !keys.insert(&j.key)
                    || (!j.sha256.is_empty() && !digest_ok(&j.sha256))
            })
        {
            return Err(INVALID.into());
        }
        // Store::open recovered .pending before this read. Only an atomically
        // published index proves that a previously in-flight import finished.
        let mut dirty = false;
        for job in &mut q.jobs {
            if matches!(job.state, Checking | Committing) {
                job.state = if job.state == Committing
                    && index.profiles[profile].get(&job.id) == Some(&job.sha256)
                {
                    Done
                } else {
                    Paused
                };
                dirty = true;
            }
        }
        if dirty {
            q.save(store)?;
        }
        Ok(q)
    }
    fn save(&self, store: &Store) -> Result<()> {
        let path = location(store, &self.profile)?;
        let data = serde_json::to_vec(self).map_err(message)?;
        if self.jobs.len() > MAX_JOBS || data.len() as u64 > MAX_BYTES {
            return Err("Queue full / Очередь заполнена".into());
        }
        let temp = store.root.join(format!(".queue-{}.tmp", transaction::id()));
        transaction::new_file(&temp, &data)?;
        if let Err(e) = fs::rename(&temp, &path) {
            let _ = fs::remove_file(temp);
            return Err(message(e));
        }
        Ok(())
    }
    fn at(&self, key: &str) -> Result<usize> {
        self.jobs
            .iter()
            .position(|j| j.key == key)
            .ok_or_else(|| "Queue changed / Очередь изменилась".into())
    }
    fn check(&mut self, store: &Store, index: &Index, i: usize, stop: &Stop) -> Result<()> {
        if self.jobs[i].state != Pending {
            return Err(INVALID.into());
        }
        self.jobs[i].state = Checking;
        self.save(store)?;
        let j = &mut self.jobs[i];
        let result = (|| -> Result<Package> {
            let path = transaction::plain(&j.path)?;
            let mut input = stop.open(&path)?;
            let now = stamp(&path)?;
            if j.stamp.is_some_and(|s| s != now) {
                return Err(STALE.into());
            }
            j.stamp = Some(now);
            let (p, _, _) = package::read_layout(&mut input)?;
            if !j.sha256.is_empty() && p.archive_sha256 != j.sha256 {
                return Err(STALE.into());
            }
            Ok(p)
        })();
        j.detail.clear();
        if stop.stopped() {
            j.state = Paused;
            return Ok(());
        }
        match result {
            Ok(p) => {
                j.sha256 = p.archive_sha256;
                j.id = p.manifest.id;
                j.version = p.manifest.version;
                j.deps = p.manifest.dependencies;
                j.state = if index.profiles[&self.profile].get(&j.id) == Some(&j.sha256) {
                    match store.verified(&j.sha256, &index.packages[&j.sha256]) {
                        Ok(_) => Duplicate,
                        Err(e) => {
                            j.detail = e;
                            Failed
                        }
                    }
                } else {
                    Ready
                };
            }
            Err(e) => {
                j.state = if e == STALE {
                    Changed
                } else if !j.path.is_file() {
                    Missing
                } else {
                    Damaged
                };
                j.detail = e.chars().take(900).collect();
            }
        }
        Ok(())
    }
    pub(super) fn validate(&self, key: &str, path: &Path, source: &Source) -> Result<()> {
        let j = &self.jobs[self.at(key)?];
        if j.state != Ready
            || j.path != path
            || source.sha != j.sha256
            || j.stamp != Some(stamp(path)?)
        {
            return Err(STALE.into());
        }
        Ok(())
    }
    pub(super) fn committing(&mut self, store: &Store, key: &str) -> Result<()> {
        let i = self.at(key)?;
        self.jobs[i].state = Committing;
        self.save(store)
    }
    // Process a compatible queued provider before its consumer. Preserve
    // order for independent jobs and let the normal resolver explain cycles.
    fn next(&self, index: &Index) -> Option<&str> {
        let active = &index.profiles[&self.profile];
        let mut ready = self.jobs.iter().filter(|j| j.state == Ready);
        let first = ready.clone().next()?;
        let next = ready.find(|j| {
            j.deps.iter().all(|dep| {
                let matches = |v: &str| version_matches(v, &dep.version).unwrap_or(false);
                active
                    .get(&dep.id)
                    .is_some_and(|h| matches(&index.packages[h].manifest.version))
                    || !self
                        .jobs
                        .iter()
                        .any(|p| p.state == Ready && p.id == dep.id && matches(&p.version))
            })
        });
        Some(&next.unwrap_or(first).key)
    }
}

pub(super) fn run(
    store: &Store,
    index: &Index,
    profile: &str,
    items: &[OsString],
    stop: &Stop,
) -> Result<Value> {
    let mut q = Queue::load(store, index, profile)?;
    let args = items
        .iter()
        .map(|x| x.to_str().ok_or_else(|| USAGE.to_owned()))
        .collect::<Result<Vec<_>>>()?;
    let mut dirty = true;
    match args.as_slice() {
        ["list"] => dirty = false,
        ["add", paths @ ..] if !paths.is_empty() => {
            for source in paths {
                let path = transaction::plain(Path::new(source))?;
                if !valid_path(&path) {
                    return Err("Expected .svsmod / Выберите .svsmod".into());
                }
                let mut key = transaction::id();
                while q.jobs.iter().any(|j| j.key == key) {
                    key = transaction::id();
                }
                q.jobs.push(Job {
                    key,
                    stamp: stamp(&path).ok(),
                    path,
                    state: Pending,
                    id: String::new(),
                    version: String::new(),
                    sha256: String::new(),
                    deps: vec![],
                    detail: String::new(),
                });
            }
        }
        ["clear"] => q.jobs.retain(|j| !matches!(j.state, Done | Duplicate)),
        ["check", key] => {
            let i = q.at(key)?;
            q.check(store, index, i, stop)?;
        }
        ["remove", key] => {
            let i = q.at(key)?;
            q.jobs.remove(i);
        }
        ["retry", key] | ["pause", key] | ["fail", key, _] => {
            let i = q.at(key)?;
            let job = &mut q.jobs[i];
            if job.state != Done && job.state != Duplicate {
                job.detail.clear();
                job.state = match args[0] {
                    "retry" => Pending,
                    "pause" => Paused,
                    _ => {
                        job.detail = args[2].chars().take(900).collect();
                        Failed
                    }
                };
            }
        }
        _ => return Err(USAGE.into()),
    }
    // A previous row may have just installed a byte-identical archive.
    for j in &mut q.jobs {
        if j.state == Ready && index.profiles[profile].get(&j.id) == Some(&j.sha256) {
            j.state = Duplicate;
            dirty = true;
        }
    }
    if dirty {
        q.save(store)?;
    }
    Ok(json!({"profile":profile,"jobs":q.jobs,"next":q.next(index)}))
}
