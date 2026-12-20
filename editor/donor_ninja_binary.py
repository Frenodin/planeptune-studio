"""Indexed gameplay, ADV and tutorial tables from Ninja Wars CAT/0.

Count fields in retail data often leave old records at the end of a member.
Keep those ranges visible without treating them as current references.
"""
from struct import unpack_from

from action_u import words
from donor_gbin import label, require
from donor_structured import fields, record
from donor_ninja_tables import _text


def _name(raw, pos, width=32):
    return label(raw[pos:pos+width]).strip()


def _id(value):
    return f"{value:08X}"


def _link(source, target):
    options = getattr(source, "_structured_paths", {}).get(target.split("/0#")[0].lower(), ())
    return target if target in options else None


def _extra(raw, base, pos):
    require(pos <= len(raw), "Ninja record end")
    if pos < len(raw):
        n = len(raw)-pos
        yield record("–", "UNUSED", base+pos, f"{n} B", fields(dict(unused=n, end=base+len(raw))))


def _fixed(raw, base, width, offset=4, count=None):
    if count is None:
        count = words(raw, 0)[0]
    end = offset+width*count
    require(0 <= count <= 48000 and end <= len(raw), "Ninja table size")
    for j in range(count):
        yield j, offset+j*width


def _typed(raw, pos, kind):
    require(kind in (0, 1, 2, 3), "Ninja parameter type")
    if kind == 3:
        return _name(raw, pos)
    if kind == 1:
        return unpack_from("<f", raw, pos)[0]
    return unpack_from("<i", raw, pos)[0]


def _parameter(raw, base, kind):
    count = words(raw, 0)[0]
    for j, p in _fixed(raw, base, 12):
        ident, dtype = words(raw, p, 2)
        require(dtype <= 2, "Ninja scalar")
        val = _typed(raw, p+8, dtype)
        desc = dict(id=_id(ident), type=dtype, value=val)
        yield record(j, kind, base+p, f"{_id(ident)}   ·   {val:g}", fields(desc))
    yield from _extra(raw, base, 4+12*count)


def _skills(raw, base, source):
    n, duration, cost = words(raw, 0, 3)
    start = 12+4*n
    require(0 < n <= 2048 and start <= len(raw), "Skill directory")
    offsets = words(raw, 12, n)
    require(offsets[0] == 0, "Skill first")
    desc = dict(count=n, duration=duration, cost=cost, commands=[base+start+p for p in offsets])
    yield record("H", "SKILL", base, f"{n}   ·   {duration} f   ·   {cost}", fields(desc))
    for j, offset in enumerate(offsets):
        p = start+offset
        stop = start+offsets[j+1] if j+1 < n else len(raw)
        require(p+44 <= stop <= len(raw), "Skill command")
        op = _name(raw, p)
        first, last, count = unpack_from("<ffI", raw, p+32)
        q = p+44
        params = []
        for i in range(count):
            dtype, key = words(raw, q, 2)
            width = 40 if dtype == 3 else 12
            require(q+width <= stop, "Skill argument")
            params.append(dict(key=_id(key), type=dtype, offset=base+q, value=_typed(raw, q+8, dtype)))
            q += width
        require(op and (q == stop or j+1 == n), "Skill end")
        details = dict(command=op, first=first, last=last, arguments=params)
        names = [arg["value"] for arg in params if arg["type"] == 3 and arg["value"]]
        title = "   ·   ".join([op, f"{first:g} … {last:g}", *names])
        yield record(j, "SKILL_CMD", base+p, title, fields(details))
        if op == "PlayDemo" and names:
            for locale in ("en", "es", "jp", "tc"):
                link = _link(source, f"mot/demo/{locale}/{names[0]}.tdemopkg")
                if link:
                    yield record(j, "SKILL_DEMO", base+p, f"{locale}   ·   {names[0]}", link, link)
    yield from _extra(raw, base, q)


def _experience(raw, base):
    owner, count = unpack_from("<iI", raw)
    for j, p in _fixed(raw, base, 56, 8, count):
        level, delta, total, low, high, *values = words(raw, p, 14)
        require(j == level, "Experience level")
        desc = dict(id=owner, level=level, experience=delta, cumulative=total, limits=(low, high), stats=values)
        yield record(j, "LEVEL", base+p, f"Lv {level}   ·   EXP {delta}   ·   Σ {total}", fields(desc))
    yield from _extra(raw, base, 8+56*count)


