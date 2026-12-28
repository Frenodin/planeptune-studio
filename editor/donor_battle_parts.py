"""Read MGP2, CWD and TI resources in PAC, CPK and nested CL3 collections.

Original authoring paths are labels only. Resolve an explicit filename against
the parent's own archive and directory. No path from a payload is opened.
"""
import math
import re
from struct import unpack_from
from typing import NamedTuple

import numpy as np

from donor_gbin import label, require
from donor_legacy_tables import sfo, ssa
from donor_structured import record
from editor_text import tr


_GAMES = (1, 2, 3, 4, 5, 15, 16, 17)
_KEY = r"(?:0|[1-9][0-9]{0,4})"
_ADDRESS = re.compile(r"([^@]+)@(model|data)/("+_KEY+r"(?:\."+_KEY+r")?)\.(mgp2|cwd|ti)")
_TEXTURES = (".dds", ".bmp", ".png", ".tid")


def supported(game, name):
    child = _ADDRESS.fullmatch(name)
    if child:
        name, action, _, ext = child.groups()
        if game not in _GAMES or action == "model" and ext != "mgp2":
            return False
    path, sep, row = name.lower().partition("#")
    if game in (15, 16, 17):
        if not sep or not re.fullmatch(r"0|[1-9][0-9]{0,8}", row):
            return False
    elif sep:
        return False
    if "@" in path or "\\" in path or ":" in path or set(path.split("/")) & {"", ".", ".."}:
        return False
    if child:
        return path.endswith(".cl3")
    if game == 3:
        return path.endswith(".ssa.bak")
    if game == 2 and path == "sce_sys/param.sfo.backup":
        return True
    return game in (2, 4, 17) and path.endswith((".mgp2", ".cwd", ".ti"))


class _Ref(NamedTuple):
    path: str
    index: int
    original: str
    target: int = -1


def _leaf(name):
    leaf = name.replace("\\", "/").rsplit("/", 1)[-1]
    require(leaf and leaf not in (".", "..") and leaf.isprintable()
            and not set(leaf) & set(":#@"), "Effect filename")
    return leaf


class _Part:
    def __init__(self, source, archive, name, index):
        from donor_model import ism_source
        require(supported(source.game, name), "Battle part")
        self.raw, self.paths, self.read = ism_source(source, archive, name, index)
        self.archive = archive
        self.source = source
        self.name = name.partition("#")[0].lower()
        self.root = self.name.rpartition("/")[0]
        self.root += "/" if self.root else ""
        if source.game == 17:
            arc, = (key for key, path in source.archives.items() if path.name == archive)
            self.table = source.table(arc)

    def neighbour(self, original, slot):
        key = _leaf(original).lower()
        stem, sep, ext = key.rpartition(".")
        require(sep and stem and ext in ("dds", "bmp", "png", "tid", "mgp2", "ti", "acb"), "Effect file type")
        key = self.root+(stem+".tid" if ext in ("dds", "bmp", "png") else key)
        if key not in self.paths:
            return None
        if self.source.game == 17:
            actual = self.paths[key]
            row, index, _, _, size = self.table[actual]
            return _Ref(actual+"#"+str(row), index, original) if size else None
        items = [e for e in self.paths[key] if e.archive == self.archive and e.size]
        require(len(items) <= 1, "Ambiguous PAC effect")
        if items:
            return _Ref(items[0].name, items[0].index, original)

    def texture(self, ref):
        from donor_ism_materials import _decode
        require(ref and ref.path.partition("#")[0].lower().endswith(".tid"), "Effect TID")
        return _decode(self.read(ref.path.partition("#")[0].lower()), self.source.game)


