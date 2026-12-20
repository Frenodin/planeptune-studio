"""Tamsoft CAT/9 battle tables for Neptunia U and MegaTagmension."""
from collections import Counter
import math
from struct import unpack_from

from action_u import directory, words
from donor_gbin import label, require
from donor_structured import fields, record
from editor_text import tr


# Each present motion has a full directory of counted command arrays.
# Widths are measured in 32-bit words. Unused groups must have zero entries.
_EVENT = {
    8: {4:18, 5:20, 6:12, 7:5, 9:3, 13:9, 14:4, 15:5, 16:5, 18:5},
    9: {4:20, 5:20, 6:12, 7:5, 9:3, 11:4, 13:9, 14:4, 15:5, 18:5, 19:15,
        20:2, 21:5, 22:7, 23:2, 24:4, 25:4, 26:7, 27:2, 28:3, 30:6, 31:7,
        32:3, 33:7, 34:4},
}
_ATTACK = {
    8: (10,9,22,14,34,28,45,8,9,16,6,0,0,6,6,4,0),
    9: (10,9,22,15,34,28,45,8,0,16,8,0,0,0,6,4,0),
}


def _array(raw, pos, width, limit=4096):
    n = words(raw, pos)[0]
    end = pos+4+n*width
    require(n <= limit and end <= len(raw) and (not n or width), "CAT command count")
    return end, range(pos+4, end, width or 1)


def _values(raw, pos, n):
    # Unknown parameters retain their exact integer values. Expose plausible
    # float views separately, including sub-frames, without relabelling flags.
    vals = unpack_from(f"<{n}i", raw, pos)
    floats = {i:f for i,f in enumerate(unpack_from(f"<{n}f", raw, pos)) if 1e-6 <= abs(f) <= 1e6}
    return dict(words=vals, float32=floats)


def _names(raw, pos, base, names):
    for group in range(3):
        pos, offsets = _array(raw, pos, 36)
        names.append([])
        for j, p in enumerate(offsets):
            title = label(raw[p:p+32])
            names[group].append(title)
            desc = dict(group=group, index=j, name=title, flags=words(raw,p+32)[0])
            yield record(f"{group}.{j}", "ACTION_NAME", base+p, title or f"#{j}", fields(desc))
    return pos


def _playlist(source, archive, base):
    """Expose the actual CAT playlist, independent of the action ID namespace."""
    from donor_legacy_motion import _cat_names, _keys
    names = _cat_names(source, archive)
    path = source.path(archive)
    with path.open("rb") as f:
        for section, j, pos, size in directory(f, path.stat().st_size):
            if section not in (2,3):
                continue
            key = names.get((section,j)) or f"{section}#{j}"
            target = f"{archive}/{section}#{j}"
            f.seek(pos)
            header = f.read(min(144,size))
            desc = dict(name=key, archive=archive, index=j, section=section,
                        targetOffset=pos, targetSize=size)
            kind = "CAT_TMO" if _keys(header) else "CAT_MEMBER"
            yield record(key, kind, base, f"{section}#{j}   ·   {key}", fields(desc), target)


def _ai(raw, base, game):
    width = 64 if game == 8 else 144
    require(8820 <= len(raw) and (len(raw)-8820)%width == 0, "AI size")
    version, *limits = words(raw, 0, 4)
    declared = words(raw,8816)[0]
    physical = (len(raw)-8820)//width
    require(version == 101 and declared <= physical <= 4096 and
            (game == 8 or physical == declared), "AI rules")
    desc = dict(version=version, thresholds=limits, levels=100, declared=declared,
                records=physical, ruleWidth=width)
    yield record("H", "AI", base, f"AI {version}   ·   {declared} / {physical}", fields(desc))
    for j in range(100):
        p = 16+88*j
        values = unpack_from("<22i", raw, p)
        desc = dict(level=j+1, values=values, populated=any(values))
        yield record(j+1, "AI_LEVEL", base+p, f"Lv. {j+1}   ·   {values[:4]}", fields(desc))
    ids = Counter(words(raw,p+128)[0] for p in range(8820,len(raw),width)) if game == 9 else {}
    for i in range(physical):
        p = 8820+width*i
        row = unpack_from(f"<{width//4}i", raw, p)
        if game == 8:
            # Thirteen files preserve additional rules after the declared count.
            desc = dict(index=i, declared=i<declared, mode=row[0], weight=row[1],
                        bands=row[2:6], conditions=row[6:10], limits=row[10:13], action=row[13:])
            suffix = "" if i < declared else tr("   ·   сверх счётчика", "   ·   after declared count")
            text = f"#{i}   ·   {row[1]}   ·   {row[13:]}" + suffix
        else:
            ident = row[32]
            links = row[33:]
            missing = [v for v in links if v >= 0 and not ids[v]]
            ambiguous = [v for v in links if v >= 0 and ids[v] > 1]
            desc = dict(index=i, id=ident, copies=ids[ident], type=row[0], mode=row[1], bands=row[2],
                        limits=row[3:5], conditions=[row[k:k+3] for k in range(5,14,3)],
                        actions=[row[k:k+3] for k in range(14,32,3)], targets=links,
                        missing=missing, ambiguous=ambiguous)
            suffix = "   ⚠" if missing or ambiguous or ids[ident] > 1 else ""
            text = f"#{ident}   →   {links}" + suffix
        yield record(i, "AI_RULE", base+p, text, fields(desc))