def _camera(raw, base):
    count, slot, flags = words(raw, 0, 3)
    for i, p in _fixed(raw, base, 92, 12):
        key, start, end, mode, parent = unpack_from("<IffII", raw, p)
        pos = unpack_from("<8f", raw, p+20)
        text = _name(raw, p+52)
        desc = dict(slot=slot, flags=flags, key=_id(key), start=start, end=end, mode=mode,
                    parent=_id(parent), position=pos[:3], target=pos[3:6], lens=pos[6:], name=text,
                    transition=unpack_from("<2f", raw, p+84))
        yield record(i, "MINI_CAMERA", base+p, f"{_id(key)}   ·   {start:g} … {end:g}   {text}", fields(desc))
    yield from _extra(raw, base, 12+92*count)


def _minigame(raw, base, slot):
    count = words(raw, 0)[0]
    start = 16 if slot == 3 else 4
    width = (28, 56, 44, 16, 28)[slot]
    for i, p in _fixed(raw, base, width, start):
        key = words(raw, p)[0]
        if slot == 0:
            vals = dict(params=unpack_from("<6f", raw, p+4))
        elif slot == 1:
            val = unpack_from("<13f", raw, p+4)
            vals = dict(parameters=val, gravity=val[3])
        elif slot == 2:
            args = unpack_from("<4fI5f", raw, p+4)
            vals = dict(params=args[:4], points=args[4], factors=args[5:])
        elif slot == 3:
            vals = dict(maxima=words(raw, 4, 3), scores=words(raw, p+4, 3))
        else:
            vals = dict(bonuses=[unpack_from("<if", raw, p+4+j*8) for j in range(3)])
        label_ = _id(key) if slot < 3 else str(key)
        yield record(i, f"MINI_{slot}", base+p, f"#{i}   ·   {label_}", fields(dict(id=label_, **vals)))
    yield from _extra(raw, base, start+width*count)


def _effects(raw, base, role, slot):
    count = words(raw, 0)[0]
    width = 60 if role == "EffectField" else 8 if not slot else 1124
    for j, p in _fixed(raw, base, width):
        ident = _id(words(raw, p)[0])
        if role == "EffectField":
            name = _name(raw, p+4)
            vals = unpack_from("<6f", raw, p+36)
            desc = dict(id=ident, name=name, position=vals[:3], values=vals[3:])
            yield record(j, "FIELD_FX", base+p, name or ident, fields(desc))
        elif not slot:
            target = _id(words(raw, p+4)[0])
            yield record(j, "STATUS_FX", base+p, f"{ident} → {target}", fields(dict(id=ident, target=target)))
        else:
            for i in range(14):
                q = p+4+i*80
                name = _name(raw, q)
                joint = _name(raw, q+32, 16)
                pos = unpack_from("<6f", raw, q+48)
                opts = words(raw, q+72, 2)
                desc = dict(id=ident, effect=name, joint=joint, offset=pos[:3], scale=pos[3:], options=opts)
                yield record(f"{j}.{i}", "STATUS_FX", base+q, f"{ident}   ·   {name}   ·   {joint}", fields(desc))
    yield from _extra(raw, base, 4+width*count)


def _sounds(raw, base, role, slot, source):
    is_field = role == "FieldSound"
    width = (60, 44)[slot] if is_field else 40
    link = _link(source, "Sound/se_kankyo.acb" if is_field else "Sound/se_sys.acb")
    for i, p in _fixed(raw, base, width):
        ident = _id(words(raw, p)[0])
        name = _name(raw, p+(8 if is_field else 4))
        desc = dict(id=ident, name=name)
        if is_field:
            desc.update(slot=words(raw, p+4)[0], parameters=unpack_from("<5f" if not slot else "<f", raw, p+40))
        else:
            desc["flags"] = words(raw, p+36)[0]
        yield record(i, "FIELD_SOUND" if is_field else "MENU_SOUND", base+p, name or ident, fields(desc), link)
    yield from _extra(raw, base, 4+width*words(raw, 0)[0])


