"""Megadimension Neptunia VIIR, Win64. Read Gx GDAT/CSH and selected CL3 members."""
import hashlib
from pathlib import Path
import re
import struct
import sys
import zlib

from virtual_stars import keys

# CSH stores the resource type separately from the path. Large shader packages
# in GDAT 051 are catalogued by range only. They are never decoded or run.
TYPES = {
    0x00b4bd8f:"sskkx", 0x09d0561b:"itom", 0x121783d5:"key", 0x150964aa:"collision",
    0x2e81a70d:"RSS", 0x3a4305ec:"mpk", 0x3ce77fbd:"spk", 0x42ee97bd:"olf",
    0x46342609:"msqp", 0x4755c663:"cms", 0x524a23f3:"vsb", 0x598a8375:"mtsq",
    0x5e12de0d:"mdc", 0x60904c64:"mdlx", 0x6c5d1460:"ffu", 0x6c84982e:"tik",
    0x77df5fd9:"mip", 0x78ee6cef:"csd", 0x78f0c01d:"cl3", 0x78f0cffc:"envelope",
    0x78f0f4ac:"lip", 0x78f0fafc:"mpd", 0x7acf5987:"gbin", 0x7acfb60b:"gstr",
    0x7ed3312c:"RSC", 0x81995c35:"coj", 0x8281a136:"tip", 0x96b393d0:"hfp",
    0xa0b392df:"psb", 0xa327835c:"mik", 0xadd2e39f:"csh", 0xbb2b3502:"mdcx",
    0xc457b87e:"sskk", 0xf724126e:"anm", 0xfa61c1d7:"mdl", 0xfc397bb3:"tex",
}
RAW = {"raw", "lip", "itom", "envelope"}
DATABASE = {0xd70f96a5:"DbItem", 0xf4b732ac:"DbCharaEnemy", 0x7c3f6512:"Profiles",
            0xf5e7ff50:"Accessories", 0x8bb56e67:"DbCharaPlayer", 0x36d543a7:"Maps",
            0xaebf7947:"Music", 0x0f102bb0:"Names", 0x3f23cdcb:"RoomItems",
            0x484f1a64:"RoomProps", 0xdd66a6c5:"Scenarios", 0xc32b5caa:"Dungeons",
            0xdd98325e:"Skills", 0xbda309dc:"Attachments"}
DB = "DATABASE/EN/DbCharaPlayer.gbin"
LIMIT = 64 << 20


def check(ok, what):
    if not ok:
        raise ValueError(f"VIIR · {what}")


def directory(stream, size):
    head = stream.read(8)
    check(len(head) == 8 and head[:4] == b"GDAT", "GDAT")
    count, = struct.unpack_from("<I", head, 4)
    start = 8 + count*8
    check(0 < count <= 65536 and start <= size, "GDAT count")
    entries = stream.read(count*8)
    check(len(entries) == count*8, "GDAT directory")
    rows = []
    for pos, length in struct.iter_unpack("<II", entries):
        check(pos == start and 0 < length <= (128 << 20) and length <= size-pos, "GDAT range")
        rows.append((pos, length))
        start += length
    check(start == size, "GDAT size")
    return rows


def payload(stream, entry, prefix=None):
    """Bound even partial reads. Verify full zlib streams before returning selected resources."""
    pos, length, kind, _, _ = entry
    stream.seek(pos)
    if kind in RAW:
        check(length <= LIMIT, "raw size")
        n = length if prefix is None else min(prefix, length)
        data = stream.read(n)
        check(len(data) == n, "raw truncated")
        return data
    h = stream.read(144)
    tag = {"sskk":b"", "sskkx":b"", "collision":b"", "cl3":b"CL3"}.get(kind, kind.encode("ascii"))
    check(144 < length <= LIMIT and len(h) == 144 and h[:4][::-1].rstrip(b"\0") == tag
          and h[128:132] == b"BILZ", kind)
    total, stored, method = struct.unpack_from(">3I", h, 132)
    check(0 < total <= LIMIT and stored == length-144 and method in (0,7), "BILZ header")
    n = total if prefix is None else min(prefix, total)
    if method == 0:
        data = stream.read(n)
        check(stored == total and len(data) == n, "uncompressed BILZ")
        return data
    partial = n < total
    data = stream.read(min(n+4096, stored) if partial else stored)
    try:
        z = zlib.decompressobj()
        result = z.decompress(data, n if partial else total+1)
        if partial and len(result) < n and len(data) < stored:
            result += z.decompress(stream.read(stored-len(data)), n-len(result))
    except zlib.error as exc:
        raise ValueError("VIIR · BILZ stream") from exc
    check(len(result) == n and (partial or (z.eof and not z.unused_data)), "BILZ size")
    return result