class _Embedded:
    """Keep FILE_LINK coordinates local even when a sibling repeats a filename."""

    def __init__(self, source, name, index, prefix, data, files, links, item):
        require(item.length <= 8 << 20, "Embedded effect size")
        self.source = source
        self.name = item.name.lower()
        self.raw = data[item.offset:item.offset+item.length]
        self.parent = name
        self.index = index
        self.prefix = prefix
        self.data = data
        self.files = files
        self.links = links[item.first:item.first+item.count]
        self._targets = {}
        self._names = None
        for _, target, slot in self.links:
            self._targets[slot] = target if slot not in self._targets else None

    def neighbour(self, original, slot):
        leaf = _leaf(original).lower()
        ext = leaf.rpartition(".")[2]
        if leaf.endswith(_TEXTURES):
            leaf = leaf.rsplit(".", 1)[0]+".tid"
            ext = "tid"
        # A few mk2 CWDs repeat slot 0 for all their links. Resolve these
        # through a unique filename in their own link range. Older packages
        # with no FILE_LINK at all use names in the local collection.
        target = self._targets.get(slot)
        if target is None:
            if self._names is None:
                self._names = {}
                choices = (set(t for _, t, _ in self.links) if self.links else range(len(self.files)))
                for i in choices:
                    name = self.files[i].name.lower()
                    self._names[name] = i if name not in self._names else None
            target = self._names.get(leaf)
            if target is None:
                return None
        item = self.files[target]
        if not item.length or not item.name.lower().endswith("."+ext):
            return None
        number = self.prefix+str(target)
        if ext == "tid":
            address = "@image/"+number
        elif ext == "mgp2":
            address = "@model/"+number+".mgp2"
        elif ext in ("ti", "cwd"):
            address = "@data/"+number+"."+ext
        else:
            # The original ACB and SSB rows are listed in the CL3 directory.
            address = ""
        path = self.parent+address if address else ""
        return _Ref(path, self.index, original, target)

    def texture(self, ref):
        from donor_cl3_image import effect
        require(ref and 0 <= ref.target < len(self.files), "CL3 texture target")
        item = self.files[ref.target]
        require(item.name.lower().endswith(".tid") and 0 < item.length <= 96 << 20, "CL3 TID")
        return effect(self.data[item.offset:item.offset+item.length], self.source.game, item.name, 0, {})


def _part(source, archive, name, index):
    match = _ADDRESS.fullmatch(name)
    if not match:
        return _Part(source, archive, name, index)
    from donor_cl3_children import select
    require(supported(source.game, name), "CL3 effect path")
    _, action, _, ext = match.groups()
    parent, prefix, raw, files, links, item = select(source, archive, name, index, "@"+action+"/", "."+ext)
    require(item.name.lower().endswith("."+ext), "CL3 effect kind")
    return _Embedded(source, parent, index, prefix, raw, files, links, item)


def _values(numbers):
    return " ".join(f"{n:.7g}" for n in numbers)


def _location(ref):
    if ref and not ref.path:
        return f"CL3 #{ref.target}   ·   {ref.original}"
    return f"{ref.path}   ·   ID {ref.index}" if ref else tr("Файл отсутствует", "Missing file")


def _link(ref):
    return ref.path if ref else None


# Slot in the 32-entry directory, name, record size. PointEX and SystemEX
# are optional. Some exporters put polygons before surfaces.
_MGP = {0: ("Surface", 1144), 1: ("Polygon", 152), 2: ("Point", 12),
        11: ("PolyDivision", 96), 14: ("PointEX", 64), 15: ("SystemEX", 256)}


