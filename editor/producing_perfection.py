"""Read-only PS Vita PCSE00400 inventory. No executable, package or PFS data is opened."""
import json
import re
import struct
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from vita_sfo import parse_sfo
import vita_cpk
import vita_tamsoft
import vita_catalog
import vita_bindings
import vita_gxt
import tamsoft_assets

FORMAT_ERRORS = (ValueError, KeyError, TypeError, IndexError, struct.error, OverflowError)

TITLE_ID = "PCSE00400"
CONTENT_PREFIX = "UP1063-PCSE00400_00-"
IMAGE = {".png": b"\x89PNG\r\n\x1a\n", ".dds": b"DDS ", ".jpg": b"\xff\xd8\xff", ".bmp": b"BM"}
MEDIA = {".usm": b"CRID", ".acb": b"@UTF", ".awb": b"AFS2", ".wav": b"RIFF",
         ".ogg": b"OggS", ".adx": b"\x80\x00", ".hca": b"HCA\0"}
MAGIC = {**IMAGE, **MEDIA, ".cpk": b"CPK ", ".gxt": b"GXT\0", ".acf": b"@UTF"}


def regular(path):
    return not path.is_symlink() and not getattr(path, "is_junction", lambda: False)()


def contained(root, path):
    return path.is_relative_to(root) and all(regular(p) for p in (path, *path.parents) if p.is_relative_to(root))


def metadata(root, directory, dlc=False):
    path = directory / "sce_sys" / "param.sfo"
    if not contained(root, path) or not path.is_file() or path.stat().st_size > 1 << 20:
        raise ValueError("PCSE00400: missing or invalid sce_sys/param.sfo")
    info = parse_sfo(path.read_bytes())
    expected = CONTENT_PREFIX + (directory.name if dlc else "KAMIJIGENIDOLNEP")
    if (info.get("TITLE_ID") != TITLE_ID or info.get("CONTENT_ID") != expected
            or info.get("CATEGORY") != ("ac" if dlc else "gd")):
        raise ValueError("Expected Producing Perfection (PS Vita, PCSE00400)")
    return {k: " ".join(str(v).split())[:512] for k, v in info.items()
            if isinstance(v, (int, str)) and re.fullmatch(r"[A-Z0-9_]{1,48}", k)}


@dataclass
class Asset:
    archive: str
    name: str
    size: int
    path: Path
    status: str
    details: dict
    offset: int = 0
    dlc: bool = False
    ids: tuple = ()
    packed: tuple = ()
    slots: tuple = ()
    bindings: dict = None

    def row(self, index):
        return [index, self.name, self.archive, self.size, self.offset, int(self.dlc), self.status, self.details]


def read_at(stream, offset, size):
    stream.seek(offset)
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("Truncated Vita asset")
    return data


def kind(name, head):
    ext = Path(name).suffix.lower()
    if ext not in MAGIC:
        return "file"
    if not head.startswith(MAGIC[ext]):
        return "unreadable"
    if ext == ".wav" and head[8:12] != b"WAVE":
        return "invalid"
    if len(head) < 16:
        return "invalid"
    if ext in IMAGE:
        return "image"
    if ext in MEDIA:
        return "media"
    return "file"


def track_ext(stream, start, size):
    header = read_at(stream, start, min(4, size))
    return ".hca" if header == b"HCA\0" else ".adx" if header.startswith(b"\x80\0") else None


def inferred(head, size=None):
    if tamsoft_assets.bank_header(head, len(head) if size is None else size):
        return ".lds"
    for suffix in (".png", ".dds", ".jpg", ".gxt", ".awb", ".usm"):
        if head.startswith(MAGIC[suffix]):
            return suffix
    return ""


def safe_files(base):
    for entry in sorted(base.iterdir()):
        if regular(entry):
            if entry.is_dir():
                yield from safe_files(entry)
            elif entry.is_file():
                yield entry


