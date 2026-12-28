"""Read-only PS Vita PCSE00400 inventory. No executable, package or PFS data is opened."""
import json
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from vita_sfo import parse_sfo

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
    return {k: " ".join(str(info[k]).split()) for k in ("TITLE", "TITLE_ID", "CONTENT_ID", "APP_VER", "VERSION")
            if k in info and isinstance(info[k], str)}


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


def catalogue_cpk(path, size, archive):
    from donor_streams import cpk_directory
    with path.open("rb") as stream:
        def read(pos, n):
            data = read_at(stream, pos, n)
            # cpk_directory reads a 16-byte chunk header, then the whole UTF table.
            if n != 16:
                if n < 32 or data[:4] != b"@UTF":
                    raise ValueError("Not an open UTF table")
                rows, strings, binary = struct.unpack_from(">III", data, 8)
                columns, stride, count = struct.unpack_from(">HHI", data, 24)
                if (columns > 256 or count > 150000 or columns * count > 2000000
                        or not 24 <= rows <= rows + stride * count <= strings <= binary <= n - 8):
                    raise ValueError("Invalid UTF bounds")
            return data
        for index, name, offset, stored, decoded in cpk_directory(read, size):
            if index >= 150000 or not name or any(ord(c) < 32 for c in name):
                raise ValueError("CPK member")
            status = kind(name, read(offset, min(16, stored))) if stored == decoded else "packed"
            if name.lower().endswith(".awb") and status == "media":
                status = "file"  # only standalone AWB banks have direct stream offsets
            yield Asset(archive, name, stored, path, status, {"CPK": str(index), "ExtractSize": str(decoded)}, offset)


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
        self.assets = [Asset(TITLE_ID, "sce_sys/param.sfo", sfo.stat().st_size, sfo, "sfo", info)]
        self.assets.extend(self.addons())
        for base in (rom, app / "sce_sys"):
            if not contained(self.root, base) or not base.is_dir():
                continue
            for path in sorted(base.rglob("*")):
                if base != rom and path.suffix.lower() not in IMAGE:
                    continue
                if not contained(self.root, path) or not path.is_file():
                    continue
                name = path.relative_to(app).as_posix()
                size = 0
                try:
                    size = path.stat().st_size
                    with path.open("rb") as f:
                        status = kind(name, f.read(16))
                except OSError:
                    status = "invalid"
                row = Asset(str(Path(name).parent.as_posix()), name, size, path, status, {})
                self.assets.append(row)
                if status in ("unreadable", "invalid"):
                    continue
                try:
                    if path.suffix.lower() == ".cpk":
                        members = list(catalogue_cpk(path, size, name))
                        row.status = "cpk"
                        row.details["TOC"] = str(len(members))
                        self.assets.extend(members)
                    elif path.suffix.lower() == ".awb":
                        from donor_streams import awb
                        with path.open("rb") as f:
                            tracks = list(awb(f, size))
                            row.details["AFS2"] = str(len(tracks))
                            if not any(track_ext(f, start, length) for _, start, length in tracks):
                                row.status = "file"
                except (ValueError, KeyError, TypeError, IndexError, OSError, struct.error, OverflowError):
                    row.status = "invalid"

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
            except (ValueError, OSError):
                yield Asset(directory.name, "sce_sys/param.sfo", 0, path, "invalid", {}, dlc=True)
                continue
            package = directory / (directory.name + ".ifo")
            present = regular(package) and package.is_file() and package.stat().st_size > 0
            info["IFO"] = str(package.stat().st_size) if present else "0"
            yield Asset(directory.name, "sce_sys/param.sfo", path.stat().st_size, path,
                        "sfo" if present else "missing", info, dlc=True)

    def image(self, archive, name, index, level, info, layer):
        from donor_image import decode
        if not 0 <= index < len(self.assets) or layer:
            raise ValueError("Vita image index")
        row = self.assets[index]
        if (row.archive != archive or row.name != name or row.status != "image"
                or row.size > 64 << 20 or not contained(self.root, row.path)):
            raise ValueError("Vita image identity")
        with row.path.open("rb") as f:
            return decode(read_at(f, row.offset, row.size), self.game, name, level=level, info=info)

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
        for i, asset in enumerate(ProducingPerfection(sys.argv[1]).assets):
            print(json.dumps(asset.row(i), ensure_ascii=True))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