def _attack(raw, base, role, game, anime):
    require(words(raw,0)[0] == 105, "Attack version")
    pos = 4
    patterns = []
    for group in range(6):
        pos, offsets = _array(raw, pos, 260)
        patterns.append(offsets)
    names = []
    pos = yield from _names(raw, pos, base, names)
    count = words(raw, pos)[0]
    require(0 < count <= 4096, "Attack count")
    desc = dict(version=105, groups=[len(r) for r in patterns], names=[len(r) for r in names], count=count)
    yield record("H", role, base, f"{role} 105   ·   {count}", fields(desc))
    for group, offsets in enumerate(patterns):
        for j, p in enumerate(offsets):
            choices = []
            for slot in range(13):
                q = p+slot*20
                mode, index, state, value, flags = unpack_from("<5i", raw, q)
                require(-1 <= index < count, "Attack pattern index")
                choices.append(dict(slot=slot, offset=base+q, mode=mode, attack=index, state=state,
                                    parameter=value, flags=flags))
            attacks = [v["attack"] for v in choices if v["attack"] >= 0]
            key = f"{group}.{j}"
            yield record(key, "ATTACK_PATTERN", base+p, f"#{key}   →   {attacks}", fields(dict(slots=choices)))
    pos += 4
    for i in range(count):
        start = pos
        groups = []
        clip = None
        for group, width in enumerate(_ATTACK[game]):
            pos, offsets = _array(raw, pos, 4*width)
            groups.append(offsets)
            if group == 0 and offsets:
                clip = words(raw,offsets[0]+12)[0]
                require(clip < (119 if game==8 else 224), "Attack motion slot")
        title = f"#{i}" + (f"   →   ANIME #{clip}" if clip is not None else "")
        desc = dict(index=i, counts=[len(r) for r in groups], motion=clip, bytes=pos-start)
        yield record(i, "ATTACK_SLOT", base+start, title, fields(desc), anime if clip is not None else None)
        for group, offsets in enumerate(groups):
            for j, p in enumerate(offsets):
                values = _values(raw, p, _ATTACK[game][group])
                info = dict(attack=i, group=group, index=j, id=values["words"][2], **values)
                if group == 0:
                    info["motion"] = values["words"][3]
                key = f"{i}.{group}.{j}"
                yield record(key, "ATTACK_COMMAND", base+p, f"#{key}   ·   {info['id']}", fields(info))
    require(pos == len(raw), "Attack extent")


def _event(raw, p, base, slot, kind, length, names):
    values = _values(raw, p, length)
    row = values["words"]
    ident = row[0]
    desc = dict(slot=slot, command=kind, id=ident, **values)
    title = f"#{slot}   ·   {kind} / {ident}"
    if kind == 4:
        times = unpack_from("<2f", raw, p+4)
        trans = unpack_from("<9f", raw, p+28)
        require(all(map(math.isfinite,times+trans)), "Motion event transform")
        desc.update(start=times[0], end=times[1], effect=row[3], joint=f"{row[5]&0xffffffff:08X}",
                    position=trans[:3], rotation=trans[3:6], scale=trans[6:])
        title += f"   ·   {times[0]:g} – {times[1]:g}   ·   #{row[3]}"
    elif kind in (5,6):
        group, refs = (0, row[2:10]) if kind == 5 else (2, row[4:8])
        require(all(-1 <= v < len(names[group]) for v in refs), "Motion event name")
        titles = [names[group][i] for i in refs if i >= 0]
        desc.update(nameGroup=group, indices=refs, names=titles)
        if titles:
            title += "   ·   " + " / ".join(titles)
    elif kind == 14:
        desc.update(reference=f"{row[1]&0xffffffff:08X}", frame=values["float32"].get(2, 0))
        title += f"   ·   {desc['reference']}"
    return record(f"{slot}.{ident}", "ANIME_EVENT", base+p, title, fields(desc))


