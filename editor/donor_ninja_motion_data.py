"""Ninja Wars package directories and clip records. Resolve only indexed sibling members."""
import csv
import re
from struct import unpack_from

import numpy as np

from action_u import words
from donor_gbin import require
from donor_structured import fields, record
from donor_legacy_motion import Clip, Visibility, _directory, _keys, _labels


EXTENSIONS = (".tmo2", ".tcm", ".btmv", ".tadjpkg", ".tcmbpkg", ".tadjdbpkg", ".tactpkg", ".tdemopkg")
_SECTIONS = {
    "CmbPkg3", "AdjDataBase", "actadj_pkg", "actmng_pkg", "demo_pkg", "actmng_orig",
    "acttmo_pkg", "acttmv_pkg", "actmtl_pkg", "motblend_file", "mdl_tex_files", "tmo_files",
    "tmv_files", "cam_mot_files", "cast_act_files0", "cast_act_files1", "cast_list_event0",
    "actadj_orig", "mtl_files"
}
_AXES = ("Tx", "Ty", "Tz", "Rx", "Ry", "Rz", "Sx", "Sy", "Sz")


def _tmo(raw, base, title, *, packed=False, link=None):
    """Report headers even when there are no transform keys, including auxiliary draws."""
    require(len(raw) >= 64 and raw[:4] == b"tmo1", "TMO1")
    camera = words(raw, 4)[0] == 96
    delta = 80 if camera else 0
    frame, aux, extra, count, samples, ids, axes, table, keys, payload = words(raw, 20 + delta, 10)
    require(64 <= frame <= len(raw)-4, "TMO frames")
    last, joints = unpack_from("<HH", raw, frame)
    meta = dict(clip=title, camera=camera, frames=last+1 if last != 65535 else 0, last=last,
                joints=joints, axes=axes, keys=keys, auxTracks=count, auxKeys=samples,
                directory=base+ids, table=base+table if table else None, values=base+payload if payload else None)
    if keys:
        clip = Clip(raw, base)
        meta.update(coding="f32" if clip.wide else "i16", unit=clip.unit)
    else:
        require(not payload and axes == joints*9 and ids+4*joints <= frame and
                (not joints or table+axes*12 <= len(raw) and not any(raw[table:table+axes*12])),
                "TMO empty clip")
    if count:
        require(aux >= 64 and aux+12*count <= extra and extra+4*samples <= len(raw), "TMO events")
    yield record(title, "TMO1", base, f"{title}   ·   {joints} × 9   ·   {keys}   ·   {meta['frames']} f",
                 fields(meta), link)
    if packed:
        return
    for i in range(count):
        off = aux + i*12
        ident, start, n = words(raw, off, 3)
        require(start+n <= samples, "TMO event indices")
        events = [unpack_from("<HH", raw, extra+4*j) for j in range(start, start+n)]
        yield record(i, "TMO_EVENT", base+off, f"{ident:08X}   ·   {n}",
                     fields(dict(id=ident, offset=base+extra+4*start, samples=events)))
    if not keys:
        for i, ident in enumerate(words(raw, ids, joints)):
            yield record(i, "TMO_JOINT", base+ids+4*i, f"#{i}   ·   {ident:08X}", fields(dict(id=ident, keys=0)))
        return
    for i, (ident, label) in enumerate(zip(clip.ids, _labels(clip))):
        desc = dict(id=f"{ident:08X}", table=base+table+108*i, frames=last+1)
        for channel, times, values, pos in clip.curves(i):
            desc[_AXES[channel]] = dict(offset=pos, frames=times.tolist(), values=values.tolist())
        yield record(i, "TMO_JOINT", base+ids+4*i, label, fields(desc))


def _visible(raw, base, title, packed=False):
    clip = Visibility(raw, base)
    yield record(title, "BTMV", base, f"{title}   ·   {clip.count} × {clip.last+1}",
                 fields(dict(draws=clip.count, frames=clip.last+1, mode=words(raw, 8)[0])))
    if not packed:
        for i, values in enumerate(clip.rows):
            changes = np.flatnonzero(np.r_[True, values[1:] != values[:-1]])
            show = [(int(j), int(values[j])) for j in changes]
            yield record(i, "VIS", base+16+i*(clip.last+1), f"#{i}   ·   {len(show)}",
                         fields(dict(first=show[0][1], changes=show, frames=values.tolist())))