class _Mesh:
    def __init__(self, part):
        raw = part.raw
        require(1584 <= len(raw) <= 8 << 20 and
                raw.startswith((b"MGP2[2000.06.01]", b"MGP2[2001.06.20]")), "MGP2")
        self.tables = tables = {}
        spans = []
        for slot in range(32):
            pos = 552+32*slot
            data, n, start, size, flags = unpack_from("<16s4I", raw, pos)
            name = label(data)
            if name == "NonData":
                require(not (n or start or size or flags), "MGP2 empty section")
                continue
            require(slot in _MGP and _MGP[slot][0] == name and not flags and
                    0 < n <= 20000 and size == n*_MGP[slot][1] and start+size <= len(raw),
                    "MGP2 section")
            tables[name] = (n, start, size, pos)
            spans.append((start, start+size))
        end = 1576
        for start, stop in sorted(spans):
            aligned = (end+15) & ~15
            # SHG retains an earlier division record before SystemEX and
            # directs the table to the revised copy after SystemEX.
            if start != aligned:
                require("PolyDivision" in tables and "SystemEX" in tables and
                        tables["SystemEX"][1] == start and start-aligned == tables["PolyDivision"][2],
                        "MGP2 alignment")
            end = stop
        require(((end+15) & ~15) == len(raw) and {"Point", "Polygon", "Surface"} <= tables.keys(),
                "MGP2 length")
        n, points, _, _ = tables["Point"]
        m, polygons, _, _ = tables["Polygon"]
        count, surfaces, _, _ = tables["Surface"]
        require(count <= 64 and ("PointEX" not in tables or tables["PointEX"][0] == n)
                and ("SystemEX" not in tables or tables["SystemEX"][0] == 1), "MGP2 counts")
        self.points = np.frombuffer(raw, "<f4", n*3, points).reshape(n, 3)
        rows = np.frombuffer(raw, "<f4", m*38, polygons).reshape(m, 38)
        ids = rows[:, :3].view("<u2")
        self.faces = ids[:, 1:4]
        require((ids[:, 0] == 3).all() and not ids[:, 4:].any() and self.faces.max() < n,
                "MGP2 point index")
        # MGP2 stores UVs, colours and normals per corner, not per shared point.
        self.uv = rows[:, 3:9].reshape(m, 3, 2)
        self.colour = rows[:, 11:20].reshape(m, 3, 3)
        self.normals = rows[:, 23:32].reshape(m, 3, 3)
        require(all(np.isfinite(a).all() and np.abs(a).max() < 1e6
                    for a in (self.points, self.uv, self.colour, self.normals)), "MGP2 attributes")
        self.surfaces = []
        self.solids = {}
        cursor = 0
        for i in range(count):
            pos = surfaces+1144*i
            first, length = unpack_from("<2I", raw, pos+524)
            # Some exporters keep unused surfaces, including their texture
            # links. Do not invent a draw or shift the following slot IDs.
            require((first == cursor or not length and first == 0) and first+length <= m,
                    "MGP2 polygon range")
            leaf = label(raw[pos+536:pos+1048])
            require(not leaf or _leaf(leaf) == leaf and leaf.lower().endswith(_TEXTURES), "MGP2 texture")
            if length and not leaf:
                colour = unpack_from("<3f", raw, pos+512)
                require(all(0 <= v <= 1 for v in colour), "MGP2 surface RGB")
                self.solids[f"Surface {i}"] = tuple(round(v*255) for v in colour)
            self.surfaces.append((f"Surface {i}", first, length, leaf, part.neighbour(leaf, i) if leaf else None))
            cursor += length
        require(cursor == m, "MGP2 uncovered polygons")

    def rows(self):
        for name, (count, start, size, pos) in self.tables.items():
            yield record(name, "MGP2", pos, name, f"0x{start:X}   ·   {count} × {size//count} B")
        for i, (name, first, n, leaf, ref) in enumerate(self.surfaces):
            line = f"{name}   ·   Polygon #{first} + {n}"
            if leaf:
                line += f"\n{leaf}   →   {_location(ref)}"
            elif name in self.solids:
                line += "\nRGB   "+_values(self.solids[name])
            yield record(i, "MGP2_SURFACE", self.tables["Surface"][1]+1144*i, leaf or name, line, _link(ref))
        for i, point in enumerate(self.points):
            yield record(i, "MGP2_POINT", self.tables["Point"][1]+12*i, f"Point #{i}", "XYZ   "+_values(point))
        for i, face in enumerate(self.faces):
            yield record(i, "MGP2_POLYGON", self.tables["Polygon"][1]+152*i, f"Polygon #{i}   ·   {_values(face)}",
                         "\n".join(f"#{j}   UV {_values(uv)}   N {_values(n)}   RGB {_values(c)}"
                                   for j, uv, n, c in zip(face, self.uv[i], self.normals[i], self.colour[i])))


def _mesh(source, archive, name, index):
    part = _part(source, archive, name, index)
    require(part.name.endswith(".mgp2"), "MGP2 model")
    return part, _Mesh(part)


def slots(source, archive, name, index):
    _, mesh = _mesh(source, archive, name, index)
    return [dict(name=slot, triangles=n, images=[leaf] if leaf else []) for slot, _, n, leaf, _ in mesh.surfaces if n]


