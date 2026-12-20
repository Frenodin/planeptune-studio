"""Read-only PC Re;Birth adapter. The Rust reader owns all archive parsing."""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor

APP_IDS = ("282900", "351710", "353270", "460120", "571530")
ARC_BASE = 1 << 16
CPK_BASE = 2*ARC_BASE


@dataclass(frozen=True)
class Record:
    archive: str
    index: int
    name: str
    stored: int
    size: int
    offset: int

    @property
    def dlc(self):
        return self.archive.split("/", 1)[0].lower() in {"dlc", "dlc_en", "dlc_jp", "dlc_cn"}


class Install:
    def __init__(self, cli, root, *, check_cpk=False):
        self.cli = Path(cli).resolve(strict=True)
        self.root = Path(root).resolve(strict=True)
        self.app = (self.root / "Steam_appid.txt").read_text(encoding="utf-8-sig").strip()
        self.game = APP_IDS.index(self.app) + 1
        self.entries = defaultdict(list)
        self.tables = {}
        self.arc_members = {}
        self.cpk_members = {}
        self.cpk = {}
        self.pac_only = set()
        base = "CONTENTS" if self.app=="460120" else "data"
        required = "CONTENTS/GAME00000.pac" if self.app=="460120" else "data/GAME200000.pac"
        addons = ("DLC_EN","DLC_JP","DLC_CN") if self.app=="571530" else ("DLC",)
        for folder in (base, *addons):
            parent = self.root / folder
            for path,index_data in self.index_archives(sorted(parent.rglob("*.pac"))):
                key = path.relative_to(self.root).as_posix()
                if not path.stem[-5:].isdigit():
                    raise ValueError(key)
                part = int(path.stem[-5:])
                records = []
                nested = []
                cpk = []
                for line in index_data.decode("utf8").splitlines():
                    i, name, stored, length, pos = line.split("\t")
                    r = Record(key, int(i), name, int(stored), int(length), int(pos))
                    self.entries[name.casefold()].append(r)
                    if r.index >= CPK_BASE:
                        if self.game not in (1,5) or not r.dlc or r.index != CPK_BASE+len(cpk):
                            raise ValueError(f"Unexpected CPK index {r.index}")
                        if r.index >= CPK_BASE+65536 or not r.name.partition("/")[0].endswith(".cpk"):
                            raise ValueError(f"CPK member {r.index}")
                        cpk.append(r)
                    elif r.index >= ARC_BASE:
                        if self.game!=4 or not r.dlc or not ARC_BASE<r.index<2*ARC_BASE:
                            raise ValueError(f"Unexpected ARC index {r.index}")
                        nested.append(r)
                    else:
                        records.append(r)
                if nested:
                    self.arc_members[key] = nested
                if cpk:
                    self.cpk_members[key] = cpk
                with path.open("rb") as stream:
                    digest = sha256(stream.read(records[0].offset)).hexdigest()
                self.tables[key] = dict(entries=len(records), headerAndTableSha256=digest, bytes=path.stat().st_size)
                if check_cpk:
                    companion = path.with_name(path.stem[:-5] + ".cpk")
                    if companion not in self.cpk:
                        lookup = {}
                        for line in self.run("cpk", companion).decode("utf8").splitlines():
                            p, i, name = line.split("\t")
                            token = (int(p), int(i))
                            if token in lookup:
                                raise ValueError(f"duplicate CPK key {token}")
                            lookup[token] = name
                        self.cpk[companion] = lookup
                    # SHG ships two extra GAME2 packs outside the PC CPK directory.
                    # Keep them searchable but never substitute them for indexed files.
                    if (self.app=="571530" and key in ("data/GAME200001.pac","data/GAME200002.pac")
                            and not any(p==part for p,_ in self.cpk[companion])):
                        self.pac_only.add(key)
                        continue
                    for r in records:
                        if self.cpk[companion].pop((part, r.index), None) != r.name:
                            raise ValueError(f"CPK mismatch {key} {part} {r.index} {r.name}")
        if any(self.cpk.values()) or required not in self.tables:
            raise ValueError("Incomplete DW_PACK installation")

    def index_archives(self,paths):
        # Keep directory order and cap outstanding table buffers.
        with ThreadPoolExecutor(max_workers=4) as pool:
            for start in range(0,len(paths),4):
                batch=paths[start:start+4]
                jobs=[pool.submit(self.run,"index-arc" if self.game in (1,4,5) and
                                  p.relative_to(self.root).parts[0].lower() in
                                  ("dlc","dlc_en","dlc_jp","dlc_cn") else "index",p)
                      for p in batch]
                for path,job in zip(batch,jobs):
                    yield path,job.result()

    def run(self, action, archive, *args):
        path = archive.resolve(strict=True)
        if not path.is_relative_to(self.root):
            raise ValueError("Source outside installation")
        task = subprocess.run([self.cli, "dw-pack", action, path, *map(str, args)],
                              capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if task.returncode:
            raise ValueError(task.stderr.decode("utf8", "replace").strip())
        return task.stdout

    def choose(self, name, archive=None):
        # Base by default. A DLC override is explicit and scoped to one archive.
        matches = [r for r in self.entries.get(name.casefold(), ())
                   if (not r.dlc if archive is None else r.archive == archive)]
        if len(matches) != 1:
            raise ValueError(f"{name}: {len(matches)} matches, select an archive")
        return matches[0]

    def read(self, record):
        r = self.choose(record) if isinstance(record, str) else record
        if r not in self.entries.get(r.name.casefold(), ()):
            raise ValueError("Unknown record")
        path = self.root / r.archive
        table = self.tables[r.archive]
        with path.open("rb") as f:
            if sha256(f.read(20 + table["entries"] * 288)).hexdigest() != table["headerAndTableSha256"]:
                raise ValueError("Source table changed")
        data = self.run("read", path, r.index)
        if len(data) != r.size:
            raise ValueError(f"Decoded length mismatch {r.name}")
        return data

    def read_many(self, records):
        """Stream (record, bytes) in input order without unpacking a PAC to disk."""
        batch = []
        size = 0
        for r in records:
            if not isinstance(r, Record) or r not in self.entries.get(r.name.casefold(), ()):
                raise ValueError("Unknown record")
            if batch and (batch[0].archive != r.archive or len(batch) == 2048
                          or size + r.size > 64 << 20):
                yield from self._read_batch(batch, size)
                batch = []
                size = 0
            batch.append(r)
            size += r.size
        if batch:
            yield from self._read_batch(batch, size)

    def _read_batch(self, batch, size):
        if len(batch) == 1:
            yield batch[0], self.read(batch[0])
            return
        archive = batch[0].archive
        data = self.run("read-many", self.root / archive, self.tables[archive]["headerAndTableSha256"],
                        ",".join(str(r.index) for r in batch))
        if len(data) != size:
            raise ValueError("Decoded batch length mismatch")
        offset = 0
        for r in batch:
            yield r, data[offset:offset + r.size]
            offset += r.size

    def provenance(self, r, data):
        return dict(app=self.app, archive=r.archive, index=r.index, name=r.name,
                    bytes=len(data), sha256=sha256(data).hexdigest(),
                    tableSha256=self.tables[r.archive]["headerAndTableSha256"])
