"""Read-only Virtual Stars MDL previews for static attachments, map objects and patch models."""
import re
import struct
from PIL import Image
from classic_world import png
from virtual_stars import check, texture
from virtual_stars_mesh import decode, material_paths
from virtual_world import geometry, key


def colours(mdc):
    """Read each MDC material's own name and sampler list, preserving empty slots."""
    check(len(mdc) >= 48, "MDC header")
    size, count, params, strings = struct.unpack_from("<4I", mdc)
    check(0 < count <= 64 and 0 < size <= 8192 and 0 < strings <= 1 << 20 and
          48 + size + 52 * count + params + strings == len(mdc), "MDC size")
    labels = mdc[48:48+size]
    names = labels.rstrip(b"\0").split(b"\0")
    check(len(names) == count == len(set(names)), "MDC names")
    table = mdc[-strings:]
    slots = []
    for i, label in enumerate(names):
        offset, _, _, _, shader = struct.unpack_from("<5I", mdc, 48 + size + 52 * i)
        check(re.fullmatch(rb"[\w.-]{1,128}", label) and labels.startswith(label + b"\0", offset)
              and shader < strings, "MDC slot")
        fields = table[shader:shader+512].split(b"\0", 3)
        check(fields[0] == b"GxShader/shader_5_0/model" and len(fields) >= 3, "MDC shader")
        if fields[1] == b"gColorMapSampler":
            slots.append(None)
        else:
            check(len(fields) == 4 and fields[2] == b"gColorMapSampler" and
                  re.fullmatch(rb"(?:PATCH/JP/1\d\d/)?MODEL/(?:MAP|ATTACH|CHARA)/[\w/]+_c", fields[1]),
                  "MDC colour reference")
            slots.append(fields[1].decode("ascii"))
    return slots


def namespace(i):
    return f"PATCH/JP/{100+i}/" if 1 <= i <= 10 else ""


def lookup(source, i, name, kind):
    wanted = key(name)
    ids = [j for j, row in enumerate(source.table(i)[1]) if row[2] == kind and row[4] == wanted]
    return ids[0] if len(ids) == 1 else None


def descriptor(source, i, j, path, mdc):
    """Resolve unbound samplers from the SSKK of exactly this MDL and ordered slot list."""
    rows = source.table(i)[1]
    expected = key(namespace(i) + path.removesuffix(".mdl"))
    check(j >= 2 and [r[2] for r in rows[j-2:j+1]] == ["bin", "mdc", "mdl"] and
          all(r[4] == expected for r in rows[j-2:j+1]), "SSKK identity")
    base = source.read(i, j-1, "mdc")
    size = struct.unpack_from("<I", mdc)[0]
    check(mdc[:8] == base[:8] and mdc[48:48+size] == base[48:48+size], "SSKK slot order")
    labels = material_paths(base, source.read(i, j-2, ""), path)
    return [namespace(i) + name[:-4] if name.endswith(".dds") else None for name in labels]


def patch_slots(source, i, j, mdc, slots):
    # Some patch MDLs omit SSKK. A fully qualified colour path identifies the
    # original archive. Verify both model keys before reading that descriptor.
    links = {m.groups() for name in slots if name and
             (m := re.fullmatch(r"PATCH/JP/1(\d\d)/MODEL/CHARA/(C\d{3})/TEXTURE/[\w/]+", name))}
    if len(links) != 1:
        return slots
    number, code = links.pop()
    owner = int(number)
    path = f"MODEL/CHARA/{code}/{code}"
    if not 0 < owner < i <= 10 or key(namespace(i) + path) != source.table(i)[1][j][4]:
        return slots
    try:
        member = lookup(source, owner, namespace(owner) + path, "mdl")
        if member is None:
            return slots
        refs = descriptor(source, owner, member, path + ".mdl", mdc)
    except (OSError, ValueError):
        return slots
    if any(v and v != ref for v, ref in zip(slots, refs)):
        return slots
    return refs


