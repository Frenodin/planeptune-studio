"""Inspect DXBC stage signatures, register bindings and uniforms without running shaders."""
from collections import Counter
from struct import unpack_from

from action_u import words
from donor_gbin import require
from donor_structured import fields, record


def _text(data, pos):
    require(0 <= pos < len(data), "Shader string")
    end = data.index(0, pos, min(pos+1024, len(data)))
    return data[pos:end].decode("ascii")


def _signature(section, data, base):
    count, start = words(data, 0, 2)
    require(start == 8 and start+count*24 <= len(data), "Shader signature")
    for j in range(count):
        pos = start+24*j
        name, index, system, kind, reg, masks = words(data, pos, 6)
        name = _text(data, name)
        info = dict(semantic=name, index=index, register=reg, system=system, type=kind,
                    mask=masks & 255, used=(masks >> 8) & 255)
        yield record(j, section, base+pos, f"{name}{index}   ·   r{reg}", fields(info))


def _resources(data, base):
    buffers, start, count, table, stage, flags, compiler = words(data, 0, 7)
    require(data[28:32] == b"RD11" and table+count*32 <= len(data)
            and start+buffers*24 <= len(data), "Shader reflection")
    desc = dict(compiler=_text(data, compiler), stage=f"{stage:08X}", flags=flags,
                buffers=buffers, resources=count)
    yield record("H", "RDEF", base, desc["compiler"], fields(desc))
    for j in range(count):
        pos = table+32*j
        name, kind, result, dim, samples, slot, n, flags = words(data, pos, 8)
        name = _text(data, name)
        desc = dict(name=name, type=kind, result=result, dimension=dim, samples=samples,
                    slot=slot, count=n, flags=flags)
        yield record(j, "SHADER_BIND", base+pos, f"{name}   ·   #{slot} × {n}", fields(desc))
    for j in range(buffers):
        pos = start+24*j
        name, n, entries, length, flags, kind = words(data, pos, 6)
        title = _text(data, name)
        require(entries+n*40 <= len(data), "Shader variable directory")
        desc = dict(name=title, count=n, size=length, flags=flags, type=kind)
        yield record(j, "CBUFFER", base+pos, f"{title}   ·   {length} B", fields(desc))
        for i in range(n):
            pos = entries+40*i
            ident, off, size, mode, shape, default, tex, tex_n, samp, samp_n = words(data, pos, 10)
            var = _text(data, ident)
            require(shape+16 <= len(data) and off+size <= length, "Shader variable")
            cat, dtype, rows, cols, array, members, names = unpack_from("<6HI", data, shape)
            desc = dict(buffer=title, name=var, offset=off, bytes=size, flags=mode, type=dtype,
                        category=cat, rows=rows, columns=cols, array=array, members=members)
            if members:
                require(names+12*members <= len(data), "Shader struct")
                detail = []
                for item in range(members):
                    slot, fmt, at = words(data, names+item*12, 3)
                    detail.append(dict(name=_text(data, slot), typeOffset=base+fmt, offset=at))
                desc["fields"] = detail
            if default:
                require(default+size <= len(data), "Shader defaults")
                desc["defaultWords"] = words(data, default, size//4)
            if tex_n:
                desc.update(texture=tex, textures=tex_n)
            if samp_n:
                desc.update(sampler=samp, samplers=samp_n)
            yield record(f"{j}.{i}", "UNIFORM", base+pos, f"{title}.{var}   ·   {rows}×{cols}", fields(desc))


def _program(data, base):
    code, length = words(data, 0, 2)
    require(length*4 == len(data), "Shader bytecode length")
    model = f"{(code >> 4) & 15}.{code & 15}"
    kind = {0:"PS", 1:"VS", 2:"GS", 3:"HS", 4:"DS", 5:"CS"}.get(code >> 16)
    require(kind, "Shader stage")
    pos = 2
    count = Counter()
    while pos < length:
        token = words(data, 4*pos)[0]
        op = token & 2047
        width = words(data, 4*pos+4)[0] if op == 53 else (token >> 24) & 127
        require(0 < width <= length - pos, "Shader instruction")
        count[op] += 1
        pos += width
    desc = dict(stage=kind, model=model, words=length, instructions=sum(count.values()),
                opcodes=dict(count.most_common()))
    yield record(kind, "SHEX", base, f"{kind} {model}   ·   {length} DWORD", fields(desc))


def dxbc(raw, base, title):
    require(raw[:4] == b"DXBC", "DXBC")
    version, size, n = words(raw, 20, 3)
    require(version == 1 and size == len(raw) and 0 < n <= 256, "DXBC size")
    end = 32+4*n
    for j, p in enumerate(words(raw, 32, n)):
        require(end <= p <= len(raw)-8, "DXBC offset")
        name = raw[p:p+4].decode("ascii")
        length = words(raw, p+4)[0]
        start = p+8
        end = start+length
        require(end <= len(raw), "DXBC chunk")
        block = raw[start:end]
        offset = base+start
        desc = dict(shader=title, chunk=name, offset=offset, size=length)
        if name == "STAT":
            stats = words(block, 0, length//4)
            desc.update(instructions=stats[0], temporaryRegisters=stats[1], definitions=stats[2],
                        declarations=stats[3], statistics=stats)
        elif name == "SPDB" and block.startswith(b"Microsoft C/C++ MSF 7.00"):
            page, free, pages, directory, _, address = words(block, 32, 6)
            desc.update(pageBytes=page, pages=pages, directoryBytes=directory, pageIndex=address)
        yield record(j, "DXBC", base+p, f"{title}   ·   {name}   ·   {length} B", fields(desc))
        if name == "RDEF":
            yield from _resources(block, offset)
        elif name in ("ISGN", "OSGN"):
            yield from _signature(name, block, offset)
        elif name == "SHEX":
            yield from _program(block, offset)
    require(end == len(raw), "DXBC end")


def data_rows(raw, base, name, source=None):
    if raw[:4] == b"DXBC":
        yield from dxbc(raw, base, name.rsplit("/", 1)[-1])
        return
    require(raw[:4] == b"TSHD", "Ninja shader")
    version, count, table, end = words(raw, 4, 4)
    require(version == 1 and table == 32 and 0 < count <= 4096 and end == table+32*count,
            "TSHD header")
    for j in range(count):
        p = table+32*j
        code, mode, flags, pos, size = unpack_from("<4s4I", raw, p)
        require(end <= pos < pos+size <= len(raw), "TSHD directory")
        title = code.decode("ascii") + f" #{mode}"
        desc = dict(shader=title, mode=mode, flags=flags, offset=base+pos, bytes=size)
        yield record(j, "TSHD", base+p, title, fields(desc))
        end = pos+size
        yield from dxbc(raw[pos:end], base+pos, title)