class ProducingPerfection:
    game = 22

    def __init__(self, folder):
        selected = Path(folder).resolve(strict=True)
        if selected.name == TITLE_ID and selected.parent.name.lower() == "app":
            self.root = selected.parent.parent
        elif selected.name.lower() == "app" and (selected / TITLE_ID).is_dir():
            self.root = selected.parent
        else:
            self.root = selected
        app = self.root / "app" / TITLE_ID
        if not app.is_dir() and self.root.name == TITLE_ID:
            app = self.root
        self.app = app
        info = metadata(self.root, app)
        rom = app / "romdata"
        if not contained(self.root, rom) or not rom.is_dir():
            raise ValueError("PCSE00400/romdata")
        sfo = app / "sce_sys/param.sfo"
        pfs = app / "sce_pfs"
        self.pfs = contained(self.root, pfs) and all(regular(pfs / name) and (pfs / name).is_file()
                                                    for name in ("files.db", "unicv.db"))
        info["PFS"] = "1" if self.pfs else "0"
        self.budget = 512 << 20
        self.assets = [Asset(TITLE_ID, "sce_sys/param.sfo", sfo.stat().st_size, sfo, "sfo", info)]
        self.assets.extend(self.addons())
        for base in (rom, app / "sce_sys"):
            if not contained(self.root, base) or not base.is_dir():
                continue
            for path in safe_files(base):
                if base != rom and path.suffix.lower() not in IMAGE:
                    continue
                if not contained(self.root, path) or not path.is_file():
                    continue
                name = path.relative_to(app).as_posix()
                row = Asset(Path(name).parent.as_posix(), name, 0, path, "file", {})
                self.assets.append(row)
                try:
                    row.size = path.stat().st_size
                    with path.open("rb") as stream:
                        self.inspect(row, stream.read(16))
                except OSError:
                    row.status = "io"
        vita_tamsoft.link(self.assets)
        vita_catalog.catalogue(self.assets)
        vita_bindings.prepare(self.assets)

    def selected(self, archive, name, index):
        if not 0 <= index < len(self.assets):
            raise ValueError("Vita index")
        row = self.assets[index]
        if (row.archive != archive or row.name != name or not contained(self.root, row.path)):
            raise ValueError("Vita identity")
        return row

    def payload(self, row):
        if not contained(self.root, row.path) or row.size > vita_cpk.LIMIT:
            raise ValueError("Vita member bounds")
        with row.path.open("rb") as stream:
            if row.packed:
                pos, stored, length, inner = row.packed
                raw = vita_cpk.decompress(read_at(stream, pos, stored), length)
                if inner+row.size > len(raw):
                    raise ValueError("Vita CAT member")
                return raw[inner:inner+row.size]
            return read_at(stream, row.offset, row.size)

    def reserve(self, size):
        if size > vita_cpk.LIMIT or size > self.budget:
            return False
        self.budget -= size
        return True

    def inspect(self, row, head, raw=None):
        ext = Path(row.name).suffix.lower()
        bank = ext in (".gxt", ".lds") and tamsoft_assets.bank_header(head, row.size)
        row.status = "file" if bank else kind(row.name, head)
        if not row.size:
            row.status = "empty"
            return
        if row.status in ("unreadable", "invalid"):
            return
        try:
            if ext == ".cpk" and not row.offset:
                with row.path.open("rb") as stream:
                    members = list(vita_cpk.directory(stream, row.size))
                    if not members or len(self.assets)+len(members)>200000:
                        raise ValueError("CPK member count")
                    row.status = "cpk"
                    row.details[members[0][0]] = str(len(members))
                    for member in members:
                        self.member(row, stream, member)
                return
            if ext == ".awb":
                if row.offset:
                    row.status = "file"
                    return
                from donor_streams import awb
                with row.path.open("rb") as stream:
                    tracks = list(awb(stream, row.size))
                    row.details["AFS2"] = str(len(tracks))
                    if not any(track_ext(stream, pos, n) for _, pos, n in tracks):
                        row.status = "file"
                return
            if row.status == "media":
                if row.packed:
                    row.status = "unsupported"
                return
            if not bank and ext not in (".fnm", ".ifo", ".cat", ".gxt") and ext not in IMAGE and head[:4] not in (
                    b"tmd0", b"tmo0", b"tmo1"):
                return
            if raw is None:
                if not self.reserve(row.size):
                    row.status = "limit"
                    return
                raw = self.payload(row)
            if ext == ".cat":
                members = vita_tamsoft.cat(raw)
                if not members:
                    row.details["CAT"] = "0"
                    return
                labels = vita_tamsoft.cat_labels(raw, members)
                if len(self.assets)+len(members)>200000:
                    raise ValueError("CAT size")
                row.status = "cat"
                row.details["CAT"] = str(len(members))
                for tag, slot, pos, length in members:
                    part = raw[pos:pos+length]
                    name = f"{row.name}/{tag}#{slot}" + inferred(part)
                    packed = (*row.packed[:3], pos) if row.packed else ()
                    child = Asset(row.archive, name, length, row.path, "file",
                                  {"CAT":f"{tag}/{slot}", **({"CRILAYLA":str(packed[1])} if packed else {})},
                                  row.offset+pos, packed=packed)
                    if (tag, slot) in labels and labels[tag, slot][0]:
                        child.details["CAT name"] = labels[tag, slot][0]
                    self.assets.append(child)
                    self.inspect(child, part[:16], part)
            elif bank:
                row.details.update(tamsoft_assets.bank_info(raw))
                row.status = "image"
            elif ext == ".gxt":
                row.details.update({k:str(v) for k,v in vita_gxt.probe(raw).items()})
                row.status = "image"
            elif ext in IMAGE:
                from donor_image import decode
                from PIL import Image
                try:
                    img = decode(raw, self.game, row.name, info={})
                    row.details.update(width=str(img.width), height=str(img.height))
                except (Image.DecompressionBombError, SyntaxError, NotImplementedError, OSError):
                    row.status = "invalid"
            else:
                vita_tamsoft.inspect(row, raw)
        except vita_gxt.UnsupportedGXT:
            row.status = "unsupported"
        except OSError:
            row.status = "io"
        except FORMAT_ERRORS:
            row.status = "unsupported" if ext in (".fnm", ".ifo", ".cat") else "invalid"

    def member(self, parent, stream, member):
        table, ident, name, pos, stored, size = member
        if len(self.assets) >= 200000:
            parent.status = "limit"
            return
        row = Asset(parent.name, name, stored, parent.path, "packed",
                    {"CPK":str(ident), "ExtractSize":str(size)}, pos)
        self.assets.append(row)
        try:
            head = read_at(stream, pos, min(stored, 16))
            raw = None
            if size != stored:
                if not head.startswith(b"CRILAYLA"):
                    return
                if stored > vita_cpk.LIMIT or not self.reserve(size):
                    row.status = "limit"
                    return
                raw = vita_cpk.decompress(read_at(stream, pos, stored), size)
                row.details["CRILAYLA"] = str(stored)
                row.size, row.packed = size, (pos, stored, size, 0)
                head = raw[:16]
            if table == "ITOC":
                row.name += inferred(head, row.size)
            self.inspect(row, head, raw)
        except OSError:
            row.status = "io"
        except FORMAT_ERRORS:
            row.status = "invalid"

    def companion(self, row):
        path = row.path.parent.parent / (row.archive + ".ifo")
        if not row.dlc or not contained(self.root, path) or path.stat().st_size > 2 << 20:
            raise ValueError("Vita IFO bounds")
        return path.read_bytes()

    def addons(self):
        base = self.root / "addcont" / TITLE_ID
        if not contained(self.root, base) or not base.is_dir():
            return
        for directory in sorted(base.iterdir()):
            if (not regular(directory) or not directory.is_dir()
                    or not re.fullmatch(r"NEPP(?:COS|OBJ)\d{9}", directory.name)):
                continue
            path = directory / "sce_sys/param.sfo"
            try:
                info = metadata(self.root, directory, True)
            except (ValueError, OSError) as exc:
                status = "io" if isinstance(exc, OSError) else "invalid"
                yield Asset(directory.name, "sce_sys/param.sfo", 0, path, status, {}, dlc=True)
                continue
            package = directory / (directory.name + ".ifo")
            row = Asset(directory.name, "sce_sys/param.sfo", path.stat().st_size, path, "sfo", info, dlc=True)
            try:
                size = package.stat().st_size if regular(package) and package.is_file() else 0
                info["IFO"] = str(size)
                if not size:
                    row.status = "missing"
                else:
                    info["IFO rows"] = str(len(vita_tamsoft.table(self.companion(row), ".ifo")))
            except FORMAT_ERRORS:
                info["IFO status"] = "unsupported"
            except OSError:
                info["IFO status"] = "io"
            yield row

    def report(self):
        counts = Counter(r.status for r in self.assets)
        return dict(title=TITLE_ID, pfs_metadata=self.pfs, total=len(self.assets),
                    statuses=dict(counts), preview_candidates=counts["image"]+counts["media"]+counts["model"]+counts["motion"],
                    dlc=sum(r.dlc for r in self.assets), linked_clips=sum("Rig" in r.details for r in self.assets),
                    audio_pairs=sum("Peer" in r.details for r in self.assets)//2,
                    groups=dict(Counter(g for r in self.assets for g in r.details["Groups"].split())),
                    entries=[dict(index=i, archive=r.archive, name=r.name, size=r.size,
                                  status=r.status, details=r.details) for i,r in enumerate(self.assets)])

    def image(self, archive, name, index, level, info, layer):
        from donor_image import decode
        row = self.selected(archive, name, index)
        if row.status != "image":
            raise ValueError("Vita image identity")
        raw = self.payload(row)
        if row.details.get("Layout") == "DDS bank":
            return tamsoft_assets.bank_image(raw, level, info, layer)
        if name.lower().endswith(".gxt"):
            return vita_gxt.decode(raw, level=level, info=info, layer=layer)
        if layer:
            raise ValueError("Vita layer")
        return decode(raw, self.game, name, level=level, info=info)

    def media(self, only=None):
        from donor_streams import Entry, awb
        for index, row in enumerate(self.assets):
            if row.status != "media" or not contained(self.root, row.path):
                continue
            key = row.name if not row.offset else row.archive
            if only is not None and key != only:
                continue
            if row.name.lower().endswith(".awb"):
                if row.offset:
                    continue
                with row.path.open("rb") as f:
                    for code, start, size in awb(f, row.size):
                        ext = track_ext(f, start, size)
                        if ext:
                            yield Entry(key, f"{Path(key).stem}/{code}{ext}", code, size, row.path, start)
            else:
                yield Entry(key, row.name, index, row.size, row.path, row.offset)


if __name__ == "__main__":
    try:
        source = ProducingPerfection(sys.argv[1])
        args = sys.argv[2:]
        if "--history" in args:
            vita_catalog.remember(source, args[args.index("--history")+1])
        if "--check" in args or "--compare" in args:
            report = source.report()
            if "--compare" in args:
                before = json.loads(Path(args[args.index("--compare")+1]).read_text(encoding="utf-8-sig"))
                report["changes"] = vita_catalog.compare(before, report)
            print(json.dumps(report))
            raise SystemExit
        for i, asset in enumerate(source.assets):
            print(json.dumps(asset.row(i), ensure_ascii=True))
    except (OSError, ValueError, IndexError, KeyError, TypeError) as error:
        sys.exit(str(error))