def _anime(raw, base, game):
    require(words(raw,0)[0] == 114, "Action motion version")
    names = []
    pos = yield from _names(raw, 4, base, names)
    count, groups = (119,20) if game == 8 else (224,36)
    keys = words(raw, pos, 5)
    sizes = unpack_from("<8H", raw, pos+20)
    require(sum(sizes) <= 8192, "Motion directory")
    desc = dict(version=114, names=[len(a) for a in names], ids=[f"{v:08X}" for v in keys],
                tracks=sizes, slots=count, groups=groups)
    yield record("H", "ANIME", base, f"ANIME 114   ·   {count}", fields(desc))
    pos += 36
    tracks = []
    for lane, size in enumerate(sizes):
        refs = words(raw,pos,size)
        tracks.append(refs)
        for j, value in enumerate(refs):
            key = f"{lane}.{j}"
            info = dict(lane=lane, index=j, id=f"{value:08X}")
            yield record(key, "ANIME_TRACK", base+pos+4*j, f"#{key}   ·   {value:08X}", fields(info))
        pos += 4*size
    require(pos+64*count+564 <= len(raw), "Motion slots")
    for slot in range(count):
        p = pos+60*slot
        indices = unpack_from("<8i", raw, p)
        mask = words(raw,p+32)[0]
        start, end, rate, a, b, c = timing = unpack_from("<6f", raw, p+36)
        require(all(map(math.isfinite,timing)) and all(-1 <= i < len(lane)
                for i,lane in zip(indices,tracks)), "Motion track reference")
        ids = [f"{lane[i]:08X}" if i >= 0 else None for i,lane in zip(indices,tracks)]
        desc = dict(slot=slot, indices=indices, tracks=ids, flags=mask, start=start, end=end,
                    speed=rate, parameters=(a,b,c))
        title = f"#{slot}   ·   {start:g} – {end:g}   ·   ×{rate:g}"
        yield record(slot, "ANIME_SLOT", base+p, title, fields(desc))
    pos += count*60
    for slot in range(count):
        marker = words(raw, pos)[0]
        pos += 4
        require(marker in (0,0xffffffff), "Motion slot marker")
        if not marker:
            continue
        for kind in range(1,groups+1):
            width = _EVENT[game].get(kind, 0)
            pos, offsets = _array(raw, pos, 4*width)
            for p in offsets:
                yield _event(raw, p, base, slot, kind, width, names)
    require(pos+564 == len(raw), "Motion colour table")
    n = words(raw,pos)[0]
    require(n <= 20, "Motion colour count")
    for j in range(20):
        p = pos+4+j*28
        tag = words(raw,p)[0]
        desc = dict(slot=j, declared=n, enabled=j<n, type=tag, values=unpack_from("<12H",raw,p+4))
        yield record(j, "ANIME_PALETTE", base+p, f"#{j}   ·   {tag}", fields(desc))


def data_rows(raw, base, role, name, source):
    require(source.game in (8,9) and 4 <= len(raw) <= 1 << 20, "CAT combat table")
    archive = name.rsplit("/", 1)[0]
    if role == "AI":
        yield from _ai(raw, base, source.game)
    elif role == "ANIME":
        yield from _anime(raw, base, source.game)
        yield from _playlist(source, archive, base)
    elif role in ("ATTACK", "COMMON_ATK"):
        from donor_action_data import _roles
        partner = next((f"{archive}/9#{i}" for i,tag in _roles(source,archive).items() if tag=="ANIME"), None)
        yield from _attack(raw, base, role, source.game, partner)
    else:
        raise ValueError("CAT combat type")