def collection(data, total):
    """Return bounded CL3 directory entries. Duplicate filenames are legal."""
    check(len(data) >= 112 and data[:4] in (b"CL3L", b"CL3B")
          and data[64:80] == b"FILE_COLLECTION\0", "CL3")
    order = "<" if data[3] == ord("L") else ">"
    count, size, base = struct.unpack_from(order+"III", data, 96)
    check(0 < count <= 1024 and 224 <= base <= 4096 and count*560 <= size <= total-base, "CL3 size")
    if len(data) < base+count*560:
        return base+count*560
    rows = []
    for k in range(count):
        off = base+k*560
        raw = data[off:off+512].split(b"\0",1)[0]
        try:
            label = raw.decode("utf8")
        except UnicodeDecodeError:
            label = raw.decode("cp932", "replace")
        label = label.replace("\\", "/").rsplit("/", 1)[-1]
        check(label not in ("", ".", "..") and not re.search(r"[:#\x00-\x1f]", label), "CL3 name")
        start, n = struct.unpack_from(order+"II", data, off+516)
        check(count*560 <= start <= size and n <= size-start, "CL3 member")
        rows.append((label, base+start, n))
    return rows


def child_id(parent, slot):
    return 0x10000000 + parent*1024 + slot


class VIIR:
    game = 21
    app = "VIIR"

    def __init__(self, root, reader=None):
        base = Path(root).resolve(strict=True)
        self.root = (base/"resource").resolve(strict=True)
        check(self.root.is_relative_to(base), "resource")
        self.reader = reader
        self.sources, self.tables, self.labels, self.lookup = {}, {}, {}, {}
        self.archives, self.starts, self.counts = {}, {}, {}
        self.registered, self.groups = set(), {}
        self.members = {}
        total = 0
        for folder in ("masterWin64", "DLC"):
            for file in sorted((self.root/folder).glob("GxArchivedFile???.dat")):
                if not re.fullmatch(r"GxArchivedFile[0-9]{3}", file.stem):
                    continue
                i = int(file.stem[-3:])
                check(i not in self.archives, "GDAT duplicate")
                name = file.relative_to(self.root).as_posix()
                self.archives[i] = name
                with self.path(name).open("rb") as f:
                    header = f.read(8)
                check(len(header) == 8 and header[:4] == b"GDAT", name)
                count, = struct.unpack_from("<I", header, 4)
                check(0 < count <= 65536, name)
                self.starts[i], self.counts[i] = total, count
                total += count
        check(total <= 1500000 and {51,55,56,57,63} <= self.archives.keys(), "masterWin64")
        self.count = total
        check(self.find(63, "gbin", 0x8bb56e67) is not None, DB)

    def path(self, rel):
        path = (self.root/rel).resolve(strict=True)
        check(path.is_relative_to(self.root) and path.is_file(), rel)
        return path

    def table(self, i):
        if i not in self.tables:
            name = self.archives[i]
            p = self.path(name)
            with p.open("rb") as f:
                spans = directory(f, p.stat().st_size)
            check(len(spans) == self.counts[i], "changed GDAT")
            label = name[:-7].replace("GxArchivedFile", "GxArchivedTable")+f"{i:03}.csh"
            table = self.path(label)
            check(table.stat().st_size <= 4 << 20, "CSH size")
            data = table.read_bytes()
            pairs = keys(data, len(spans))
            rows, mapping = [], {}
            for j, ((pos, length), (key, fmt)) in enumerate(zip(spans, pairs)):
                kind = TYPES.get(fmt, "raw")
                rows.append((pos, length, kind, key, fmt))
                token = kind, key
                mapping[token] = None if token in mapping else j
            self.sources[label] = dict(archive=label, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            self.tables[i] = (name, rows)
            self.lookup[i] = mapping
        return self.tables[i]

    def find(self, i, kind, key):
        self.table(i)
        return self.lookup[i].get((kind, key))

    def entry(self, i, j):
        name, rows = self.table(i)
        check(0 <= j < len(rows), "GDAT ID")
        return name, rows[j]

    def read(self, i, j, kind=None):
        name, row = self.entry(i, j)
        pos, n, typ, address, fmt = row
        check(kind is None or kind == typ, typ)
        with self.path(name).open("rb") as f:
            data = payload(f, row)
        self.sources[i,j] = dict(archive=name, index=j, offset=pos, bytes=n, size=len(data),
            path=self.label(i,j), csh=f"{address:08x}:{fmt:08x}", sha256=hashlib.sha256(data).hexdigest())
        return data

    def peek(self, i, j, size):
        name, row = self.entry(i,j)
        check(1 <= size <= 1 << 20, "prefix")
        with self.path(name).open("rb") as f:
            return payload(f, row, size)

    def folder(self, i, j, stream=None):
        if (i,j) not in self.members:
            name, row = self.entry(i,j)
            check(row[2] == "cl3", "CL3 ID")
            if stream is None:
                with self.path(name).open("rb") as f:
                    return self.folder(i,j,f)
            stream.seek(row[0]+132)
            total, = struct.unpack(">I", stream.read(4))
            head = payload(stream, row, 2048)
            children = collection(head,total)
            if isinstance(children,int):
                children = collection(payload(stream,row,children),total)
            check(isinstance(children,list), "CL3 directory")
            self.members[i,j] = children
        return self.members[i,j]

    def child(self, i, j, k):
        names = self.folder(i,j)
        check(0 <= k < len(names), "CL3 ID")
        label, start, n = names[k]
        blob = self.read(i,j,"cl3")
        check(collection(blob,len(blob))[k] == (label,start,n), "CL3 changed")
        return blob[start:start+n]

    def register(self, i):
        if i not in self.registered:
            from viir_names import register
            register(self,i)
            self.registered.add(i)

    def label(self, i, j):
        _, row = self.entry(i,j)
        _, _, kind, address, fmt = row
        if i == 63 and kind == "gbin" and address in DATABASE:
            return "DATABASE/EN/"+DATABASE[address]+".gbin"
        if (i,j) in self.labels:
            return self.labels[i,j]
        stem = f"{address:08x}-{fmt:08x}"
        prefix = ("MOTION/" if kind in ("mpk","mip","mtsq","msqp","mik","tip","tik") else
                  "FACIAL/" if kind in ("anm","lip","envelope") else
                  "DATABASE/" if kind in ("gbin","gstr") else "")
        return prefix+stem+"."+kind

    def name(self,i,j,k=None):
        if k is None:
            return f"{i:03}/{self.label(i,j)}#{j}"
        child = self.folder(i,j)[k][0]
        return f"{i:03}/CL3/{j:05}/{k:03}/{child}#{j}"

    def resolve(self, archive, name, index, kinds):
        match = re.fullmatch(r"([0-9]{3})/(?:CL3/\d{5}/(\d{3,4})/)?[^#]+#(0|[1-9]\d*)",name)
        check(match, "catalogue name")
        i, j = int(match[1]), int(match[3])
        actual, row = self.entry(i,j)
        check(actual == archive and row[2] in kinds, "catalogue archive / type")
        base = self.starts[i]+j
        if match[2] is not None:
            k = int(match[2])
            check(row[2] == "cl3" and child_id(base,k) == index and k < len(self.folder(i,j))
                  and self.name(i,j,k) == name, "CL3 identity")
            return i,j,k
        check(index == base, "GDAT index")
        self.register(i)
        if row[2]=="mtsq":
            from gx_sequences import old_name
            if old_name(self,i,j)==name:
                return i,j,None
        check(self.name(i,j) == name, "GDAT identity")
        return i,j,None

    def index(self):
        for i in self.archives:
            name, rows = self.table(i)
            dlc = int(name.startswith("DLC/"))
            self.register(i)
            with self.path(name).open("rb") as f:
                for j,(pos,n,kind,_,_) in enumerate(rows):
                    idx = self.starts[i]+j
                    yield idx,self.name(i,j),name,n,pos,dlc
                    if kind == "cl3":
                        for k,(label,_,length) in enumerate(self.folder(i,j,f)):
                            if label.lower().endswith(".tid") and length:
                                yield child_id(idx,k),self.name(i,j,k),name,length,pos,dlc
        final = self.root/"finalizedWin64"
        loose = sorted(p for p in final.rglob("*") if p.suffix.lower() in (".usm",".xwb",".xsb",".xgs"))
        for idx,file in enumerate(loose,self.count):
            rel = file.relative_to(self.root).as_posix()
            check(not re.search(r"[\x00-\x1f]",rel), "media path")
            yield idx,rel,rel,self.path(rel).stat().st_size,0,0

    def characters(self):
        return characters(self)

    def person_profile(self,person,pictures=True):
        return person_profile(self,person,pictures)

    def profile(self,portraits=True):
        return self.person_profile(1,portraits)


def characters(source):
    from viir_people import characters as players
    return players(source)


def person_profile(source,person,pictures=True):
    from viir_people import person_profile as profile
    return profile(source,person,pictures)


def enemy_models(source):
    from viir_people import enemies
    return enemies(source)


def metadata(source):
    return [dict(kind="enemyId",id=i) for i in sorted(enemy_models(source))]


def slots(source,archive,name,index):
    from viir_mesh import slots as surface_slots
    return surface_slots(source,archive,name,index)


def image(source,archive,name,index,level=0,info=None):
    from viir_image import texture,tid
    i,j,k = source.resolve(archive,name,index,("tex","cl3"))
    if k is not None:
        check(source.folder(i,j)[k][0].lower().endswith(".tid"), "TID")
        return tid(source.child(i,j,k),level=level,info=info)
    return texture(source.read(i,j,"tex"),level=level,info=info)


if __name__ == "__main__":
    for row in VIIR(*sys.argv[1:]).index():
        print(*row,sep="\t")