def _font(raw, base, locale):
    count = words(raw, 0)[0]
    for j, p in _fixed(raw, base, 152):
        name = _name(raw, p)
        values = list(unpack_from("<30i", raw, p+32))
        for index in (3, 5, 7, 11, 12, 14, 15, 16, 17, 19, 21, 23, 25):
            values[index] = unpack_from("<f", raw, p+32+index*4)[0]
        desc = dict(name=name, language=locale, slot=values[0], scale=values[3], parameters=values)
        yield record(j, "FONT_OVERRIDE", base+p, f"{locale}   ·   {name}   ·   #{values[0]}", fields(desc))
    yield from _extra(raw, base, 4+152*count)


def _tutorial(raw, base, source):
    ident = _id(words(raw, 0)[0])
    path = _name(raw, 4)
    slot, count, title = words(raw, 36, 3)
    texts = _text(source)
    heading = texts.labels(title)
    desc = dict(id=ident, path=path, slot=slot, pages=count, textID=_id(title), titles=heading)
    yield record("H", "TUTORIAL", base, heading[0] if heading else path, fields(desc))
    require(path.startswith("ui/swap/") and path.endswith(".cat") and count <= 2048, "Tutorial member")
    for j, p in _fixed(raw, base, 12, 48, count):
        slot, caption, body = words(raw, p, 3)
        titles = {v[:4]:v[4:].strip() for v in texts.labels(caption)}
        bodies = {v[:4]:v[4:].strip() for v in texts.labels(body)}
        for locale in ("en", "es", "jp", "tc"):
            archive = f"ui/{locale}/" + path[3:]
            target = f"{archive}/6#{slot+1}"
            link = target if target in source._structured_paths.get(archive.lower(), ()) else None
            code = {"jp":"jaJP", "tc":"zhTW", "en":"enUS", "es":"esES"}[locale]
            title = titles.get(code) or f"#{slot}"
            desc = dict(language=locale, page=j, slot=slot, caption=_id(caption), body=_id(body),
                        title=title, text=bodies.get(code))
            yield record(f"{j}.{locale}", "TUTORIAL_PAGE", base+p, f"{locale}   ·   {title}", fields(desc), link)
    yield from _extra(raw, base, 48+12*count)

def _facial(raw, base, role):
    defaults = unpack_from("<18i", raw)
    count = words(raw, 72)[0]
    yield record("H", role, base, f"{role}   ·   {count}", fields(dict(defaults=defaults, count=count)))
    for j, p in _fixed(raw, base, 92, 76, count):
        key, group, flag, start, end = unpack_from("<IIIff", raw, p)
        slots = unpack_from("<18i", raw, p+20)
        desc = dict(id=_id(key), group=_id(group), flags=flag, first=start, last=end, slots=slots)
        title = f"{_id(key)}   ·   " + " ".join(f"{i}={v}" for i, v in enumerate(slots) if v)
        yield record(j, role, base+p, title, fields(desc))
    yield from _extra(raw, base, 76+92*count)


def _adv_scripts(raw):
    n = words(raw, 0)[0]+1
    start = 16+n*8
    require(0 < n <= 2048 and start <= len(raw), "ADV directory")
    for j in range(n):
        pos = 16+j*8
        offset, count = words(raw, pos, 2)
        p = start+offset
        end = p+48+4*count
        expected = start+words(raw, pos+8)[0] if j+1 < n else end
        require(end == expected and end <= len(raw), "ADV entry")
        yield p, _name(raw, p, 24), _name(raw, p+24, 24), words(raw, p+48, count)


def _adv_info(raw, base, source):
    from donor_legacy_data import indexed
    ref = "binary/Adv/AdvParam.cat/0#0"
    candidates = [(a, k, i) for i, k, a, *_ in source._structured_catalog if k == ref]
    scripts = {}
    if len(candidates) == 1:
        data, _ = indexed(source, *candidates[0])
        for _, name, _, ids in _adv_scripts(data):
            if name:
                for ident in ids:
                    scripts[ident] = name
    labels = _text(source)
    for j, p in _fixed(raw, base, 40):
        key, ref, prev, number, title, a, b, c, d, slot = words(raw, p, 10)
        values = labels.labels(title)
        script = scripts.get(slot)
        link = _link(source, f"binary/Adv/tsc/{script}.tsc") if script else None
        desc = dict(id=_id(key), ref=_id(ref), previous=_id(prev), number=number, textID=_id(title),
                    text=values, flags=(a, b, c, d), slot=slot, script=script)
        yield record(j, "ADV_INFO", base+p, f"{number}   ·   " + (values[0] if values else _id(title)), fields(desc), link)
    yield from _extra(raw, base, 4+40*words(raw, 0)[0])


