"""Tamsoft character variants, accessory transforms and nested target/part definitions."""
from struct import unpack_from

from action_u import words
from donor_action_data import _link
from donor_gbin import label, require
from donor_structured import fields, record


_TABS = {"FACIAL", "CHARA_SCALE", "BREAK", "WEAPON_PARAM", "POSINFO", "PARTSBRK", "PARTS", "TARGET",
         "TUTO", "STEP", "barrier_w"}


def supported(role, archive):
    # The player-level table in the main binary uses another CHARA_PARAM layout.
    return role in _TABS or role == "CHARA_PARAM" and archive.startswith(("enemy", "motion/"))


def _facial(raw, base, link):
    a, b, count, mode = words(raw, 0, 4)
    start = 16+4*(a+b)
    require(a and b and count and start+8*count == len(raw) and max(a,b,count) <= 4096, "Facial table")
    for j in range(a+b):
        p = 16+4*j
        n = raw[p]
        require(n <= 3, "Facial sequence")
        slots = list(raw[p+1:p+1+n])
        group, index = ("A", j) if j < a else ("B", j-a)
        desc = dict(group=group, index=index, slots=slots, mode=mode)
        yield record(f"{group}.{index}", "FACE_GROUP", base+p, f"{group} #{index}   ·   {slots}", fields(desc), link)
    for i in range(count):
        p = start+8*i
        ident, first, second, flags = unpack_from("<IBBH", raw, p)
        require(first < a and second < b, "Facial pair")
        desc = dict(id=f"{ident:08X}", first=first, second=second, flags=flags)
        yield record(i, "FACIAL", base+p, f"{ident:08X}   ·   A{first} / B{second}", fields(desc), link)


def _costumes(raw, base, link):
    count, channels, a, b = words(raw, 0, 4)
    require(0 < count <= 3 and not a and not b and len(raw) == 64, "Break variants")
    for i in range(count):
        p = 16+i*16
        n, m = raw[p], raw[p+8]
        require(n <= 7 and m <= 7, "Break masks")
        first, second = list(raw[p+1:p+1+n]), list(raw[p+9:p+9+m])
        desc = dict(variant=i, channels=channels, first=first, second=second)
        yield record(i, "BREAK", base+p, f"#{i}   ·   {first}   ·   {second}", fields(desc), link)


def _parts_break(raw, base, link):
    count, start, a, b = words(raw, 0, 4)
    require(start == 16 and start+24*count == len(raw) and not a and not b, "Parts break table")
    for i in range(count):
        p = start+i*24
        ident, group, index, *flags = words(raw, p, 6)
        desc = dict(id=f"{ident:08X}", group=group, index=index, flags=flags)
        yield record(i, "PARTSBRK", base+p, f"{ident:08X}   ·   #{index}", fields(desc), link)


def _transform(raw, base, role, link):
    count, root, ref, tail = words(raw, 0, 4)
    require(0 < count <= 4096 and 16+72*count == len(raw), "Attachment transforms")
    for i in range(count):
        p = 16+72*i
        key, kind, joint, other = unpack_from("<i3I", raw, p)
        values = unpack_from("<9f", raw, p+16)
        desc = dict(group=f"{root:08X}", reference=f"{ref:08X}", mode=tail, type=f"{kind:08X}",
                    id=key, joint=f"{joint:08X}", secondary=f"{other:08X}", position=values[:3],
                    rotation=values[3:6], scale=values[6:], flags=words(raw,p+52,5))
        xyz = ", ".join(f"{n:g}" for n in values[:3])
        yield record(i, role, base+p, f"{joint:08X}   ·   ({xyz})", fields(desc), link)


def _character(raw, base, link):
    ident, count, mode, flags = words(raw, 0, 4)
    require(0 < count <= 4096 and 16+48*count == len(raw), "Character variants")
    for i in range(count):
        p = 16+48*i
        hp = words(raw, p)[0]
        variant, *points = unpack_from("<10H", raw, p+4)
        a, b = unpack_from("<2f", raw, p+24)
        values = unpack_from("<ii2hI", raw, p+32)
        desc = dict(id=f"{ident:08X}", variant=variant, mode=mode, flags=flags, hp=hp,
                    stats=points, factors=(a,b), options=values)
        yield record(i, "CHARA_PARAM", base+p, f"{ident:08X}   ·   #{variant}   ·   HP {hp}", fields(desc), link)


