"""Ninja Wars CAT member directories, motion resources and native texture pages."""
import io
import re
from struct import unpack_from

import numpy as np
from PIL import Image

from action_u import directory, words
from donor_gbin import label, require
from donor_structured import fields, record


def _gnf(raw):
    require(len(raw) >= 256 and raw[:4] == b"GNF ", "GNF")
    header = words(raw, 0, 12)
    w, h = (header[6] & 16383) + 1, (header[6] >> 14 & 16383) + 1
    pitch = (header[8] >> 13 & 16383) + 1
    kind, mode = header[5] >> 20 & 63, header[7] >> 20 & 31
    require(header[1:4] == (248, 0x80102, len(raw)) and kind in (35, 41) and mode == 13,
            "GNF format")
    require(w == pitch and 32 <= w <= 8192 and 32 <= h <= 8192 and w % 32 == h % 32 == 0
            and w*h <= 16777216, "GNF dimensions")
    unit, decoder = (8, 1) if kind == 35 else (16, 7)
    require(256 + w*h//16 * unit == len(raw) and header[11] == len(raw) - 256, "GNF extent")
    return w, h, unit, decoder


def _ttex(raw):
    require(len(raw) >= 52 and raw[:4] == b"TTEX", "TTEX")
    ver, count, off, layer, fmt, w, h, pitch, levels, depth, size, base = words(raw, 4, 12)
    require((ver, count, off, layer, fmt, levels, depth, base) == (256, 1, 20, 0, 87, 1, 1, 0)
            and 0 < w <= 8192 and 0 < h <= 8192 and w*h <= 16777216
            and 4*w == pitch and pitch*h == size == len(raw)-52, "TTEX BGRA")
    return w, h


def pixels(raw):
    if raw[:4] == b"TTEX":
        return Image.frombytes("RGBA", _ttex(raw), raw[52:], "raw", "BGRA"), "TTEX · BGRA8"
    w, h, unit, decoder = _gnf(raw)
    # Thin 8×8 tiles, in units of compressed 4×4 blocks. The least significant bit is X.
    y, x = np.ogrid[:h//4, :w//4]
    offsets = (x//8 + y//8 * (w//32))*64
    for bit in range(3):
        offsets |= ((x >> bit) & 1) << (bit*2)
        offsets |= ((y >> bit) & 1) << (bit*2 + 1)
    blocks = np.frombuffer(raw, "V" + str(unit), offset=256)[offsets]
    return Image.frombytes("RGBA", (w, h), blocks.tobytes(), "bcn", decoder), f"GNF · BC{decoder}"


def image(source, archive, name, index, level=0, info=None, layer=0):
    from donor_legacy_data import indexed
    require(source.game == 10 and level == layer == 0 and
            (name == "argb.ttex" or re.fullmatch(r"binary/texture\.cat/0#[1-9]\d*", name)),
            "Ninja texture")
    im, codec = pixels(indexed(source, archive, name, index)[0])
    if info is not None:
        info.update(levels=1, codec=codec)
    return im


def _named_members(source, archive, kind, raw=None):
    """Some UI groups omit the texture bank. Bind members by the label table."""
    cache = getattr(source, "_ninja_titles", None)
    if cache is None:
        cache = source._ninja_titles = {}
        source._ninja_groups = {}
        for i,k,a,n,p,_ in source._structured_catalog:
            if ".cat/" in k:
                source._ninja_groups.setdefault(a.lower(), {})[k.rsplit("/", 1)[1]] = (i,k,a,n,p)
    key = archive.lower(), kind
    if key not in cache:
        group = source._ninja_groups.get(key[0], {})
        data = group.get(kind + "#0")
        if not data:
            return []
        i,k,a,n,p = data
        if raw is None:
            from donor_legacy_data import indexed
            raw = indexed(source, a, k, i)[0]
        entries = [m for m in re.finditer(rb"[^\r\n]+", raw) if m[0].strip()]
        result = []
        with source.path(a).open("rb") as stream:
            for j,line in enumerate(entries,1):
                _, target, _, size, offset = group[kind + "#" + str(j)]
                role = "CAT_TMO"
                if kind == "1":
                    require(size>=4,"Ninja model header")
                    stream.seek(offset)
                    role = "CAT_TMD" if stream.read(4) == b"tmd0" else "CAT_LDS"
                result.append((line[0].decode("cp932").split(",")[0], role, target))
        cache[key] = result
    return cache[key]


def ui_motion_model(source, name):
    group, slot = name.rsplit("#", 1)
    original = group.rsplit("/",1)[0]
    archive = group[:-len("_mot.cat/3")] + "_mdl.cat"
    records = _named_members(source, original, "3")
    require(1 <= int(slot) <= len(records),"UI motion selector")
    title = records[int(slot)-1][0]
    matches = [target for label, role, target in _named_members(source, archive, "1")
               if role == "CAT_TMD" and label == title]
    return matches[0] if len(matches)==1 else None


def _directory_names(raw, base, name, source):
    prefix, slot = name.rsplit("#", 1)
    archive, kind = prefix.rsplit("/", 1)
    siblings = set(source._structured_paths[archive.lower()])
    names = [m for m in re.finditer(rb"[^\r\n]+", raw) if m[0].strip()]
    require(len(names) <= 50000 and slot == "0" and
            len(names)+1 == sum(target.startswith(prefix+"#") for target in siblings), "CAT title count")
    for j, entry in enumerate(names, 1):
        values = entry[0].decode("cp932").split(",")
        target = f"{prefix}#{j}"
        require(target in siblings, "CAT title member")
        if kind == "1":
            role = _named_members(source, archive, kind, raw)[j-1][1]
        elif kind == "3":
            role = "CAT_TMO"
        else:
            role = "CAT_TEXTURE"
        yield record(j, role, base + entry.start(), values[0] or f"#{j}",
                     fields(dict(field=values, slot=j, path=target)), target)


def _texture_names(raw, base, source):
    require(words(raw, 0, 3) == (0x80000000, 12, 1), "GNF index")
    offset, end = 12, 0
    links = set(source._structured_paths["binary/texture.cat"])
    for j in range(1, len(links)):
        nxt, flags, a, b, ident, one, category, two, pos = words(raw, offset, 9)
        require(flags == 0x3000000 and not a and not b and (one, two) == (1, 2)
                and offset+36 <= pos < len(raw), "GNF label")
        end = raw.index(0, pos)
        title = label(raw[pos:end])
        target = f"binary/texture.cat/0#{j}"
        require(title and target in links, "GNF member")
        yield record(j, "CAT_TEXTURE", base+offset, title,
                     fields(dict(name=title, id=f"{ident:08X}", category=f"{category:08X}",
                                 offset=base+pos, slot=j)), target)
        if nxt == 0x80000000:
            require(j+1 == len(links), "GNF length")
            return
        require(nxt == offset+36, "GNF chain")
        offset = nxt
    raise ValueError("GNF directory end")


def _texture_data(raw, base, name):
    from donor_legacy_image import _header
    if raw[:4] == b"GNF ":
        w, h, unit, decoder = _gnf(raw)
        desc = dict(codec="BC" + str(decoder), width=w, height=h, tile=13,
                    blockBytes=unit, offset=base+256)
        yield record(0, "GNF", base, f"{w}×{h}   ·   BC{decoder}", fields(desc), name)
    elif raw[:4] == b"TTEX":
        w, h = _ttex(raw)
        yield record(0, "TTEX", base, f"{w}×{h}   ·   BGRA8",
                     fields(dict(format=87, width=w, height=h, pitch=w*4, offset=base+52)), name)
    else:
        start, n, size = words(raw, 0, 3)
        require(0 < n <= 4096 and start == 12+4*n and size == len(raw), "LDS header")
        offsets = words(raw, 12, n) + (size-start,)
        require(offsets[0] == 0, "LDS first")
        for j, (lo, hi) in enumerate(zip(offsets, offsets[1:])):
            require(lo < hi <= size-start, "LDS member")
            pos = lo + start
            data, w, h, codec, levels, faces, depth = _header(raw[pos:pos+148])
            desc = dict(codec=codec, width=w, height=h, levels=levels, faces=faces,
                        depth=depth, pixels=base+pos+data, length=hi-lo)
            yield record(j, "DDS", base+pos, f"#{j}   ·   {w}×{h}   ·   {codec}", fields(desc), name)


def _ui_model(raw, base, name, source):
    from donor_legacy_tmd import _draws
    w = words(raw, 0, 40)
    count, faces, parts, materials = _draws(raw, w, True)
    prefix, slot = name.rsplit("#", 1)
    targets = _named_members(source, prefix.rsplit("/",1)[0], "1")
    j = int(slot) - 1
    link = targets[j-1][2] if j and targets[j-1][0]==targets[j][0] and targets[j-1][1]=="CAT_LDS" else None
    desc = dict(vertices=count, triangles=len(faces), materials=len(materials),
                controls=w[29], vertexOffset=base+w[23], indexOffset=base+w[19])
    yield record(slot, "TMD2", base, f"{count} V   ·   {len(faces)} △", fields(desc), link)
    for i, batch in parts.items():
        shader, slots = materials[i]
        desc = dict(id=i, shader=shader, textureSlots=list(slots), triangles=len(batch))
        yield record(i, "TMD_MAT", base+w[14]+20*i, f"#{i}   ·   {shader}", fields(desc), link)


def _face(raw, base, key, source):
    prefix, slot = key.rsplit("#", 1)
    if slot == "0":
        require(len(raw) and len(raw) % 32 == 0, "Face names")
        for j in range(len(raw)//32):
            target = f"{prefix}#{j+1}"
            title = label(raw[j*32:j*32+32])
            yield record(j+1, "FACE", base+j*32, title, fields(dict(index=j, motion=title)), target)
        return
    ordinal, parent, count, reserved = unpack_from("<IiII",raw,0)
    require(ordinal+1 == int(slot) and not reserved and len(raw) == 16+32*count, "Face data")
    for i in range(count):
        pos = 16+i*32
        ident, a, b, c, mode, d, e, f = words(raw, pos, 8)
        desc = dict(id=f"{ident:08X}", slots=(a,b,c), mode=mode, values=(d,e,f), ordinal=ordinal, parent=parent)
        yield record(i, "FACE_SLOT", base+pos, f"{ident:08X}   ·   {a}, {b}, {c}", fields(desc))


def data_rows(raw, base, name, source):
    from donor_ninja_motion_data import EXTENSIONS, data_rows as motion
    lower = name.lower()
    if lower.endswith(EXTENSIONS) or raw[:4] == b"tmo1":
        return motion(raw, base, name, source)
    if lower.endswith(".cat"):
        require(len(raw) == 284 and not list(directory(io.BytesIO(raw), len(raw), ninja=True)), "Empty CAT")
        start, size, kind, n = words(raw, 12, 4)
        desc = dict(section=kind, count=n, header=size, offset=start, payload=0)
        return [record(0, "CAT", base, f"CAT {kind}   ·   0 B", fields(desc))]
    if lower == "binary/texture.cat/0#0":
        return _texture_names(raw, base, source)
    if lower in ("mot/action.cat/0#0","mot/adv.cat/0#0"):
        require(len(raw) % 20 == 0, "Action directory")
        return (record(i, "ACTION", base+p, f"#{i}   ·   {words(raw, p+16)[0]}",
                       fields(dict(values=unpack_from("<4f", raw, p), flags=raw[p+16:p+20].hex())))
                for i, p in enumerate(range(0, len(raw), 20)))
    if lower.startswith("tam_sys/shader/") and raw[:4] in (b"DXBC", b"TSHD"):
        from donor_ninja_shader import data_rows as shader
        return shader(raw, base, name, source)
    if lower.startswith("mot/facial/faceinfo.cat/0#"):
        return _face(raw, base, name, source)
    if lower.startswith(("ui/", "adv/", "graphics/")) and lower.endswith("#0"):
        return _directory_names(raw, base, name, source)
    if raw[:4] == b"tmd0":
        return _ui_model(raw, base, name, source)
    if lower.startswith(("ui/", "adv/", "graphics/", "binary/texture.cat/")) or lower == "argb.ttex":
        return _texture_data(raw, base, name)
    raise ValueError("Ninja resource")