def model(source, archive, name, index):
    from classic_world import png
    from donor_model import pack
    part, mesh = _mesh(source, archive, name, index)
    positions = mesh.points[mesh.faces]
    faces = np.arange(positions.shape[0]*3).reshape(-1, 3)
    # Both winding conventions occur. Orient each draw by its stored normals.
    normal = np.cross(positions[:, 1]-positions[:, 0], positions[:, 2]-positions[:, 0])
    reverse = (normal*mesh.normals.mean(axis=1)).sum(axis=1) < 0
    faces[reverse] = faces[reverse, ::-1]
    images, parts, bindings, maps = {}, {}, {}, {}
    budget = 100 << 20
    for slot, first, count, leaf, ref in mesh.surfaces:
        if not count:
            continue
        parts[slot] = faces[first:first+count]
        key = ref.path if ref else leaf
        bindings[slot] = key
        if slot in mesh.solids:
            from PIL import Image
            bindings[slot] = slot
            images[slot] = png(Image.new("RGB", (2, 2), mesh.solids[slot]))
        if ref:
            if key not in images:
                pixels = part.texture(ref)
                budget -= pixels.width*pixels.height*4
                require(budget >= 0, "MGP2 image budget")
                images[key] = png(pixels)
            maps[slot] = [dict(game=source.game, archive=archive, path=key, index=ref.index,
                               role="colour", original=leaf)]
    view = dict(vertices=positions.reshape(-1, 3), normals=mesh.normals.reshape(-1, 3),
                uv=mesh.uv.reshape(-1, 2), parts=parts)
    result = pack([(name, view, bindings)], images)
    for draw in result["meshes"][0]["parts"]:
        if draw["sourcePart"] in maps:
            draw["sourceMaps"] = maps[draw["sourcePart"]]
    return result


class _Sprite(NamedTuple):
    pos: int
    sheet: int
    block: str
    xy: tuple
    uv: tuple
    design: tuple
    quad: tuple

    def region(self, width, height):
        x, y, right, bottom = self.uv
        # The guard-break effect steps by whole tiles. Other sheets were
        # resized for shipping, so use normalized UVs on the actual TID.
        u, v = math.floor(x), math.floor(y)
        bounds = (round((x-u)*width), round((y-v)*height),
                  round((right-u)*width), round((bottom-v)*height))
        left, top, r, b = bounds
        require(0 <= left < r <= 5*width and 0 <= top < b <= 5*height
                and (r-left)*(b-top) <= 16777216, "TI image bounds")
        return bounds

    def crop(self, pixels, bounds):
        from PIL import Image, ImageChops, ImageDraw
        left, top, r, b = bounds
        w, h = pixels.size
        if r <= w and b <= h:
            result = pixels.crop(bounds)
        else:
            result = Image.new("RGBA", (r-left, b-top))
            for y in range(0, b, h):
                for x in range(0, r, w):
                    result.paste(pixels, (x-left, y-top))
        if self.quad:
            ox = math.floor(self.uv[0])*w+left
            oy = math.floor(self.uv[1])*h+top
            points = [(round(x*w)-ox, round(y*h)-oy) for x, y in zip(self.quad[::2], self.quad[1::2])]
            result = result.convert("RGBA")
            mask = Image.new("L", result.size)
            ImageDraw.Draw(mask).polygon(points, fill=255)
            result.putalpha(ImageChops.multiply(result.getchannel("A"), mask))
        return result


def _bounds(corners):
    return min(corners[::2]), min(corners[1::2]), max(corners[::2]), max(corners[1::2])


def _ti_tables(raw):
    require(296 <= len(raw) <= 8 << 20 and re.fullmatch(rb"TI[LB](?:000[01]\0|\0{5})", raw[:8]), "TI")
    order = ">" if raw[2] == ord("B") else "<"
    files, nf, frames, n, blocks, nb = unpack_from(order+"6I", raw, 16)
    require(0 < nf <= 128 and 0 < nb <= n <= 8192 and files == 296
            and blocks == files+780*nf and frames == blocks+208*nb and frames+148*n <= len(raw),
            "TI tables")
    return order, files, nf, frames, n, blocks, nb


