"""Ninja Wars attachment chains, constraint tables and collision volumes."""
from struct import unpack_from

from action_u import words
from donor_gbin import label, require
from donor_structured import fields, record


def _rid(value):
    return f"{value:08X}"


def _model(source, name):
    from donor_legacy_rig import _rigs
    if "/cate/" in name:
        return None, {}
    stem = name.split("/")[-2][:-4]
    target = f"mdl/tmd/{stem}.tmd2"
    rigs = _rigs(source, target)
    if len(rigs) != 1:
        return None, {}
    rig = rigs[0]
    return rig.name, {ident: i for i, ident in enumerate(rig.ids)}


def chains(raw, base, name, source):
    version, dt, count, edges, groups, start, table = words(raw, 0, 7)
    if version == 0:
        require(len(raw) == 156 and not any(raw), "Physics empty preset")
        yield record(0, "PHYSICS", base, "0", fields(dict(chains=0, nodes=0, constraints=0)))
        return
    require(version == 100 and 0 < groups <= 32 and start == 1884 and table == start+count*12
            and table+edges*16 == len(raw) and edges+count < 48000, "Physics extent")
    lengths = words(raw, 28, groups)
    require(sum(lengths) == count, "Physics chain sizes")
    link, joints = _model(source, name)
    desc = dict(version=version, step=unpack_from("<f", raw, 4)[0], chains=lengths, nodes=count,
                constraints=edges, nodeOffset=base+start, constraintOffset=base+table)
    yield record(0, "PHYSICS", base, f"{groups}   ·   {count}   ·   {edges}", fields(desc), link)
    for i in range(4):
        origin = 156+i*432
        for j in range(4):
            p = origin+j*104
            v = words(raw, p, 26)
            f = unpack_from("<26f", raw, p)
            desc = dict(indices=unpack_from("<4H", raw, p), joint=_rid(v[2]), factors=f[3:7],
                        modes=v[7:9], interval=f[9:12], flags=v[12:16], angles=f[16:19], values=v[19:])
            if j == 3:
                desc.update(options=words(raw, origin+416, 3), mask=list(raw[origin+428:origin+432]))
            yield record(f"{i}.{j}", "PHYS_PROFILE", base+p, f"#{i}.{j}   ·   {f[17]:g}° … {f[18]:g}°",
                         fields(desc))
    pos = start
    for chain, n in enumerate(lengths):
        for j in range(n):
            key, mode, state = words(raw, pos, 3)
            slot = joints.get(key)
            desc = dict(chain=chain, node=j, joint=_rid(key), modelIndex=slot, mode=mode, state=state)
            title = f"{chain}.{j}   ·   {_rid(key)}" + (f"   ·   #{slot}" if slot is not None else "")
            yield record(f"{chain}.{j}", "PHYS_JOINT", base+pos, title, fields(desc), link if slot is not None else None)
            pos += 12
    for i in range(edges):
        p = table+i*16
        a, b, x, y, *options = unpack_from("<8H", raw, p)
        require(a < groups and x < groups and b < lengths[a] and y < lengths[x], "Physics endpoint")
        desc = dict(first=(a, b), second=(x, y), options=options)
        yield record(i, "PHYS_EDGE", base+p, f"{a}.{b} → {x}.{y}   ·   {options}", fields(desc))


def volumes(raw, base, name, source):
    n = words(raw, 0)[0]
    require(n <= 45000 and 4+44*n == len(raw), "Physics volumes")
    if not n:
        yield record(0, "PHYS_VOLUME", base, "0", fields(dict(count=0)))
        return
    link, joints = _model(source, name)
    for i in range(n):
        pos = 4+44*i
        group, kind, a, b, radius, *rest = unpack_from("<hHII7fI", raw, pos)
        desc = dict(group=group, type=kind, first=_rid(a), second=_rid(b),
                    modelIndices=(joints.get(a), joints.get(b)), radius=radius,
                    offsetA=rest[:3], offsetB=rest[3:6], flags=rest[6])
        target = link if a in joints or b in joints else None
        title = f"{_rid(a)}" + (f"   ·   {_rid(b)}" if b else "") + f"   ·   R {radius:g}"
        yield record(i, "PHYS_VOLUME", base+pos, title, fields(desc), target)


def collision(raw, base):
    n = words(raw, 0)[0]
    require(n <= 45000 and 4+n*164 <= len(raw), "CharaCollision")
    for j in range(n):
        p = 4+j*164
        v = words(raw, p, 41)
        f = unpack_from("<41f", raw, p)
        part = label(raw[p+48:p+80]).strip()
        joint = label(raw[p+80:p+112]).strip()
        desc = dict(id=_rid(v[0]), group=v[1], type=v[2], dimensions=f[3:5], flags=v[5:8],
                    factors=f[8:10], slots=v[10:12], part=part, joint=joint, enabled=v[28],
                    position=f[29:32], rotation=f[32:36], mode=v[36], scale=f[37:40], last=v[40])
        yield record(j, "CHAR_COLLISION", base+p, f"{part}   ·   {joint}   ·   {f[3]:g} × {f[4]:g}", fields(desc))
    if 4+n*164 < len(raw):
        start = 4+n*164
        yield record(n, "UNUSED", base+start, f"{len(raw)-start} B", fields(dict(count=n, unused=len(raw)-start)))


def data_rows(raw, base, name, source):
    if name.startswith("binary/Chara/CharaCollision.cat/0#"):
        return collision(raw, base)
    if name.endswith("#1"):
        return volumes(raw, base, name, source)
    require(name.endswith("#0"), "Physics slot")
    return chains(raw, base, name, source)
