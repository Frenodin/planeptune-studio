"""Supplementary indexed PS3 resources from the original release."""
import csv
import math
from struct import unpack_from

from donor_gbin import require
from donor_legacy_model import _identity
from donor_legacy_pssg import alternate
from donor_structured import fields, record


def supported(name):
    key = name.partition("#")[0].lower()
    return alternate(key) or key.endswith((".dae", ".mhf", "/input.txt", ".swatches", ".bat"))


def _entry(source, archive, name, index):
    require(source.game == 14 and supported(name), "PS3 resource")
    _identity(source, archive, name, index)
    arc, = (k for k, p in source.archives.items() if p.name == archive)
    path = name.rsplit("#", 1)[0]
    return arc, path


def _sibling(table, path, leaf):
    target = path.rsplit("/", 1)[0] + "/" + leaf
    if target not in table:
        target = next((name for name in table if name.lower() == target.lower()), None)
    if target is not None:
        row, ident = table[target][:2]
        return target+"#"+str(row), ident


def _motions(source, arc, path):
    from donor_pssg_channels import _library
    model = _sibling(source.table(arc), path, "model.PSSG")
    if model is None:
        return None, {}
    key, index = model
    try:
        lib = _library(source, source.archives[arc].name, key, index)
    except ValueError:
        # Keep the timing table accessible if the unit has no animation set.
        return key, {}
    names = {int(v):v for v in lib.names if v.isascii() and v.isdigit() and len(v) <= 8}
    return key, names


def _mhf(raw):
    """The index stores (motion << 8), with positions relative to the second MHF header."""
    require(96 <= len(raw) <= 8 << 20 and raw[:8] == b"MHF\x001.00", "MHF signature")
    require(unpack_from(">6I", raw, 8) == (1 << 24, 0, len(raw), 0, 0, 0), "MHF length")
    sig, zero, head, version, size, groups, a, b = unpack_from(">4sII4s4I", raw, 32)
    data = 64 + 16*groups
    require((sig, zero, head, version, size, a, b) == (b"MHF\0", 0, 32, b"1.00", len(raw)-32, 0, 0)
            and 0 < groups <= 4096 and data+32 <= len(raw), "MHF groups")
    sig, zero, head, size, count, a, b, c = unpack_from(">4s7I", raw, data)
    require((sig, zero, head, size, a, b, c) == (b"MHFD", 0, 32, len(raw)-data, 0, 0, 0)
            and count <= 45000 and data+32+80*count == len(raw), "MHFD extent")
    pos = data+32
    for group in range(groups):
        blank, encoded, start, n = unpack_from(">4I", raw, 64+16*group)
        require(not blank and not encoded & 255 and pos == start+32 and 0 < n <= count
                and pos+80*n <= len(raw), "MHF group")
        for _ in range(n):
            ordinal, key, frame, flags, text = unpack_from(">IIfI64s", raw, pos)
            require(ordinal == (pos-data-32)//80 and key == encoded >> 8 and math.isfinite(frame),
                    "MHFD record")
            yield pos, key, frame, flags, text.split(b"\0", 1)[0].decode("cp932"), group
            pos += 80
    require(pos == len(raw), "MHFD end")


def _timing_text(raw):
    require(0 < len(raw) <= 2 << 20, "Timing text")
    p = 0
    for line in raw.splitlines(keepends=True):
        text = line.decode("cp932").strip()
        if text:
            require(text.endswith(";") and len(text) <= 512, "MHF text entry")
            key, label, frame, flags = next(csv.reader([text[:-1]]))
            key, frame, flags = int(key), float(frame), int(flags, 0)
            require(0 <= key <= 65535 and math.isfinite(frame) and 0 <= flags <= 0xffffffff, "MHF text")
            yield p, key, frame, flags, label, None
        p += len(line)


def _events(source, arc, path, raw):
    text = path.lower().endswith(".txt")
    table = source.table(arc)
    other = _sibling(table, path, "input.mhf" if text else "input.txt")
    target, names = _motions(source, arc, path)
    events = list(_timing_text(raw) if text else _mhf(raw))
    found = sum(key in names for _, key, *_ in events)
    summary = dict(events=len(events), matched=found, motions=sorted({v[1] for v in events}),
                   model=target, sibling=other[0] if other else None)
    status = ""
    if other:
        # A text file can refer to an earlier edit, for example the input pair
        # in unit 0026. Do not copy event flags or times from the sibling.
        sibling = source.read(arc, other[0].rsplit("#", 1)[0])
        decode = _mhf if text else _timing_text
        try:
            compared = [v[1:5] for v in decode(sibling)]
        except (ValueError, csv.Error):
            summary["pairedEventsEqual"] = None
        else:
            same = compared == [v[1:5] for v in events]
            summary["pairedEventsEqual"] = same
            summary["siblingEvents"] = len(compared)
            status = "   =   " if same else "   ≠   "
            status += other[0].rsplit("/", 1)[-1]
    yield record("H", "MHF_TEXT" if text else "MHF", 0, f"{found} / {len(events)}   ·   {path}{status}", fields(summary),
                 other[0] if other else None)
    for i, (p, key, frame, flags, label, group) in enumerate(events):
        name = names.get(key)
        info = dict(index=i, group=group, motion=key, member=name, frame=frame,
                    flags=f"0x{flags:08X}", bytes=list(flags.to_bytes(4, "big")), label=label)
        title = f"{name or key}   ·   {frame:g} f   ·   0x{flags:08X}"
        yield record(name or key, "MHF_EVENT" if name else "MHF_MARK", p, title, fields(info),
                     target if name else None)