class _Atlas:
    def __init__(self, part):
        raw = part.raw
        order, files, nf, frames, n, blocks, nb = _ti_tables(raw)
        self.sheets = []
        for pos in range(files, blocks, 780):
            path = label(raw[pos:pos+512])
            leaf = label(raw[pos+512:pos+768])
            require(_leaf(path) == leaf and leaf.lower().endswith(_TEXTURES), "TI source")
            self.sheets.append((pos, leaf, part.neighbour(leaf, len(self.sheets))))
        self.blocks = []
        self.sprites = []
        pending = []
        # Infer a shared size for all regions of a sheet. In VII some
        # labels are exactly 36.5 pixels high and XY stores only integers.
        # Intersect the permitted rounding intervals across every edge.
        axes = [[(0., 0, 1, 16384), (0., 0, 1, 16384)] for _ in self.sheets]
        tail = frames+148*n
        identifiers = set()
        for i in range(nb):
            pos = blocks+208*i
            name = label(raw[pos:pos+64])
            number, _, first, count = unpack_from(order+"4I", raw, pos+64)
            require(name and number not in identifiers and first == len(pending) and count and first+count <= n,
                    "TI block")
            identifiers.add(number)
            start, size = unpack_from(order+"2I", raw, pos+120)
            if start or size:
                require(start == tail and size >= 128 and start+size <= len(raw), "TI block data")
                stride, params = unpack_from(order+"2I", raw, start+8)
                require(stride == 128 and size == stride*(1+2*params), "TI block fields")
                tail += size
            self.blocks.append((pos, name, first, count, size, number))
            for j in range(first, first+count):
                p = frames+148*j
                sheet, = unpack_from(order+"I", raw, p+80)
                require(sheet < nf, "TI sheet")
                corners = unpack_from(order+"8i", raw, p+8)
                uv = unpack_from(order+"8f", raw, p+40)
                require(all(math.isfinite(v) and 0 <= v <= 256 for v in uv), "TI UV")
                x, y, r, b = _bounds(corners)
                require(0 <= x < r and 0 <= y < b, "TI rectangle")
                for k, (v, point) in enumerate(zip(uv, corners)):
                    axis = k % 2
                    if v:
                        high, edge, low_size, high_size = axes[sheet][axis]
                        low_size = max(low_size, math.ceil((point-.501)/v))
                        high_size = min(high_size, math.floor((point+.501)/v))
                        if v > high:
                            high, edge = v, point
                        axes[sheet][axis] = high, edge, low_size, high_size
                pending.append((p, sheet, name, corners, uv))

        # In a few old PS3 tables the allocated frame count exceeds the
        # referenced ranges. Never read unclaimed memory as additional sprites.
        self.unused = None
        if len(pending) < n:
            require(raw[:8] == b"TIB"+bytes(5), "TI unclaimed frame")
            self.unused = (frames+148*len(pending), n-len(pending))
        self.labels = []
        if raw[3]:
            declared, = unpack_from(order+"I", raw, 64)
            require((declared == tail or declared == 0 and isinstance(part, _Embedded))
                    and unpack_from(order+"I", raw, 52)[0] == nb, "TI header")
            # Extra string labels in the VII event backgrounds are outside
            # the declared table and have no corresponding frame records.
            if tail < len(raw):
                require(declared == tail and len(raw)-tail <= 4096 and raw[-1] == 0, "TI label area")
                for line in raw[tail:-1].split(b"\0"):
                    text = line.decode("cp932")
                    require(text and text.isprintable(), "TI label")
                    self.labels.append((tail, text))
                    tail += len(line)+1
        require(tail == len(raw), "TI coverage")
        for p, sheet, name, corners, uv in pending:
            require(all(v > 0 and lo <= hi for v, _, lo, hi in axes[sheet]), "TI source size")
            dims = tuple(min(hi, max(lo, round(point/v))) for v, point, lo, hi in axes[sheet])
            require(all(abs(v*dims[k % 2]-point) <= .501 for k, (v, point) in enumerate(zip(uv, corners))),
                    "TI source dimensions")
            x, y, r, b = _bounds(corners)
            quad = () if corners == (x,y,r,y,r,b,x,b) else uv
            sprite = _Sprite(p, sheet, name, (x,y,r,b), _bounds(uv), dims, quad)
            sprite.region(*dims)
            self.sprites.append(sprite)

    def rows(self):
        for i, (pos, leaf, ref) in enumerate(self.sheets):
            yield record(i, "TI_FILE", pos, leaf, f"{leaf}   →   {_location(ref)}", _link(ref))
        # CWD references the authored ID. The rows can be reordered and
        # sparse, for example VII's colosseum starts at ID 1.
        for i, (pos, name, first, n, size, number) in enumerate(self.blocks):
            yield record(number, "TI_BLOCK", pos, name,
                         f"TI_BLOCK #{number}   ·   [{i}]   ·   Sprite #{first} + {n}   ·   {size} B")
        for i, sprite in enumerate(self.sprites):
            _, leaf, ref = self.sheets[sprite.sheet]
            w, h = sprite.design
            text = f"{sprite.block}   ·   #{i}"
            yield record(i, "TI_SPRITE" if ref else "TI_REGION", sprite.pos, text,
                         f"TI_FILE #{sprite.sheet}   {leaf}   →   {_location(ref)}\n"
                         f"{w} × {h}   ·   XY {_values(sprite.xy)}\nUV {_values(sprite.quad or sprite.uv)}", _link(ref))
        if self.unused:
            pos, n = self.unused
            yield record("U", "TI_UNUSED", pos, tr("Вне блоков", "Outside blocks"), f"{n} × 148 B")
        for i, (pos, text) in enumerate(self.labels):
            yield record(i, "TI_LABEL", pos, text, f"0x{pos:X}")


