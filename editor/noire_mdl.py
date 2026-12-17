"""Bounded Hyperdevotion MDL reader shared by mesh and node previews."""
import io
import struct
from noire import check, directory, words


def tables(raw):
    pos = 0
    chunks = {}
    while pos < len(raw)-4:
        check(pos+16 <= len(raw)-4 and len(chunks) < 12, "MDL header")
        tag = raw[pos:pos+8].rstrip(b" ").decode("ascii")
        n, = words(raw, pos+8)
        check(tag not in chunks and 16 <= n <= len(raw)-pos-4, "MDL block")
        chunks[tag] = raw[pos:pos+n]
        pos += (n+3) & ~3
    check(pos == len(raw)-4 and raw[pos:] == bytes(4), "MDL size")
    parts = tuple(chunks)
    start = ("Controll", "Texture", "Node")
    end = ("Mesh", "DrawList", "Group")
    check(parts in (start+end, start+end+("Camera",),
                     start+("Material", "Effect")+end,
                     start+("Material", "Grid", "EyeColl", "Effect")+end), "MDL sections")
    check(len(chunks["Node"]) >= 20 + 196*words(chunks["Node"], 12)[0], "Node size")
    if "Material" in chunks:
        for tag, stride in (("Material", 56), ("Effect", 328)):
            check(len(chunks[tag]) == 16 + stride*words(chunks[tag], 12)[0], tag)
    else:
        for tag in ("Mesh", "DrawList", "Texture"):
            check(len(chunks[tag]) == 16 and words(chunks[tag], 12)[0] == 0, tag)
    return chunks


def color_index(chunks, material):
    # A material holds an effect ID. Several effects can use the same texture.
    m, e = chunks["Material"], chunks["Effect"]
    check(0 <= material < words(m, 12)[0], "MDL material")
    effect, = words(m, 16+56*material+48)
    check(effect < words(e, 12)[0], "MDL effect")
    pos = 16+328*effect
    if not words(e, pos)[0] & 2:
        return None
    tid, = words(e, pos+88)
    check(tid < words(chunks["Texture"], 12)[0], "MDL texture ID")
    return tid


def member(raw, archive, name):
    key, sep, ordinal = name.rpartition("#")
    check(sep and ordinal.isdecimal() and len(ordinal) <= 6 and archive.lower().endswith(".pck"), "PCK member")
    for entry in directory(io.BytesIO(raw), len(raw)):
        i, file, _, _, packed = entry
        if i == int(ordinal):
            check(not packed and key == archive+"/"+file.replace("\\", "/").lstrip("/")
                  and key.lower().endswith(".mdl"), "PCK entry")
            return entry
    raise ValueError("Hyperdevotion Noire · PCK index")


def node_files(source):
    # Check only small MDL entries. Do not copy model payloads into the search index.
    for path in (source.root/"Model").rglob("*.pck"):
        archive = path.relative_to(source.root).as_posix()
        try:
            with source.path(archive).open("rb") as stream:
                for i, file, start, n, packed in directory(stream, path.stat().st_size):
                    if packed or not file.lower().endswith(".mdl") or n > 65536:
                        continue
                    stream.seek(start)
                    t = tables(stream.read(n))
                    if "Material" in t:
                        continue
                    key = archive+"/"+file.replace("\\", "/").lstrip("/")+f"#{i}"
                    yield dict(kind="cameraNodes" if "Camera" in t else "effectNodes", path=key)
        except (OSError, ValueError):
            # A damaged archive must not hide valid sets in other archives.
            continue


def node_rows(source, archive, name):
    import numpy as np
    raw = source.read(archive)
    _, _, start, n, _ = member(raw, archive, name)
    check(n <= 65536, "MDL nodes")
    chunks = tables(raw[start:start+n])
    check("Material" not in chunks, "MDL has a mesh")
    node = chunks["Node"]
    size, = words(node, 12)
    cam = words(chunks["Camera"], 12)[0] if "Camera" in chunks else -1
    check(1 <= size <= 256 and cam < size, "MDL node count")
    parents = {}
    pending = [(0, -1)]
    while pending:
        i, parent = pending.pop()
        if i == -1:
            continue
        check(0 <= i < size and i not in parents, "MDL node hierarchy")
        parents[i] = parent
        child, sibling = struct.unpack_from("<ii", node, 20+196*i+52)
        pending.extend(((sibling, parent), (child, i)))
    check(len(parents) == size, "MDL disconnected node")
    base = start + len(chunks["Controll"]) + len(chunks["Texture"])
    for i in range(size):
        k = 20+196*i
        label = node[k:k+48].partition(b"\0")[0].decode("cp932")
        inverse = np.frombuffer(node, "<f4", 16, k+132).reshape(4,4).T
        check(np.isfinite(inverse).all() and np.allclose(inverse[3], [0,0,0,1])
              and abs(np.linalg.det(inverse)) > 1e-12, "MDL node transform")
        xyz = np.linalg.inv(inverse.astype(float))[:3,3]
        yield dict(key=str(i), kind="camera" if i == cam else "node", text=label,
                   offset=base+k, fields="\n".join(f"{axis}   {v:.6g}" for axis,v in zip("XYZ", xyz)),
                   parent=parents[i])


def map_layers(objects):
    """Keep broad backdrop shells and walkable overlays selectable in the orbit viewer."""
    import numpy as np
    bounds = [(v["vertices"].min(0), v["vertices"].max(0)) for _, v, _ in objects]
    center = np.median([(low+high)*.5 for low,high in bounds], axis=0)
    span = np.median([high-low for low,high in bounds], axis=0)
    layers = []
    for (_, view, _), (low, high) in zip(objects, bounds):
        size = high-low
        if view["mdlFlags"] == 49:
            layer = "noire_surface"
        elif ((low < center).all() and (high > center).all() and
              min(size) >= 15 and (size > 2*span).all()):
            layer = "noire_backdrop"
        else:
            layer = "noire_stage"
        layers.append(layer)
    # A distant flat base can share the backdrop texture and dominate the camera framing.
    shells = {bindings["main"] for (_, _, bindings), layer in zip(objects, layers)
              if layer == "noire_backdrop" and "main" in bindings}
    for i, (_, _, bindings) in enumerate(objects):
        size = bounds[i][1]-bounds[i][0]
        if (bindings.get("main") in shells and size[1] < 3 and
                size[0] > max(30, 2*span[0]) and size[2] > max(30, 2*span[2])):
            layers[i] = "noire_backdrop"
    return layers if "noire_stage" in layers else ["noire_stage"]*len(objects)