def _nodes(raw, base, role):
    budget = 48000

    def pointer_table(start, end, offset):
        n = words(raw, start+offset)[0]
        require(n <= 4096 and start+offset+4+4*n <= end, "Part count")
        ptrs = words(raw, start+offset+4, n)+(end-start,)
        require(ptrs[0] == offset+4+n*4, "Part directory")
        for i, (p, q) in enumerate(zip(ptrs, ptrs[1:])):
            require(0 < p < q <= end-start, "Part entry extent")
            yield i, start+p, start+q

    def walk(start, end, path):
        nonlocal budget
        budget -= 1
        require(budget >= 0 and len(path) <= 32 and start+16 <= end, "Part hierarchy")
        kind, n, children, head = words(raw, start, 4)
        require(head == 16+4*children and n <= 256 and children <= 4096
                and start+head+72*n <= end, "Part tree")
        ptrs = words(raw,start+16,children)+(end-start,)
        require(ptrs[0] == head+72*n, "Part argument width")
        params = []
        for i in range(n):
            pos = start+head+i*72
            ident = words(raw, pos+4)[0]
            text = label(raw[pos+8:pos+72])
            value = unpack_from("<f" if kind in (2,3,9,16) else "<i", raw, pos)[0]
            params.append(dict(offset=base+pos, value=value, id=f"{ident:08X}", name=text))
        title = "   ·   ".join(item["name"] for item in params) or f"#{kind}"
        key = ".".join(map(str, path))
        desc = dict(type=kind, children=children, parameters=params, offsets=[base+start+p for p in ptrs[:-1]])
        yield record(key, role, base+start, f"{key}   ·   {title}", fields(desc))
        for j, (a, b) in enumerate(zip(ptrs, ptrs[1:])):
            require(0 < a < b <= end-start, "Part child")
            yield from walk(start+a, start+b, (*path,j))

    for i, start, end in pointer_table(0, len(raw), 0):
        ident, = words(raw, start)
        title = label(raw[start+4:start+68])
        flags, count = words(raw, start+68, 2)
        desc = dict(id=f"{ident:08X}", name=title, flags=flags, children=count)
        yield record(i, role+"_GROUP", base+start, title or f"#{i}", fields(desc))
        for j, p, q in pointer_table(start, end, 72):
            yield from walk(p, q, (i,j))


def _barrier(raw, base):
    from donor_cat_world import _triangles
    points = _triangles(raw)
    desc = dict(grid=words(raw, 8, 2), origin=unpack_from("<2f", raw, 16),
                step=unpack_from("<2f", raw, 24), triangles=len(points))
    yield record("H", "BARRIER", base, f"barrier_w   ·   {len(points)} △", fields(desc))
    number = 0
    for start in words(raw, 64, desc["grid"][0]*desc["grid"][1]):
        for j in range(words(raw, start)[0]):
            p = start+16+j*80
            info = dict(vertices=points[number].tolist(), flags=words(raw,p,4), tail=words(raw,p+64,4))
            yield record(number, "TRIANGLE", base+p, f"△ {number}", fields(info))
            number += 1


def data_rows(raw, base, role, name, source):
    archive = name.rsplit("/", 1)[0]
    link = _link(source, archive)
    if link == name:
        link = None
    if role == "FACIAL":
        yield from _facial(raw, base, link)
    elif role == "CHARA_SCALE":
        require(len(raw) == 20, "Character scale")
        mode, flags, joint, val, group = unpack_from("<IIIfI", raw)
        desc = dict(mode=mode, flags=flags, joint=f"{joint:08X}", scale=val, group=group)
        yield record(0, role, base, f"{joint:08X}   ·   {val:g}", fields(desc), link)
    elif role == "BREAK":
        yield from _costumes(raw, base, link)
    elif role == "PARTSBRK":
        yield from _parts_break(raw, base, link)
    elif role in ("WEAPON_PARAM", "POSINFO"):
        yield from _transform(raw, base, role, link)
    elif role == "CHARA_PARAM":
        yield from _character(raw, base, link)
    elif role in ("PARTS", "TARGET"):
        yield from _nodes(raw, base, role)
    elif role == "TUTO":
        require(len(raw) == 16, "Tutorial header")
        ident, group, pages, flags = words(raw, 0, 4)
        yield record(ident, role, base, f"#{ident}   ·   {pages}",
                     fields(dict(id=ident, group=group, pages=pages, flags=flags)))
    elif role == "STEP":
        count = words(raw, 0)[0]
        require(4+16*count == len(raw), "Logo steps")
        for j in range(count):
            p = 4+16*j
            mode, key, flags, duration = unpack_from("<IIIf", raw, p)
            desc = dict(type=mode, id=f"{key:08X}", flags=flags, duration=duration)
            yield record(j, role, base+p, f"{key:08X}   ·   {duration:g}", fields(desc))
    elif role == "barrier_w":
        yield from _barrier(raw, base)
    else:
        raise ValueError("CAT game parameters")