def image(source, archive, name, index, level, info, layer=0):
    parent, sep, child = name.rpartition("@image/")
    require(sep and re.fullmatch(r"0|[1-9][0-9]{0,3}", child) and not level and not layer, "TI sprite ID")
    part = _part(source, archive, parent, index)
    require(part.name.endswith(".ti"), "TI source type")
    atlas = _Atlas(part)
    require(int(child) < len(atlas.sprites), "TI sprite index")
    sprite = atlas.sprites[int(child)]
    _, _, ref = atlas.sheets[sprite.sheet]
    pixels = part.texture(ref)
    bounds = sprite.region(*pixels.size)
    info.update(levels=1, codec="TI · TID", sheet=ref.path, sheetIndex=ref.index,
                sheetSize=pixels.size, sheetRegion=bounds, sourceSize=sprite.design, sourceRegion=sprite.xy)
    if sprite.quad:
        info.update(uvPolygon=sprite.quad)
    return sprite.crop(pixels, bounds)


_CWD = (("CW_OBJECT", 316), ("CW_KEY", 76), ("CW_FILE", 848), ("CW_CLIP", 256))
_CHANNEL = {0: "XYZ", 1: "Rotation", 2: "Scale", 3: "RGB", 4: "Alpha", 8: "Event"}


def _block_names(part, ref):
    """Only inspect the named member in this CL3. Do not retain sheet pixels."""
    child = part.files[ref.target]
    require(child.name.lower().endswith(".ti"), "CWD TI member")
    raw = memoryview(part.data)[child.offset:child.offset+child.length]
    order, _, _, frames, _, blocks, _ = _ti_tables(raw)
    result = {}
    for pos in range(blocks, frames, 208):
        number, = unpack_from(order+"I", raw, pos+64)
        require(number not in result, "CWD TI block ID")
        result[number] = label(bytes(raw[pos:pos+64]))
    return result