def _adv_params(raw, base, slot, source):
    last, a, b, c = words(raw, 0, 4)
    require(a == b == c == 0 and last < 2048, "ADV parameter header")
    yield record("H", "ADV_PARAM", base, f"#{slot}   ·   {last}", fields(dict(slot=slot, header=last)))
    if slot == 0:
        for j, (p, key, title, refs) in enumerate(_adv_scripts(raw)):
            desc = dict(name=key, title=title, indices=refs)
            link = _link(source, f"binary/Adv/tsc/{key}.tsc") if key else None
            yield record(j, "ADV_SCRIPT", base+p, title or key or f"#{j}", fields(desc), link)
        yield from _extra(raw, base, p+48+4*len(refs))
        return
    if slot in (1, 2, 4):
        # Distinguish the packed 13-position preset (#2) from the list of vectors (#1).
        width = 88 if slot == 4 else 12
        count = (len(raw)-16)//width if slot == 2 else last+1
        for j, p in _fixed(raw, base, width, 16, count):
            if slot == 4:
                vals = [unpack_from("<2f", raw, p+i*8) for i in range(11)]
                desc = dict(points=vals)
            else:
                vals = unpack_from("<3f", raw, p)
                desc = dict(xyz=vals)
            yield record(j, "ADV_POS", base+p, f"#{j}   ·   {vals[0] if slot == 4 else vals}", fields(desc))
    else:
        width = {3:64, 5:64, 6:76, 7:84, 8:64, 9:64, 10:64}[slot]
        kind = {3:"ADV_FX", 5:"ADV_BGM", 6:"ADV_SE", 7:"ADV_MOTION", 8:"ADV_REF",
                9:"ADV_JOINT", 10:"ADV_LABEL"}[slot]
        count = last+1
        for j, p in _fixed(raw, base, width, 16, count):
            title = _name(raw, p, 64)
            values = unpack_from(f"<{(width-64)//4}i", raw, p+64)
            link = None
            if slot in (5, 6) and title:
                link = _link(source, "Sound/bgm.acb" if slot == 5 else "Sound/se_adv.acb")
            yield record(j, kind, base+p, title or f"#{j}", fields(dict(name=title, options=values)), link)
    yield from _extra(raw, base, 16+width*count)


def data_rows(raw, base, name, source):
    path, slot = name.rsplit(".cat/0#", 1)
    role = path.rsplit("/", 1)[-1]
    slot = int(slot)
    if path.startswith("binary/Physics/") or role == "CharaCollision":
        from donor_ninja_physics import data_rows as physics
        return physics(raw, base, name, source)
    if role in ("CameraData", "FurinkazanBuff", "StatusEffect"):
        return _parameter(raw, base, role)
    if role == "SkillData":
        return _skills(raw, base, source)
    if role == "ExperienceData":
        return _experience(raw, base)
    if role == "MiniGameCamera":
        return _camera(raw, base)
    if role == "MiniGameParam":
        return _minigame(raw, base, slot)
    if role in ("EffectField", "EffStatusEffect"):
        return _effects(raw, base, role, slot)
    if role in ("FieldSound", "OutGameSound"):
        return _sounds(raw, base, role, slot, source)
    if path.startswith("binary/Menu/OverrideFont/"):
        return _font(raw, base, role)
    if role == "tutorial":
        return _tutorial(raw, base, source)
    if role in ("AdvCharaFacial", "AdvCharaPose"):
        return _facial(raw, base, role)
    if role == "AdvInfo":
        return _adv_info(raw, base, source)
    if role == "AdvParam":
        return _adv_params(raw, base, slot, source)
    raise ValueError("Ninja gameplay record")
