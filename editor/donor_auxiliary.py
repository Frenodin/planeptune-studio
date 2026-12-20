"""Indexed auxiliary resources in the PC PAC and PS3 CPK releases."""
from collections import namedtuple
import re

from donor_gbin import require
from donor_structured import fields, record


_PC = (1, 2, 3, 4, 5)
_PS3 = (15, 16, 17)
_DAT = ("sehashindex.dat", "sehashlist.dat", "wavnamelist.dat")
_Entry = namedtuple("_Entry", "name index size stored offset token")


def _key(game, name):
    if game in _PS3:
        name, mark, number = name.rpartition("#")
        if not mark or not re.fullmatch(r"[0-9]{1,10}", number):
            return ""
    if not name or "#" in name or "@" in name or "\\" in name or ":" in name or any(
            part in ("", ".", "..") for part in name.split("/")):
        return ""
    return name.casefold()


def is_thumb(game, name):
    return game in (2, 15) and _key(game, name).rsplit("/", 1)[-1] == "thumbs.db"


def supported(game, name, size):
    path = _key(game, name)
    if not path or game not in _PC+_PS3:
        return False
    if size == 0:
        return (path.endswith(".ism2") or
                game == 4 and path.endswith(".tmp") or
                game == 5 and path.startswith("model/dungeon/object/gimmick/") and "." not in path.rsplit("/", 1)[1])
    return 0 < size <= 4 << 20 and (
        game in _PC+(17,) and path in _DAT or is_thumb(game, name) or
        game == 1 and path.startswith(("custom_shader/", "sw_custom_shader/")) and path.endswith(".cg") or
        game in (1, 5) and bool(re.fullmatch(r"dl[0-9]{2}\.cpkproj", path)) or
        game in (2, 3) and bool(re.fullmatch(r"event/script/[0-9]+/eventbattle\.h", path)))


class Directory:
    """Names are looked up only in the inspected archive, including language variants."""
    def __init__(self, source, archive):
        self.source = source
        self.archive = archive
        self.game = source.game
        if self.game in _PS3:
            matches = [k for k, path in source.archives.items() if path.name == archive]
            require(len(matches) == 1, "Auxiliary CPK archive")
            self.arc = matches[0]
            cache = getattr(source, "_auxiliary_tables", None)
            if cache is None:
                cache = source._auxiliary_tables = {}
            if self.arc not in cache:
                entries = {}
                for path, (number, i, offset, stored, size) in source.table(self.arc).items():
                    key = path.casefold()
                    entry = _Entry(f"{path}#{number}", i, size, stored, offset, path)
                    entries[key] = entry if key not in entries else None
                cache[self.arc] = entries
            self.entries = cache[self.arc]
        else:
            require(self.game in _PC, "Auxiliary game")

    def get(self, path):
        if self.game in _PS3:
            return self.entries.get(path.casefold())
        matches = [r for r in self.source.entries.get(path.casefold(), ()) if r.archive == self.archive]
        if len(matches) == 1:
            item, = matches
            return _Entry(item.name, item.index, item.size, item.stored, item.offset, item)

    def select(self, name, index):
        item = self.get(_key(self.game, name))
        require(item and (item.name, item.index) == (name, index), "Auxiliary entry identity")
        return item

    def read(self, item, limit=4 << 20):
        require(item and 0 < item.size <= limit, "Auxiliary file size")
        raw = self.source.read(item.token) if self.game in _PC else self.source.read(self.arc, item.token)
        require(len(raw) == item.size, "Auxiliary decoded size")
        return raw


def matches(source, archive, name, index):
    """Dispatch when the caller has the catalog ID but no decoded size."""
    if not (supported(source.game, name, 0) or supported(source.game, name, 1)):
        return False
    item = Directory(source, archive).select(name, index)
    return supported(source.game, name, item.size)


def _empty(directory, item, path):
    data = dict(file=item.name, index=item.index, bytes=item.size, storedBytes=item.stored,
                archive=directory.archive, archiveOffset=item.offset)
    peer = None
    if path.endswith(("_l.ism2", "_r.ism2")):
        peer = path[:-6]+("r" if path[-6] == "l" else "l")+".ism2"
    elif re.search(r"/[lr]_foot_[0-9]+\.ism2$", path):
        folder, leaf = path.rsplit("/", 1)
        peer = folder+"/"+("r" if leaf[0] == "l" else "l")+leaf[1:]
    elif re.search(r"/model\[[0-9]+\]\.tmp$", path):
        peer = path.rsplit("/", 1)[0]+"/model.ism2"
    target = directory.get(peer) if peer else None
    if target:
        data.update(sibling=target.name, siblingIndex=target.index, siblingBytes=target.size)
    yield record(item.index, "EMPTY", 0, f"{item.name}   ·   0 B", fields(data), target.name if target else None)


def _script(directory, item, path):
    raw = directory.read(item, 1 << 20)
    shader = path.endswith(".cg")
    codec = "utf-8" if shader else "cp932"
    bom = 3 if raw.startswith(b"\xef\xbb\xbf") and shader else 0
    lines = raw[bom:].splitlines(keepends=True)
    require(0 < len(lines) < 49000 and b"\0" not in raw, "Source text")
    if shader:
        other = path.removeprefix("sw_") if path.startswith("sw_") else "sw_"+path
    else:
        other = path.rsplit("/", 1)[0]+"/main.cl3"
    partner = directory.get(other)
    summary = dict(file=item.name, encoding=codec, bomBytes=bom, lines=len(lines), bytes=len(raw))
    if partner:
        summary.update(sibling=partner.name, siblingIndex=partner.index)
    kind = "CG" if shader else "EVENT_H"
    yield record("H", kind, 0, item.name, fields(summary), partner.name if partner else None)
    offset = bom
    for number, line in enumerate(lines, 1):
        text = line.rstrip(b"\r\n").decode(codec)
        require(len(text) <= 16384, "Source line length")
        details = dict(line=number, text=text)
        declaration = re.fullmatch(r"\s*int\s+([a-zA-Z_]\w*)\s*=\s*(-?[0-9]{1,10})\s*;\s*(?://(.*))?", text)
        if declaration:
            details.update(symbol=declaration[1], value=int(declaration[2]))
        yield record(number, kind+"_LINE", offset, text, fields(details))
        offset += len(line)


def data_rows(source, archive, name, index):
    directory = Directory(source, archive)
    item = directory.select(name, index)
    require(supported(source.game, name, item.size), "Auxiliary resource")
    path = _key(source.game, name)
    if not item.size:
        return _empty(directory, item, path)
    if path in _DAT:
        from donor_auxiliary_sound import rows
        return rows(directory, path)
    if path.endswith(".cpkproj"):
        from donor_auxiliary_project import rows
        return rows(directory, item, path)
    if is_thumb(source.game, name):
        from donor_auxiliary_thumbs import Thumbnails
        return Thumbnails(directory.read(item)).rows()
    return _script(directory, item, path)


def image(source, archive, name, index, level=0, info=None, layer=0):
    from donor_auxiliary_thumbs import Thumbnails
    require(is_thumb(source.game, name) and level == 0, "Thumbs.db image")
    directory = Directory(source, archive)
    return Thumbnails(directory.read(directory.select(name, index))).image(layer, info)