def colour_image(raw):
    """Validate square BC1/BC3 mip chains including the sub-block tail."""
    check(len(raw) >= 12, "TEX header")
    x, y, fmt, zero = struct.unpack_from("<HHII", raw)
    n = fmt >> 28
    if n == 1:
        return texture(raw)
    mode = {0x0d004012: 1, 0x0d204012: 3}.get(fmt & 0x0ffff0ff)
    check(mode and 5 <= n <= 12 and ((fmt >> 8) & 15) == n and not zero and x == y == 1 << (n-1),
          "TEX mip layout")
    block = 8 if mode == 1 else 16
    check(len(raw) == 12 + block * sum(max(1, x >> (k+2))**2 for k in range(n)), "TEX mip size")
    return Image.frombytes("RGBA", (x, y), raw[12:12+block*(x//4)**2], "bcn", mode)


def preview_object(source, i, j, path, raw):
    rows = source.table(i)[1]
    check(1 <= j < len(rows) and rows[j-1][2] == "mdc" and rows[j][2] == "mdl"
          and rows[j-1][4] == rows[j][4] and len(raw) >= 52, "MDC identity")
    mdc = source.read(i, j-1, "mdc")
    slots = colours(mdc)
    if path.startswith("MODEL/ATTACH/"):
        check(key(namespace(i) + path.removesuffix(".mdl")) == rows[j][4], "attachment key")
        if None in slots:
            refs = descriptor(source, i, j, path, mdc)
            slots = [slot or ref for slot, ref in zip(slots, refs)]
        view = geometry(raw, attachment=bool(struct.unpack_from("<I", raw, 8)[0]), preview=True)
        check(all(k < len(slots) for k in view["parts"]), "attachment materials")
    else:
        check(path == f"{rows[j][4]:08x}-{rows[j][5]:08x}.mdl", "MDL identity")
        if None in slots:
            slots = patch_slots(source, i, j, mdc, slots)
        world = any(name and "MODEL/MAP/" in name for name in slots)
        text, pal, n, _, _, skin, shapes, draws = struct.unpack_from("<8I", raw)
        records = 52 + text + pal + 192 * n + 384 * shapes
        check(skin == 2 and 0 < draws <= 64 and records + 56 * draws <= len(raw)
              and all(struct.unpack_from("<I",raw, records + 56*k + 28)[0] == 1 for k in range(draws)),
              "skinned MDL indices")
        view = decode(raw, False, range(len(slots)), preview=True, world=world)
    images = {}
    cache = {}
    for index in view["parts"]:
        name = slots[index]
        if not name:
            continue
        owner = int(name[10:12]) if name.startswith("PATCH/JP/1") else i
        if owner != i and not 0 < owner < i <= 10:
            continue
        if name not in cache:
            try:
                member = lookup(source, owner, name, "tex")
                if member is not None:
                    cache[name] = png(colour_image(source.read(owner, member, "tex")))
            except (OSError, ValueError):
                continue
        if name in cache:
            images[index] = cache[name]
    return view, images


def surface(source,i,j):
    from virtual_stars_material import materials
    from virtual_nodes import SIZES,controls
    raw = source.read(i,j,"mdl")
    if len(raw) in SIZES:
        controls(raw)
        raise ValueError("Virtual Stars · camera controls")
    labels = materials(source,i,j,raw)
    text,palette,n = struct.unpack_from("<3I",raw)
    if palette:
        view = decode(raw,False,range(len(labels)),preview=True,world=True)
    else:
        pos = 52+text+192*n+384*struct.unpack_from("<I",raw,24)[0]
        check(pos+56<=len(raw),"MDL record")
        long_uv = n>0 and struct.unpack_from("<I",raw,pos+16)[0]==92
        view = geometry(raw,attachment=bool(n),preview=long_uv)
    check(view["parts"].keys()<=labels.keys(),"material ID")
    return view,{k:labels[k] for k in view["parts"]}


def slots(source,archive,name,index):
    i,j,_ = source.resolve(archive,name,index,("mdl",))
    view,labels = surface(source,i,j)
    return [dict(name=labels[k][0],triangles=len(f),images=[a["path"] for a in labels[k][1] if a["role"]!="constant"])
            for k,f in view["parts"].items()]


def preview(source,archive,name,index):
    from donor_model import pack
    from virtual_stars_material import colour
    i,j,_ = source.resolve(archive,name,index,("mdl",))
    view,labels = surface(source,i,j)
    links,images,by_name = {},{},{}
    for k,(label,refs) in labels.items():
        check(refs,"material")
        path = refs[0]["path"]
        links[label] = path
        by_name[label] = [r for r in refs if r["role"]!="constant"]
        if path not in images:
            images[path] = png(colour(source,refs))
    view["parts"] = {labels[k][0]:f for k,f in view["parts"].items()}
    report = pack([(name,view,links)],images)
    for part in report["meshes"][0]["parts"]:
        part["sourceMaps"] = by_name[part["sourcePart"]]
    return report