def _cwd(part):
    raw = part.raw
    require(2780 <= len(raw) <= 8 << 20 and re.fullmatch(rb"CWD[BL]00[123]", raw[:7]), "CWD")
    order = ">" if raw[3:4] == b"B" else "<"
    w, h = unpack_from(order+"2f", raw, 64)
    require(0 < w <= 16384 and 0 < h <= 16384, "CWD dimensions")
    tables = {}
    start, = unpack_from(order+"I", raw, 360)
    require(start in (2780, 2784, 3040), "CWD start")
    end = start
    for i, (kind, stride) in enumerate(_CWD[:4 if start == 3040 else 3]):
        pos = 320+44*i
        tag, count, size, offset = unpack_from(order+"32s3I", raw, pos)
        require(label(tag) == kind and offset == end and size == stride and count <= 40000
                and (count or kind in ("CW_FILE", "CW_KEY"))
                and offset+size*count <= len(raw), "CWD section")
        tables[kind] = range(offset, offset+size*count, size)
        end += size*count
    require(sum(map(len, tables.values())) < 49500, "CWD rows")
    result = [record("H", "CWD", 0, label(raw[:64]),
                     f"{w:g} × {h:g}\n"+"\n".join(f"{key}   ·   {len(rows)} × {rows.step} B   ·   0x{rows.start:X}"
                                                  for key, rows in tables.items()))]
    files = []
    for i, pos in enumerate(tables["CW_FILE"]):
        title = label(raw[pos:pos+64])
        # ReVerse retains absolute workstation paths. Only the explicit
        # basename is eligible for a same-directory, same-archive match.
        original = _leaf(label(raw[pos+68:pos+580]))
        ref = part.neighbour(original, i)
        files.append((original, ref))
        result.append(record(i, "CW_FILE", pos, title, f"{original}   →   {_location(ref)}", _link(ref)))
    for i, pos in enumerate(tables.get("CW_CLIP", ())):
        flag, a, b, c = unpack_from(order+"I3f", raw, pos)
        require(all(math.isfinite(x) for x in (a, b, c)), "CWD clip")
        result.append(record(i, "CW_CLIP", pos, f"CW_CLIP #{i}", f"0x{flag:X}   ·   {_values((a,b,c))}"))

    # A track is a doubly linked list with a head in the owning object.
    # Check every key once before returning any links to the UI.
    keys = [unpack_from(order+"7i", raw, p) for p in tables["CW_KEY"]]
    objects = []
    seen = set()
    for i, pos in enumerate(tables["CW_OBJECT"]):
        name = label(raw[pos+8:pos+72])
        objects.append(name)
        kind, = unpack_from(order+"I", raw, pos+72)
        details = [f"#{i}   ·   0x{kind:X}"]
        for channel, head in enumerate(unpack_from(order+"32i", raw, pos+112)):
            if head == -1:
                continue
            prev = frame = -1
            cursor = head
            count = 0
            while cursor != -1:
                require(0 <= cursor < len(keys) and cursor not in seen, "CWD key chain")
                seen.add(cursor)
                typ, tick, _, _, obj, nxt, back = keys[cursor]
                require(typ == channel and tick >= frame and tick >= 0 and obj == i and back == prev,
                        "CWD key owner")
                prev, cursor, frame = cursor, nxt, tick
                count += 1
            details.append(f"{_CHANNEL.get(channel, channel)}   ·   CW_KEY #{head}   × {count}")
        result.append(record(i, "CW_OBJECT", pos, name, "\n".join(details)))
    require(len(seen) == len(keys), "CWD unclaimed key")
    block_names = {}
    for i, (pos, key) in enumerate(zip(tables["CW_KEY"], keys)):
        tag, frame, length, payload, obj, nxt, prev = key
        title = f"{objects[obj]}   ·   {_CHANNEL.get(tag, tag)}   ·   {frame}"
        lines = [f"CW_OBJECT #{obj}   ·   {tag}   ·   {prev} ← #{i} → {nxt}"]
        ref = None
        if tag != 8:
            require(not (payload or length), "CWD inline key")
            values = unpack_from(order+"12f", raw, pos+28)
            require(all(math.isfinite(x) for x in values), "CWD key values")
            lines.append("\n".join(_values(values[k:k+3]) for k in range(0, 12, 3)))
        else:
            require(payload == end and 8 <= length <= 4096 and end+length <= len(raw), "CWD event")
            event, size = unpack_from(order+"2I", raw, payload)
            end += length
            # Early key type 5 may reserve a further 76 bytes of zero padding.
            require(size % 4 == 0 and (size+8 == length or
                    (event, size, length) == (5, 52, 136) and not any(raw[payload+60:end])), "CWD payload")
            data = unpack_from(f"{order}{size//4}i", raw, payload+8)
            lines.append(f"0x{payload:X}   ·   {event}   ·   {size} B\n"+" ".join(map(str, data)))
            if event in (3, 10):
                require(size == 68, "CWD resource event")
                file_id = data[16 if event == 3 else 8]
                # -1 is the explicit unbound sound event in map 0300.
                if event == 10 and file_id == -1:
                    lines.append("CW_FILE   ∅")
                else:
                    require(0 <= file_id < len(files), "CWD file index")
                    name, ref = files[file_id]
                    kinds = (".ti", ".mgp2", ".ssb", ".acb") if event == 3 else ".acb"
                    require(name.lower().endswith(kinds), "CWD file kind")
                    lines.append(f"CW_FILE #{file_id}   {name}   →   {_location(ref)}")
                    if name.lower().endswith(".ti"):
                        if ref and isinstance(part, _Embedded):
                            if ref.target not in block_names:
                                block_names[ref.target] = _block_names(part, ref)
                            block = block_names[ref.target].get(data[15])
                            lines.append(block or tr("В TI нет блока с таким ID", "No such block ID in TI"))
                        lines.append(f"TI_BLOCK #{data[15]}")
        result.append(record(i, "CW_KEY", pos, title, "\n".join(lines), _link(ref)))
    require(end == len(raw), "CWD trailing bytes")
    return result


def data_rows(source, archive, name, index):
    part = _part(source, archive, name, index)
    if part.name.endswith(".sfo.backup"):
        return sfo(part.raw)
    if part.name.endswith(".ssa.bak"):
        return ssa(part.raw,source,archive,name)
    if part.name.endswith(".mgp2"):
        return _Mesh(part).rows()
    if part.name.endswith(".ti"):
        return _Atlas(part).rows()
    return _cwd(part)
