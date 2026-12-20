"""Read the legacy Direct3D and Vita shader metadata without executing shader code."""
from collections import Counter
import io
from struct import unpack_from

from action_u import directory, words
from donor_gbin import require
from donor_structured import fields, record


def _str(raw, pos):
    require(0 <= pos < len(raw), "Shader name offset")
    end = raw.index(0, pos, min(pos+1024, len(raw)))
    return raw[pos:end].decode("ascii")


def _ctab(data, base, slot):
    stage, token = words(data, 0, 2)
    end = 8+((token >> 16) & 32767)*4
    require(stage in (0xfffe0300, 0xffff0300) and token & 65535 == 65534 and end <= len(data)-4
            and data[8:12] == b"CTAB" and data[-4:] == b"\xff\xff\0\0", "D3D shader")
    raw = data[12:end]
    header, compiler, version, count, table, flags, target = words(raw, 0, 7)
    require(version == stage and header == 28 and count <= 4096 and table+20*count <= len(raw),
            "D3D constant table")
    title = _str(raw, target)
    pos = end
    opcodes = Counter()
    while pos < len(data)-4:
        token = words(data, pos)[0]
        opcode = token & 65535
        width = ((token >> 16) & 32767) if opcode == 65534 else ((token >> 24) & 15)
        opcodes[opcode] += 1
        pos += 4*(1+width)
    require(pos == len(data)-4, "D3D instructions")
    desc = dict(slot=slot, shader=title, bytes=len(data), compiler=_str(raw, compiler), flags=flags,
                constants=count, instructions=sum(opcodes.values()), opcodes=dict(opcodes.most_common()))
    yield record(slot, "CTAB", base, f"#{slot}   ·   {title}   ·   {count}", fields(desc))
    for j in range(count):
        p = table+20*j
        name, kind, reg, n, _, shape, default = unpack_from("<I4H2I", raw, p)
        require(shape+16 <= len(raw), "D3D parameter")
        category, dtype, rows, columns, elements, members, names = unpack_from("<6HI", raw, shape)
        require(not members and not default, "D3D uniform layout")
        key = _str(raw, name)
        prefix = ("b", "i", "c", "s")[kind]
        desc = dict(shader=title, slot=slot, name=key, register=reg, count=n, registerType=kind,
                    category=category, type=dtype, rows=rows, columns=columns, elements=elements)
        yield record(f"{slot}.{j}", "UNIFORM", base+12+p, f"{key}   ·   {prefix}{reg} × {n}", fields(desc))


def _d3d(raw, base):
    for kind, j, p, n in directory(io.BytesIO(raw), len(raw)):
        require(kind == 0, "Shader directory")
        yield from _ctab(raw[p:p+n], base+p, j)


def _gxp(raw, base, title, slot):
    require(len(raw) >= 128 and raw[:4] == b"GXP\0", "Vita shader")
    version, size, a, b, flags, mode, _, _, count, offset = words(raw, 4, 10)
    table = 40+offset
    require(version == 0x3500501 and 0 <= len(raw)-size < 16 and count <= 4096
            and table+16*count <= size, "GXP table")
    stage = "PS" if flags & 1 else "VS"
    desc = dict(version=f"{version:08X}", stage=stage, name=title, index=slot, size=size, flags=flags,
                mode=mode, parameters=count, parameterOffset=base+table, identifiers=(a,b))
    yield record(slot, "GXP", base, f"{title}   ·   {stage} #{slot}   ·   {count}", fields(desc))
    for j in range(count):
        pos = table+j*16
        offset, descriptor, elements, resource = words(raw, pos, 4)
        name = _str(raw[:size], pos+offset)
        desc = dict(name=name, shader=title, slot=slot, category=descriptor & 15, type=descriptor >> 4 & 15,
                    components=descriptor >> 8 & 15, container=descriptor >> 12 & 15,
                    semantic=descriptor >> 16, elements=elements, resourceIndex=resource)
        yield record(f"{slot}.{j}", "GXP_PARAM", base+pos, f"{name}   ·   #{resource} × {elements}", fields(desc))


def _vita(raw, base, title):
    if raw[:4] == b"GXP\0":
        yield from _gxp(raw, base, title, 0)
        return
    n = unpack_from("<H", raw)[0]
    p = (2+2*n+15) & ~15
    require(0 < n <= 256 and p <= len(raw), "GXP count")
    for j, width in enumerate(unpack_from(f"<{n}H", raw, 2)):
        require(width % 16 == 0 and p+width <= len(raw), "GXP section size")
        yield from _gxp(raw[p:p+width], base+p, title, j)
        p += width
    require(p == len(raw), "GXP length")


def data_rows(raw, base, role, name, source):
    if "/9#" in name:
        yield from _vita(raw, base, role)
        return
    path, slot = name.split("#")
    shift = 1 if source.game == 8 else 0
    section = int(slot)-shift
    if section in (0, 1):
        yield from _d3d(raw, base)
    elif section == 2:
        require(len(raw) % 20 == 0, "Shader labels")
        vs = f"{path}#{shift}"
        ps = f"{path}#{shift+1}"
        for j, p in enumerate(range(0, len(raw), 20)):
            vert, aux1, pixel, aux2, x, y, tag, a, b = unpack_from("<6h4s2H", raw, p)
            title = tag.rstrip(b"\0").decode("ascii")
            desc = dict(name=title, vertex=vert, pixel=pixel, options=(aux1, aux2, x, y, a, b))
            yield record(j, "SHADER_VS", base+p, f"{title}   ·   VS #{vert}", fields(desc), vs)
            yield record(j, "SHADER_PS", base+p+4, f"{title}   ·   PS #{pixel}", fields(desc), ps)
    elif section == 3:
        require(len(raw) == 480, "Pixel shader modes")
        for j, value in enumerate(words(raw, 0, 120)):
            yield record(j, "PS_MODE", base+4*j, f"PS #{j}   ·   {value}", fields(dict(slot=j, mode=value)),
                         f"{path}#{shift+1}")
    elif section == -1:
        require(len(raw) == 2880, "Scene shader presets")
        for j, p in enumerate(range(0, len(raw), 80)):
            groups = [unpack_from("<4f", raw, p+16*i) for i in range(5)]
            yield record(j, "SHADER_PRESET", base+p, f"#{j}   ·   {groups[0]}", fields(dict(vectors=groups)))
    else:
        raise ValueError("CAT shader")