def _csv(block, base, title):
    schema = None
    for j, line in enumerate(re.finditer(rb"[^\r\n\0]+", block.rstrip(b"\0"))):
        text = line[0].decode("cp932")
        values = next(csv.reader([text]))
        if values and values[0].startswith("_csv"):
            schema = values
        key = values[0] if values else str(j)
        if schema is not None and values is not schema:
            details = [f"[{i}]   {schema[i] if i<len(schema) else ''}   {v}" for i, v in enumerate(values) if v]
        else:
            details = [f"[{i}]   {v}" for i, v in enumerate(values)]
        yield record(j, "PKG_CSV", base+line.start(), f"{title}   ·   {key}   ·   {text[:96]}",
                     "\n".join(details) or text)


def _packages(raw, name, source):
    links = getattr(source, "_structured_paths", {})
    sibling = name.rsplit(".", 1)[0].lower()
    target = sibling + (".tactpkg" if name.lower().endswith(".tadjpkg") else ".tadjpkg")
    related = links.get(target, [])
    reference = related[0] if len(related) == 1 else None
    budget = 0

    def walk(start, end, depth):
        nonlocal budget
        require(depth < 6 and start+36 <= end, "Ninja package nesting")
        kind = raw[start:start+32].split(b"\0", 1)[0].decode("ascii")
        require(kind in _SECTIONS, "Ninja package signature")
        sections = list(_directory(raw, start, end))
        budget += 1 + len(sections)
        require(budget <= 20000, "Ninja package size")
        yield record(depth, "PACKAGE", start, f"{kind}   ·   {len(sections)}",
                     fields(dict(name=kind, records=len(sections), bytes=end-start, depth=depth)),
                     reference if not depth else None)
        for i, title, lo, hi in sections:
            prefix = raw[lo:min(hi, lo+32)]
            tag = prefix.split(b"\0", 1)[0]
            clip = kind in ("acttmo_pkg", "tmo_files", "cam_mot_files")
            show = kind in ("acttmv_pkg", "tmv_files")
            member = f"{i:03}   {title}"
            if clip or show:
                pre = "VIS " if show else "CAM " if kind == "cam_mot_files" else ""
                active = show or _keys(raw[lo:min(hi, lo+144)])
                details = dict(name=title, section=kind, member=pre + member, offset=lo, size=hi-lo)
                key = pre + member if pre else str(i)
                yield record(key, "NINJA_TMO" if active else "PKG_ENTRY", lo, pre+member, fields(details))
                part = memoryview(raw)[lo:hi]
                if show:
                    yield from _visible(part, lo, title, True)
                else:
                    yield from _tmo(part, lo, title, packed=True)
            elif prefix.startswith(b"_cso_"):
                # The signed identifier and name are in the clear. Do not interpret the payload.
                header = re.match(rb"_cso_(\d+)_(-?\d+)\r?\n", prefix)
                require(header, "CSO header")
                version, ident = map(int, header.groups())
                desc = dict(name=title, format=f"CSO {version}", id=ident, offset=lo+header.end(),
                            size=hi-lo-header.end())
                yield record(i, "PKG_CSO", lo, f"{title}   ·   CSO {version}   ·   {ident}", fields(desc))
            else:
                desc = dict(name=title, index=i, section=kind, offset=lo, bytes=hi-lo)
                yield record(i, "PKG_ENTRY", lo, title or f"#{i}", fields(desc))
                if tag.startswith(b"_csv"):
                    yield from _csv(raw[lo:hi], lo, title)
                elif hi > lo:
                    yield from walk(lo, hi, depth+1)
    yield from walk(0, len(raw), 0)


def data_rows(raw, base, name, source):
    if name.lower().endswith(".btmv"):
        yield from _visible(raw, base, name)
    elif name.lower().endswith("pkg"):
        yield from _packages(raw, name, source)
    else:
        link = None
        if "_mot.cat/3#" in name.lower():
            from donor_ninja_assets import ui_motion_model
            link = ui_motion_model(source, name)
        yield from _tmo(raw, base, name, link=link)