def _swatches(raw):
    require(raw[:21] == b"MayaIcons\0\0\0\2Swatches", "Maya swatches")
    count = unpack_from(">I", raw, 21)[0]
    p = 25
    require(0 < count <= 256, "Maya image count")
    for j in range(count):
        require(p+8 <= len(raw), "Maya entry")
        size, width, height, mode = unpack_from(">HHH2s", raw, p)
        start = p+8+size
        end = start+4*width*height
        require(0 < size <= 512 and 0 < width*height <= 16777216 and mode == b"R " and end <= len(raw),
                "Maya RGBA")
        yield p, raw[p+8:start].decode("utf-8"), start, width, height
        p = end
    require(p == len(raw), "Maya extent")


def _attachment(source, arc, path):
    from donor_ps3_dae import Attachment
    require(path.lower().endswith(".dae") and source.table(arc)[path][-1] <= 8 << 20, "DAE source")
    return Attachment(source, arc, path, source.read(arc, path))


def data_rows(source, archive, name, index):
    arc, path = _entry(source, archive, name, index)
    if alternate(path):
        from donor_legacy_pssg import data_rows as model_rows
        yield from model_rows(source, archive, name, index)
        return
    lower = path.lower()
    if lower.endswith(".dae"):
        yield from _attachment(source, arc, path).rows()
        return
    raw = source.read(arc, path)
    if lower.endswith((".mhf", "/input.txt")):
        yield from _events(source, arc, path, raw)
    elif lower.endswith(".swatches"):
        for j, (p, title, start, w, h) in enumerate(_swatches(raw)):
            desc = dict(material=title, layer=j, width=w, height=h, pixels=start, codec="RGBA8")
            yield record(j, "MAYA_SWATCH", p, f"{title}   ·   {w} × {h}", fields(desc))
    elif lower.endswith(".bat"):
        # Display as inert source text. Never invoke a shell or expand environment variables.
        require(0 < len(raw) <= 1 << 20, "Text source")
        pos = 0
        for j, line in enumerate(raw.splitlines(keepends=True)):
            value = line.decode("cp932").rstrip("\r\n")
            yield record(j+1, "TEXT", pos, value or " ", fields(dict(line=j+1, text=value)))
            pos += len(line)
    else:
        raise ValueError("PS3 data")


def model(source, archive, name, index):
    if "@motion/" in name:
        from donor_pssg_channels import model as animated
        return animated(source, archive, name, index)
    arc, path = _entry(source, archive, name, index)
    if alternate(path):
        from donor_legacy_model import model as static
        return static(source, archive, name, index)
    return _attachment(source, arc, path).model()


def slots(source, archive, name, index):
    arc, path = _entry(source, archive, name, index)
    if alternate(path):
        from donor_legacy_model import slots as materials
        return materials(source, archive, name, index)
    return _attachment(source, arc, path).slots()


def image(source, archive, name, index, level=0, info=None, layer=0):
    from PIL import Image
    if "@texture/" in name:
        from donor_legacy_model import image as material
        require(layer == 0, "PS3 reference")
        return material(source, archive, name, index, level, info)
    arc, path = _entry(source, archive, name, index)
    if alternate(path):
        from donor_legacy_pssg import _asset
        from donor_legacy_image import pssg
        records = _asset(source, archive, name)[2]["TEXTURE"]
        require(0 <= layer < len(records), "PSSG layer")
        if info is not None:
            info.update(layers=len(records), layer=layer)
        return pssg(records[layer], level, info)
    require(path.lower().endswith(".swatches") and level == 0, "Maya image")
    raw = source.read(arc, path)
    icons = list(_swatches(raw))
    require(0 <= layer < len(icons), "Maya layer")
    _, title, pos, w, h = icons[layer]
    if info is not None:
        info.update(levels=1, layers=len(icons), layer=layer, codec=f"Maya RGBA8 · {title}")
    return Image.frombytes("RGBA", (w, h), raw[pos:pos+4*w*h])
